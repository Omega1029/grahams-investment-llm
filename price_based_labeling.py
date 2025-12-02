#!/usr/bin/env python3
"""
Price-based labeling system for stock analysis.

For each ticker:
1. Fetch quarterly price data (2000-2020)
2. Calculate percentage change quarter-to-quarter
3. Label based on price movement:
   - 10-20%: Weak Buy
   - 20-30%: Buy
   - 30-40%: Strong Buy
   - ≥40%: Very Strong Buy
   - <10%: No Buy/Hold
4. For quarters with buy labels, find previous 10-Q filing
5. Extract metrics and sentiment
6. Save to: StockAnalysis/{TICKER}/{Year}/{Q1,Q2,etc.}/Data/
"""
import random

import yfinance as yf
import pandas as pd
import numpy as np
import os
from pathlib import Path
from datetime import datetime, timedelta
import json
import time
from typing import Optional, Dict, List, Tuple

from ingest.edgar_client import cik_for, recent_filings
from parse.sectionizer import html_to_sections
from extract.financials import extract_financials
from extract.context import mdna_sentiment


def get_company_name_from_ticker(ticker: str) -> Optional[str]:
    """Get company name from ticker using yfinance."""
    try:
        stock = yf.Ticker(ticker)
        info = stock.info
        # Try different possible keys for company name
        name = info.get('longName') or info.get('shortName') or info.get('name') or info.get('companyName')
        if name:
            return name
        return None
    except Exception as e:
        print(f"⚠️  Could not get company name for {ticker}: {e}")
        return None


def get_company_name_from_edgar(ticker: str) -> Optional[str]:
    """Get company name from EDGAR ticker lookup."""
    try:
        import requests
        UA = {"User-Agent": "Your Name your.email@example.com"}
        j = requests.get("https://www.sec.gov/files/company_tickers.json", headers=UA).json()
        for v in j.values():
            if v["ticker"].upper() == ticker.upper():
                return v.get("title", None)
        return None
    except Exception as e:
        print(f"⚠️  Could not get company name from EDGAR for {ticker}: {e}")
        return None


def get_company_name(ticker: str) -> Optional[str]:
    """Get company name from ticker, trying yfinance first, then EDGAR."""
    # Try yfinance first
    name = get_company_name_from_ticker(ticker)
    if name:
        return name
    
    # Fallback to EDGAR
    name = get_company_name_from_edgar(ticker)
    if name:
        return name
    
    return None


def get_quarterly_returns(symbol: str, start: str = "2000-01-01", end: str = "2020-12-31") -> pd.DataFrame:
    """Fetch quarterly prices and calculate percentage changes."""
    try:
        # Try to download with the requested date range
        df = yf.download(symbol, start=start, end=end, progress=False, auto_adjust=True)
        
        if df.empty:
            # If no data in the range, try to get any available data
            print(f"⚠️  No data in range {start}-{end} for {symbol}, trying to fetch earliest available...")
            df = yf.download(symbol, progress=False, auto_adjust=True)
            if df.empty:
                print(f"⚠️  No price data available for {symbol}")
                return pd.DataFrame()
            else:
                print(f"✅ Found data from {df.index[0].date()} to {df.index[-1].date()}")
        
        # Ensure we have a Series for Close prices
        if isinstance(df, pd.DataFrame):
            close_series = df['Close'] if 'Close' in df.columns else df.iloc[:, 0]
        else:
            close_series = df
        
        # Compute quarter-end prices and percentage changes (using 'QE' instead of deprecated 'Q')
        q = close_series.resample('QE').last()
        pct = q.pct_change() * 100  # convert to %
        
        # Flatten arrays to ensure they're 1D
        # Convert Series to numpy array and flatten to handle 2D arrays
        close_values = np.array(q).flatten()
        pct_values = np.array(pct).flatten()
        
        # Create DataFrame with proper index (index is already the quarter_end date)
        df_q = pd.DataFrame({
            'close': close_values,
            'pct_change': pct_values
        }, index=q.index)
        
        # Apply label function to each value
        df_q['label'] = df_q['pct_change'].apply(lambda x: price_label(float(x)) if pd.notna(x) else "No Buy")
        return df_q.dropna(subset=['pct_change'])
    except Exception as e:
        print(f"❌ Error fetching prices for {symbol}: {e}")
        import traceback
        traceback.print_exc()
        return pd.DataFrame()


