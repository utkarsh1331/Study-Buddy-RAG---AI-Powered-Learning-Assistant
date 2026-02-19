import os
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

def check_sources():
    if not DATABASE_URL:
        print("DATABASE_URL not set")
        return
        
    engine = create_engine(DATABASE_URL)
    with engine.connect() as connection:
        query = text("SELECT DISTINCT cmetadata ->> 'source' as source FROM langchain_pg_embedding;")
        results = connection.execute(query).fetchall()
        print(f"Stored sources ({len(results)}):")
        for row in results:
            print(f"- {row.source}")

if __name__ == "__main__":
    check_sources()
