import requests
import os
from pathlib import Path


def get_cik_from_ticker(ticker: str) -> str:
    """Fetch the CIK (Central Index Key) for a given stock ticker."""
    ticker = ticker.upper().strip()
    url = "https://www.sec.gov/files/company_tickers.json"
    headers = {"User-Agent": "Your Name your.email@example.com"}
    response = requests.get(url, headers=headers)
    data = response.json()

    for item in data.values():
        if item["ticker"].upper() == ticker:
            return str(item["cik_str"]).zfill(10)
    raise ValueError(f"Ticker '{ticker}' not found in SEC list.")


def get_filings_metadata(cik: str, form_type="10-K", count=5):
    """Fetch metadata for the latest filings of a company."""
    url = f"https://data.sec.gov/submissions/CIK{cik}.json"
    headers = {"User-Agent": "Your Name your.email@example.com"}
    response = requests.get(url, headers=headers)
    data = response.json()

    filings = []
    for i, form in enumerate(data["filings"]["recent"]["form"]):
        if form == form_type:
            accession = data["filings"]["recent"]["accessionNumber"][i].replace("-", "")
            filing_date = data["filings"]["recent"]["filingDate"][i]
            primary_doc = data["filings"]["recent"]["primaryDocument"][i]
            filings.append({
                "accession": accession,
                "filing_date": filing_date,
                "primary_doc": primary_doc
            })
            if len(filings) >= count:
                break
    return filings


def download_filing(ticker: str, cik: str, filing):
    """Download the 10-K filing and save under {Symbol}/10-K_Filings/."""
    base_url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{filing['accession']}/{filing['primary_doc']}"
    headers = {"User-Agent": "Your Name your.email@example.com"}
    response = requests.get(base_url, headers=headers)
    response.raise_for_status()

    # Create nested folder structure: {SYMBOL}/10-K_Filings/
    output_dir = Path(f"{ticker.upper()}/10-K_Filings")
    output_dir.mkdir(parents=True, exist_ok=True)

    filename = output_dir / f"{cik}_{filing['filing_date']}.html"
    with open(filename, "w", encoding="utf-8") as f:
        f.write(response.text)

    print(f"✅ Saved: {filename}")


def fetch_10k_filings(ticker: str, count=3):
    """Main function to get and save the latest 10-K filings for a company."""
    cik = get_cik_from_ticker(ticker)
    print(f"🔎 Found CIK for {ticker}: {cik}")
    filings = get_filings_metadata(cik, "10-K", count)

    if not filings:
        print(f"No 10-K filings found for {ticker}")
        return

    for filing in filings:
        print(f"⬇️  Downloading 10-K filed on {filing['filing_date']}...")
        download_filing(ticker, cik, filing)


# Example usage
if __name__ == "__main__":
    fetch_10k_filings("AAPL", count=1)
    fetch_10k_filings("PCH", count=1)
    fetch_10k_filings("EA", count=1)
    fetch_10k_filings("AMZN", count=1)



