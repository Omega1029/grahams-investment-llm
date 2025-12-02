# graph/loader.py
from neo4j import GraphDatabase

class KG:
    def __init__(self, uri, user, pwd, database=None):
        self.drv = GraphDatabase.driver(uri, auth=(user, pwd))
        self.database = database

    def close(self): self.drv.close()

    def session(self):
        return self.drv.session(database=self.database) if self.database else self.drv.session()

    def upsert_company(self, tx, ticker, cik, name):
        tx.run("""
        MERGE (c:Company {ticker:$ticker})
        ON CREATE SET c.cik=$cik, c.name=$name
        """, ticker=ticker, cik=cik, name=name)

    def add_filing(self, tx, ticker, filing):
        tx.run("""
        MATCH (c:Company {ticker:$ticker})
        MERGE (f:Filing {accession:$acc})
          ON CREATE SET f.form='10-Q', f.filingDate:$date, f.url:$url
        MERGE (c)-[:FILED]->(f)
        """, ticker=ticker, acc=filing["accession"], date=filing["date"], url=filing["url"])

    def add_metric(self, tx, ticker, metric_name, value, unit, asOf, source):
        tx.run("""
        MATCH (c:Company {ticker:$ticker})
        MERGE (m:Metric {name:$name, asOf:$asOf})
          ON CREATE SET m.value=$value, m.unit=$unit, m.source_section=$section,
                        m.page=$page, m.snippet_hash=$hash
        MERGE (c)-[:HAS_METRIC {asOf:$asOf}]->(m)
        """, ticker=ticker, name=metric_name, value=value, unit=unit,
             asOf=asOf, section=source["section"], page=source["page"], hash=source["snippet_hash"])