def price_label(pct: float) -> str:
    """Label based on price percentage change."""
    try:
        pct = float(pct)
        if pd.isna(pct) or pct < 10:
            return "No Buy"
        elif 10 <= pct < 20:
            return "Weak Buy"
        elif 20 <= pct < 30:
            return "Buy"
        elif 30 <= pct < 40:
            return "Strong Buy"
        else:  # pct >= 40
            return "Very Strong Buy"
    except (ValueError, TypeError):
        return "No Buy"


def get_quarter_name(quarter_end: pd.Timestamp) -> str:
    """Convert quarter end date to Q1, Q2, Q3, Q4 format."""
    month = quarter_end.month
    year = quarter_end.year
    if month == 3:
        return f"Q1"
    elif month == 6:
        return f"Q2"
    elif month == 9:
        return f"Q3"
    elif month == 12:
        return f"Q4"
    return f"Q{((month - 1) // 3) + 1}"


def download_specific_10q(ticker: str, cik: str, filing: dict):
    """Download a specific 10-Q filing."""
    import requests
    UA = {"User-Agent": "Your Name your.email@example.com"}
    
    outdir = Path(f"{ticker.upper()}/10-Q_Filings")
    outdir.mkdir(parents=True, exist_ok=True)
    
    url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{filing['accession']}/{filing['doc']}"
    r = requests.get(url, headers=UA)
    r.raise_for_status()
    
    p = outdir / f"{cik}_{filing['date']}.html"
    p.write_text(r.text, encoding="utf-8")
    return str(p)


def find_prior_10q_for_quarter(symbol: str, quarter_start: pd.Timestamp, quarter_end: pd.Timestamp, company_name: Optional[str] = None) -> Optional[str]:
    """
    Find the 10-Q filing that was filed before the quarter started.
    Returns path to the HTML file if found.
    Uses company name if provided to help with lookup.
    """
    try:
        # Try to get CIK from ticker
        try:
            cik = cik_for(symbol)
        except ValueError:
            # If ticker lookup fails, try using company name
            if company_name:
                print(f"⚠️  Ticker {symbol} not found in EDGAR, trying company name: {company_name}")
                # Search EDGAR by company name (this is a simplified approach)
                # In practice, you might want to use EDGAR's company search API
                cik = search_cik_by_company_name(company_name)
                if not cik:
                    print(f"⚠️  Could not find CIK for {symbol} or {company_name}")
                    return None
            else:
                print(f"⚠️  Could not find CIK for {symbol}")
                return None
        
        # Get more filings to ensure we find one before the quarter
        filings = recent_filings(cik, form="10-Q", n=30)
        
        if not filings:
            # If no recent filings found, try to get company name and search
            if not company_name:
                company_name = get_company_name(symbol)
                if company_name:
                    print(f"📝 Found company name: {company_name}")
        
        # Find filing date that's before quarter_start but closest to it
        best_filing = None
        best_date = None
        
        for filing in filings:
            filing_date = pd.to_datetime(filing['date'])
            # Filing should be before quarter start, ideally within 6 months
            if filing_date < quarter_start:
                if best_date is None or filing_date > best_date:
                    best_date = filing_date
                    best_filing = filing
        
        if best_filing:
            # Check if file already exists
            filing_path = Path(f"{symbol.upper()}/10-Q_Filings/{cik}_{best_filing['date']}.html")
            if filing_path.exists():
                return str(filing_path)
            
            # Download if not exists
            try:
                filing_path = download_specific_10q(symbol, cik, best_filing)
                return filing_path
            except Exception as e:
                print(f"⚠️  Could not download 10-Q for {symbol}: {e}")
                return None
        
        return None
    except Exception as e:
        print(f"⚠️  Error finding 10-Q for {symbol}: {e}")
        return None


