import os
from dotenv import load_dotenv
from langchain_postgres import PGVector
from langchain_huggingface import HuggingFaceEmbeddings

load_dotenv()
CONNECTION_STRING = os.getenv("DATABASE_URL")
COLLECTION_NAME = "study_buddy_vectors"

def test_filter():
    embeddings = HuggingFaceEmbeddings(model_name="all-mini-lm-l6-v2")
    vectorstore = PGVector(
        connection=CONNECTION_STRING,
        embeddings=embeddings,
        collection_name=COLLECTION_NAME,
        use_jsonb=True
    )
    
    test_sources = ["uploads/gesc102.pdf"]
    print(f"Testing with filter: {{'source': {{'$in': {test_sources}}}}} ")
    try:
        results = vectorstore.similarity_search("test", k=1, filter={"source": {"$in": test_sources}})
        print(f"Success! Found {len(results)} results.")
    except Exception as e:
        print(f"FAILED with $in filter: {e}")
        
    print(f"Testing with simple filter: {{'source': '{test_sources[0]}' }}")
    try:
        results = vectorstore.similarity_search("test", k=1, filter={"source": test_sources[0]})
        print(f"Success! Found {len(results)} results.")
    except Exception as e:
        print(f"FAILED with simple filter: {e}")

    print(f"Testing with list filter: {{'source': {test_sources}}}")
    try:
        results = vectorstore.similarity_search("test", k=1, filter={"source": test_sources})
        print(f"Success! Found {len(results)} results.")
    except Exception as e:
        print(f"FAILED with list filter: {e}")

if __name__ == "__main__":
    test_filter()
