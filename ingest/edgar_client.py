# ingest/edgar_client.py
import requests
from pathlib import Path

UA = {"User-Agent": "Your Name your.email@example.com"}

def cik_for(ticker: str) -> str:
    j = requests.get("https://www.sec.gov/files/company_tickers.json", headers=UA).json()
    for v in j.values():
        if v["ticker"].upper() == ticker.upper():
            return str(v["cik_str"]).zfill(10)
    raise ValueError("Ticker not found")

def recent_filings(cik: str, form="10-Q", n=8):
    j = requests.get(f"https://data.sec.gov/submissions/CIK{cik}.json", headers=UA).json()
    rec = j["filings"]["recent"]
    out = []
    for i, f in enumerate(rec["form"]):
        if f == form:
            out.append({
                "accession": rec["accessionNumber"][i].replace("-", ""),
                "date": rec["filingDate"][i],
                "doc": rec["primaryDocument"][i]
            })
            if len(out) >= n: break
    return out

def download_10q(ticker: str, count=4):
    cik = cik_for(ticker)
    filings = recent_filings(cik, "10-Q", count)
    outdir = Path(f"{ticker.upper()}/10-Q_Filings")
    outdir.mkdir(parents=True, exist_ok=True)
    for f in filings:
        url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{f['accession']}/{f['doc']}"
        r = requests.get(url, headers=UA)
        p = outdir / f"{cik}_{f['date']}.html"
        p.write_text(r.text, encoding="utf-8")
        print("Saved", p)


def main():
    download_10q("AAPL", count=2)


if __name__ == "__main__":
    main()
