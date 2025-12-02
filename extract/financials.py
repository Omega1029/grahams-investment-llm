import pandas as pd
import re
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
import warnings

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

def extract_tables(html: str):
    """Return all visible HTML tables."""
    try:
        return pd.read_html(html)
    except ValueError:
        return []


def pick_income_statement(dfs):
    """Select the table that looks like an income statement."""
    for df in dfs:
        header_text = " ".join([str(c).lower() for c in df.columns])
        body_text = " ".join(df.astype(str).stack().str.lower())
        if any(k in header_text or k in body_text
               for k in ["three months ended", "nine months ended", "net sales", "revenue"]):
            return df
    return None


def normalize_metric(df):
    """Extract revenue/net income even if headers are multirow or padded."""
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [" ".join([str(c) for c in col if c and c != "nan"]).strip().lower()
                      for col in df.columns.values]
    else:
        df.columns = [str(c).lower() for c in df.columns]

    df = df.dropna(how="all")
    first_col = df.columns[0]
    df[first_col] = df[first_col].astype(str).str.lower()

    date_cols = [c for c in df.columns if re.search(r"20\\d{2}", c)]
    last_col = date_cols[-1] if date_cols else df.columns[-1]

    out = {}
    for key, aliases in {
        "net_sales": ["net sales", "total net sales", "sales", "revenue"],
        "net_income": ["net income", "net income/(loss)", "net (loss) income"]
    }.items():
        mask = df[first_col].apply(lambda x: any(a in x for a in aliases))
        if mask.any():
            val = df.loc[mask, last_col].values[0]
            out[key] = val
    return out


# ---------------------------------------------------------------------
# 🆕 Inline XBRL Parser (Option B)
# ---------------------------------------------------------------------

def get_xbrl_metrics(html_path: str):
    """
    Extract key metrics directly from Inline XBRL tags.
    Works even when numbers are not visible in tables.
    """
    with open(html_path, encoding="utf-8") as f:
        soup = BeautifulSoup(f, "lxml")

    def find_val(tagname):
        tag = soup.find("ix:nonfraction", {"name": tagname})
        if not tag:
            # Some filings use lowercase ix namespace or omit prefix
            tag = soup.find("nonfraction", {"name": tagname})
        if tag and tag.text:
            try:
                return float(tag.text.replace(",", "").replace("(", "-").replace(")", ""))
            except ValueError:
                return tag.text.strip()
        return None

    metrics = {
        "revenues": find_val("us-gaap:Revenues"),
        "net_income": find_val("us-gaap:NetIncomeLoss"),
        "eps_basic": find_val("us-gaap:EarningsPerShareBasic"),
        "eps_diluted": find_val("us-gaap:EarningsPerShareDiluted"),
        "assets": find_val("us-gaap:Assets"),
        "liabilities": find_val("us-gaap:Liabilities"),
    }

    # Clean out None values
    metrics = {k: v for k, v in metrics.items() if v is not None}
    return metrics


# ---------------------------------------------------------------------
# 🔁 Combined fallback helper
# ---------------------------------------------------------------------

def extract_financials(html_path: str):
    """
    Try XBRL extraction first; if that fails, fall back to table parsing.
    """
    metrics = get_xbrl_metrics(html_path)
    if metrics:
        print("✅ Extracted from Inline XBRL tags")
        return metrics

    # fallback: HTML tables
    html = open(html_path, encoding="utf-8").read()
    dfs = extract_tables(html)
    df = pick_income_statement(dfs)
    if df is not None:
        print("✅ Extracted from visible table")
        return normalize_metric(df)

    print("⚠️  No recognizable financial data found.")
    return {}
