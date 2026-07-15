from neo4j import GraphDatabase
import os
from dotenv import load_dotenv

load_dotenv()

uri = os.getenv("NEO4J_URI")
username = os.getenv("NEO4J_USERNAME")
password = os.getenv("NEO4J_PASSWORD")

driver = GraphDatabase.driver(uri, auth=(username, password))

try:
    with driver.session() as session:
        result = session.run("""
            MATCH (e:Employee)
            RETURN e.`Full Name` AS name
            LIMIT 5
        """)

        print("Connected successfully!")
        print("Sample employees:")

        for record in result:
            print("-", record["name"])
finally:
    driver.close()