def search_cik_by_company_name(company_name: str) -> Optional[str]:
    """
    Search for CIK by company name in EDGAR.
    This is a simplified search - for more robust searching, consider using EDGAR's search API.
    """
    try:
        import requests
        UA = {"User-Agent": "Your Name your.email@example.com"}
        j = requests.get("https://www.sec.gov/files/company_tickers.json", headers=UA).json()
        
        # Normalize company name for comparison
        search_name = company_name.upper().strip()
        
        # Try exact match first
        for v in j.values():
            title = v.get("title", "").upper().strip()
            if title == search_name:
                return str(v["cik_str"]).zfill(10)
        
        # Try partial match (contains)
        for v in j.values():
            title = v.get("title", "").upper().strip()
            if search_name in title or title in search_name:
                return str(v["cik_str"]).zfill(10)
        
        return None
    except Exception as e:
        print(f"⚠️  Error searching CIK by company name: {e}")
        return None


def create_directory_structure(symbol: str, year: int, quarter: str) -> Path:
    """Create directory structure: StockAnalysis/{TICKER}/{Year}/{Q1,Q2,etc.}/Data/"""
    base_dir = Path("StockAnalysis") / symbol.upper() / str(year) / quarter / "Data"
    base_dir.mkdir(parents=True, exist_ok=True)
    return base_dir


def save_intelligent_investor_metrics(data_dir: Path, metrics: Dict, sentiment: Dict, save_excel: bool = False):
    """Save Intelligent Investor metrics to a text file (and optionally Excel)."""
    output_file = data_dir / "IntelligentInvestor.txt"
    
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("Intelligent Investor Metrics\n")
        f.write("=" * 50 + "\n\n")
        
        f.write("Financial Metrics:\n")
        f.write("-" * 30 + "\n")
        for key, value in metrics.items():
            if isinstance(value, (int, float)):
                f.write(f"{key}: {value:,.2f}\n")
            else:
                f.write(f"{key}: {value}\n")
        
        f.write("\nMD&A Sentiment Analysis:\n")
        f.write("-" * 30 + "\n")
        for key, value in sentiment.items():
            f.write(f"{key}: {value}\n")
    
    print(f"✅ Saved Intelligent Investor metrics to {output_file}")
    
    # Optionally save as Excel
    if save_excel:
        try:
            excel_file = data_dir / "IntelligentInvestor.xlsx"
            with pd.ExcelWriter(excel_file, engine='openpyxl') as writer:
                # Financial metrics
                if metrics:
                    metrics_df = pd.DataFrame([metrics])
                    metrics_df.to_excel(writer, sheet_name='Financial Metrics', index=False)
                
                # Sentiment
                if sentiment:
                    sentiment_df = pd.DataFrame([sentiment])
                    sentiment_df.to_excel(writer, sheet_name='Sentiment', index=False)
            
            print(f"✅ Saved Intelligent Investor metrics to {excel_file}")
        except ImportError:
            print("⚠️  openpyxl not installed, skipping Excel export")
        except Exception as e:
            print(f"⚠️  Error saving Excel file: {e}")


def save_label(data_dir: Path, label: str, pct_change: float):
    """Save the buy label to label.txt"""
    output_file = data_dir / "label.txt"
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(f"{label}\n")
        f.write(f"Price Change: {pct_change:.2f}%\n")
    print(f"✅ Saved label to {output_file}")


def copy_10q_to_data_dir(filing_path: str, data_dir: Path) -> bool:
    """Copy 10-Q HTML file to the Data directory."""
    try:
        source = Path(filing_path)
        if not source.exists():
            print(f"⚠️  10-Q file not found: {filing_path}")
            return False
        
        # Copy to Data directory
        dest = data_dir / "10-Q.html"
        import shutil
        shutil.copy2(source, dest)
        print(f"✅ Copied 10-Q to {dest}")
        return True
    except Exception as e:
        print(f"⚠️  Error copying 10-Q: {e}")
        return False


