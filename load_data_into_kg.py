#!/usr/bin/env python3
"""
Load StockAnalysis folder into Neo4j using graph.loader.KG.
"""

from pathlib import Path
import json
from graph.loader import KG

# Neo4j connection
kg = KG(
    uri="bolt://localhost:7687",
    user="neo4j",
    pwd="Nib@1234",
    database="stockanalysis"   # <-- use the separate DB you created
)


def parse_intelligent_investor(path: Path):
    metrics = {}
    sentiment = {}

    section = None
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()

            if "Financial Metrics" in line:
                section = "metrics"
                continue
            if "MD&A Sentiment" in line:
                section = "sentiment"
                continue

            if ":" in line:
                key, value = line.split(":", 1)
                key = key.strip()
                value = value.strip()

                # numeric
                try:
                    if "." in value:
                        value = float(value.replace(",", ""))
                    else:
                        value = int(value.replace(",", ""))
                except:
                    pass

                if section == "metrics":
                    metrics[key] = value
                elif section == "sentiment":
                    sentiment[key] = value

    return metrics, sentiment


def parse_label(path: Path):
    with open(path) as f:
        lines = [l.strip() for l in f]
    label = lines[0]
    pct = float(lines[1].replace("Price Change:", "").replace("%", "").strip())
    return label, pct


def load_stock_analysis(base="StockAnalysis"):
    base = Path(base)

    for ticker_dir in base.iterdir():
        if not ticker_dir.is_dir():
            continue

        ticker = ticker_dir.name.upper()
        print(f"📈 Loading {ticker}...")

        # Create the company node
        with kg.session() as session:
            session.write_transaction(kg.upsert_company, ticker, None, None)

        for year_dir in ticker_dir.iterdir():
            if not year_dir.is_dir() or not year_dir.name.isnumeric():
                continue
            year = int(year_dir.name)

            for quarter_dir in year_dir.iterdir():
                if not quarter_dir.is_dir():
                    continue
                quarter = quarter_dir.name

                data_dir = quarter_dir / "Data"
                if not data_dir.exists():
                    continue

                ii_txt = data_dir / "IntelligentInvestor.txt"
                label_txt = data_dir / "label.txt"
                filing_html = data_dir / "10-Q.html"

                if not ii_txt.exists() or not label_txt.exists():
                    continue

                metrics, sentiment = parse_intelligent_investor(ii_txt)
                label, pct_change = parse_label(label_txt)

                # Save financial metrics into :Metric nodes
                asOf = f"{year}-{quarter}"

                with kg.session() as session:
                    # Store label + pct_change as metrics
                    session.write_transaction(
                        kg.add_metric,
                        ticker,
                        "label",
                        label,
                        "categorical",
                        asOf,
                        {"section": "label.txt", "page": 1, "snippet_hash": "x"}
                    )
                    session.write_transaction(
                        kg.add_metric,
                        ticker,
                        "pct_change",
                        pct_change,
                        "%",
                        asOf,
                        {"section": "label.txt", "page": 1, "snippet_hash": "y"}
                    )

                    # Store IntelligentInvestor metrics
                    for k, v in metrics.items():
                        session.write_transaction(
                            kg.add_metric,
                            ticker,
                            k,
                            v,
                            "value",
                            asOf,
                            {"section": "IntelligentInvestor", "page": 1, "snippet_hash": k}
                        )

                print(f"  ✔ Loaded {ticker} {year} {quarter}")


if __name__ == "__main__":
    load_stock_analysis()
    kg.close()
