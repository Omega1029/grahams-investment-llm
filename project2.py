from faker import Faker
from neo4j import GraphDatabase
import random
import datetime

fake = Faker()
driver = GraphDatabase.driver("bolt://localhost:7687", auth=("neo4j", "Nib@1234"))

# --- Create Nodes ---
def create_person(tx):
    tx.run("""
        CREATE (:Person {
            id: $id, name: $name, nationality: $nat, dob: $dob, role: $role
        })
    """, id=fake.uuid4(), name=fake.name(),
         nat=fake.country(), dob=str(fake.date_of_birth(minimum_age=25, maximum_age=70)),
         role=random.choice(["CEO","CFO","Investor","Manager"]))

def create_company(tx):
    tx.run("""
        CREATE (:Company {
            id: $id, name: $name, reg_id: $reg, country: $country, industry: $industry
        })
    """, id=fake.uuid4(), name=fake.company(),
         reg=fake.uuid4(), country=fake.country(),
         industry=fake.job().split(" ")[-1])

def create_account(tx):
    tx.run("""
        CREATE (:Account {
            id: $id, balance: $bal, type: $type
        })
    """, id=fake.uuid4(),
         bal=round(random.uniform(1000,100000),2),
         type=random.choice(["checking","savings"]))

def create_instrument(tx):
    tx.run("""
        CREATE (:Instrument {
            id: $id, ticker: $ticker, type: $type, price: $price
        })
    """, id=fake.uuid4(),
         ticker=fake.lexify(text="???").upper(),
         type=random.choice(["stock","bond","derivative"]),
         price=round(random.uniform(10,1000),2))

def create_address(tx):
    tx.run("""
        CREATE (:Address {
            id: $id, street: $street, city: $city, country: $country
        })
    """, id=fake.uuid4(), street=fake.street_address(),
         city=fake.city(), country=fake.country())

def create_transaction(tx):
    tx.run("""
        CREATE (:Transaction {
            id: $id, amount: $amt, date: $date, type: $type
        })
    """, id=fake.uuid4(),
         amt=round(random.uniform(50,5000),2),
         date=str(fake.date_this_decade()),
         type=random.choice(["transfer","deposit","withdrawal","payment"]))

# --- Relationships ---
def link_person_account(tx):
    tx.run("""
        MATCH (p:Person), (a:Account)
        WITH p, a ORDER BY rand() LIMIT 1
        CREATE (p)-[:OWNS {
            percentage: toInteger(rand()*100),
            start_date: date($date)
        }]->(a)
    """, date=str(fake.date_this_year()))  # 👈 fake date within this year


def link_entity_address(tx):
    tx.run("""
        MATCH (ad:Address), (e)
        WHERE e:Person OR e:Company
        WITH ad, e ORDER BY rand() LIMIT 1
        CREATE (e)-[:LINKED_TO {
            verified: rand() > 0.5,
            kyc_date: date($date)
        }]->(ad)
    """, date=str(fake.date_between(start_date="-1y", end_date="today")))  # 👈 fake date in past year


def link_accounts_transaction(tx):
    tx.run("""
        MATCH (a1:Account), (a2:Account)
        WHERE a1 <> a2
        WITH a1, a2 ORDER BY rand() LIMIT 1
        CREATE (a1)-[:TRANSACTS_WITH {
            amount: round(rand()*10000,2),
            date: date($date),
            currency: 'USD',
            type: 'transfer'
        }]->(a2)
    """, date=str(fake.date_between(start_date="-30d", end_date="today")))  # 👈 past 30 days


def link_person_company(tx):
    tx.run("""
        MATCH (p:Person), (c:Company)
        WITH p, c ORDER BY rand() LIMIT 1
        CREATE (p)-[:MANAGES]->(c)
    """)

def link_company_subsidiary(tx):
    tx.run("""
        MATCH (c1:Company), (c2:Company)
        WHERE c1 <> c2
        WITH c1, c2 ORDER BY rand() LIMIT 1
        CREATE (c1)-[:SUBSIDIARY_OF {ownership: toInteger(rand()*100)}]->(c2)
    """)


def link_entity_instrument(tx):
    tx.run("""
        MATCH (i:Instrument), (e)
        WHERE e:Person OR e:Company
        WITH i, e ORDER BY rand() LIMIT 1
        CREATE (e)-[:HOLDS {quantity: toInteger(rand()*500), acquisition: date()}]->(i)
    """)



# --- Populate Graph ---
with driver.session(database="fintech") as session:
    for _ in range(200): session.execute_write(create_person)
    for _ in range(100): session.execute_write(create_company)
    for _ in range(300): session.execute_write(create_account)
    for _ in range(100): session.execute_write(create_instrument)
    for _ in range(150): session.execute_write(create_address)
    for _ in range(400): session.execute_write(create_transaction)

    # relationships
    for _ in range(300): session.execute_write(link_person_account)
    for _ in range(150): session.execute_write(link_person_company)
    for _ in range(50):  session.execute_write(link_company_subsidiary)
    for _ in range(205): session.execute_write(link_accounts_transaction)
    for _ in range(200): session.execute_write(link_entity_instrument)
    for _ in range(200): session.execute_write(link_entity_address)