def process_ticker(symbol: str, start_year: int = 2000, end_year: int = 2020):
    """Process a single ticker: fetch prices, label quarters, extract data."""
    symbol = symbol.strip().upper()
    if not symbol:
        return
    
    print(f"\n{'='*60}")
    print(f"📊 Processing {symbol}")
    print(f"{'='*60}")
    
    # Step 1: Get quarterly returns
    start_date = f"{start_year}-01-01"
    end_date = f"{end_year}-12-31"
    df_q = get_quarterly_returns(symbol, start=start_date, end=end_date)
    
    if df_q.empty:
        print(f"⚠️  No quarterly data for {symbol}")
        return
    
    print(f"✅ Found {len(df_q)} quarters")
    
    # Get company name for better EDGAR searching
    company_name = get_company_name(symbol)
    if company_name:
        print(f"📝 Company name: {company_name}")
    
    # Step 2: Process each quarter with a buy label
    processed_count = 0
    for idx, row in df_q.iterrows():
        pct_change = float(row['pct_change'])
        label = str(row['label'])
        # quarter_end is the index (Timestamp)
        quarter_end = pd.to_datetime(idx)
        
        # Only process quarters with buy labels (skip "No Buy")
        if label == "No Buy":
            continue
        
        print(f"\n📅 Quarter ending {quarter_end.strftime('%Y-%m-%d')}: {label} ({pct_change:.2f}%)")
        
        # Calculate quarter start (3 months before quarter end)
        quarter_start = quarter_end - pd.DateOffset(months=3)
        year = quarter_end.year
        quarter_name = get_quarter_name(quarter_end)
        
        # Step 3: Find previous 10-Q filing (using company name if available)
        filing_path = find_prior_10q_for_quarter(symbol, quarter_start, quarter_end, company_name=company_name)
        
        if not filing_path:
            print(f"⚠️  No 10-Q filing found for quarter ending {quarter_end}")
            continue
        
        # Step 4: Extract metrics and sentiment
        try:
            html = open(filing_path, encoding="utf-8").read()
            sections = html_to_sections(html)
            
            metrics = extract_financials(filing_path)
            sentiment = {}
            if "ITEM 2" in sections:
                sentiment = mdna_sentiment(sections["ITEM 2"])
            
            # Step 5: Create directory structure
            data_dir = create_directory_structure(symbol, year, quarter_name)
            
            # Step 6: Save files
            copy_10q_to_data_dir(filing_path, data_dir)
            save_intelligent_investor_metrics(data_dir, metrics, sentiment, save_excel=False)
            save_label(data_dir, label, pct_change)
            
            processed_count += 1
            
        except Exception as e:
            print(f"❌ Error processing filing for {symbol}: {e}")
            continue
        
        # Rate limiting
        time.sleep(1)
    
    print(f"\n✅ Processed {processed_count} quarters with buy labels for {symbol}")


def main():
    """Main function to process all tickers."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Price-based labeling system for stock analysis')
    parser.add_argument('--tickers', type=str, help='Comma-separated list of tickers to process (e.g., AAPL,MSFT)')
    parser.add_argument('--limit', type=int, default=100, help='Limit number of tickers to process')
    parser.add_argument('--start-year', type=int, default=2000, help='Start year for price data (default: 2000)')
    parser.add_argument('--end-year', type=int, default=2020, help='End year for price data (default: 2020)')
    
    args = parser.parse_args()
    
    # Read tickers from file or use provided list
    if args.tickers:
        tickers = [t.strip().upper() for t in args.tickers.split(',')]
    else:
        tickers_file = Path("tickers.txt")
        if not tickers_file.exists():
            print(f"❌ Tickers file not found: {tickers_file}")
            return
        
        with open(tickers_file, 'r') as f:
            tickers = [line.strip() for line in f if line.strip()]
    
    # Apply limit if specified
    if args.limit:
        tickers = tickers[:args.limit]
    
    print(f"📋 Processing {len(tickers)} tickers")
    print(f"📅 Date range: {args.start_year}-{args.end_year}")
    random.shuffle(tickers)
    
    # Process each ticker
    for i, ticker in enumerate(tickers, 1):
        print(f"\n{'#'*60}")
        print(f"Processing ticker {i}/{len(tickers)}: {ticker}")
        print(f"{'#'*60}")
        
        try:
            process_ticker(ticker, start_year=args.start_year, end_year=args.end_year)
        except Exception as e:
            print(f"❌ Error processing {ticker}: {e}")
            import traceback
            traceback.print_exc()
            continue
        
        # Rate limiting between tickers
        if i < len(tickers):
            time.sleep(2)


if __name__ == "__main__":
    main()

