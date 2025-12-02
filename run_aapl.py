import time

from ingest.edgar_client import download_10q
from parse.sectionizer import html_to_sections
from extract.financials import extract_tables, pick_income_statement, normalize_metric, extract_financials
from extract.context import mdna_sentiment
import glob, os

# Step 1: Download filings
symbol = "AAPL"
download_10q(symbol, count=1)

# Step 2: Load the newest HTML
filings = sorted(glob.glob("{}/10-Q_Filings/*.html".format(symbol)))
latest = filings[-1]
print(f"📄 Latest filing: {latest}")

html = open(latest, encoding="utf-8").read()

# Step 3: Split into sections (Item 1A, 2, 3, 4)
sections = html_to_sections(html)
print(f"🧩 Found sections: {list(sections.keys())[:5]}")

# Step 4: Extract MD&A section and compute sentiment
if "ITEM 2" in sections:
    sentiment = mdna_sentiment(sections["ITEM 2"])
    print(f"🧠 MD&A sentiment: {sentiment}")

# Step 5: Extract financial tables
metrics = extract_financials(latest)
print("💰 Extracted metrics:", metrics)

input("PRESS ENTER DO ALL 8000 SYMBOLS")
with open('tickers.txt') as f:
    symbols = f.readlines()


def throttle(t=2):
    time.sleep(2)


for symbol in symbols:
    print("Starting {}".format(symbol))
    try:
        download_10q(symbol, count=1)
    except Exception as e:
        print("Skipping Due to {}".format(e))
        pass

    # Step 2: Load the newest HTML
    filings = sorted(glob.glob("{}/10-Q_Filings/*.html".format(symbol)))
    latest = filings[-1]
    print(f"📄 Latest filing: {latest}")

    html = open(latest, encoding="utf-8").read()

    # Step 3: Split into sections (Item 1A, 2, 3, 4)
    sections = html_to_sections(html)
    print(f"🧩 Found sections: {list(sections.keys())[:5]}")

    # Step 4: Extract MD&A section and compute sentiment
    if "ITEM 2" in sections:
        sentiment = mdna_sentiment(sections["ITEM 2"])
        print(f"🧠 MD&A sentiment: {sentiment}")

    # Step 5: Extract financial tables
    metrics = extract_financials(latest)
    print("💰 Extracted metrics:", metrics)
    throttle(5)


