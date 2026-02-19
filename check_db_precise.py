import os
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

def check_sources_precise():
    if not DATABASE_URL:
        print("DATABASE_URL not set")
        return
        
    engine = create_engine(DATABASE_URL)
    with engine.connect() as connection:
        query = text("SELECT DISTINCT cmetadata ->> 'source' as source FROM langchain_pg_embedding;")
        results = connection.execute(query).fetchall()
        print(f"Stored sources ({len(results)}):")
        for row in results:
            source = row.source
            if source:
                print(f"--- SOURCE START ---")
                print(f"VALUE: |{source}|")
                print(f"LEN:   {len(source)}")
                print(f"HEX:   {source.encode('utf-8').hex()}")
                print(f"--- SOURCE END ---")
            else:
                print("SOURCE IS NULL")

if __name__ == "__main__":
    check_sources_precise()
