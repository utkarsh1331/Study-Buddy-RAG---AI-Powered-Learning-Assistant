import sys
import os
from pathlib import Path
import json
from dotenv import load_dotenv

# Load .env
load_dotenv()

# Add current dir to path
sys.path.append(os.getcwd())

from file_router import process_file

def mock_ingestion(file_path):
    print(f"DEBUG: Starting mock ingestion for {file_path}")
    try:
        path = Path(file_path)
        if not path.exists():
            print(f"ERROR: File {file_path} does not exist.")
            return

        print("DEBUG: Calling process_file...")
        meta = process_file(path)
        print("DEBUG: process_file returned meta.")
        print(f"DEBUG: meta['chunks'] length: {len(meta.get('chunks', []))}")
        print(f"DEBUG: meta['topics']: {meta.get('topics')}")
        
        # Check if json was written
        meta_json = Path("uploads_metadata") / (path.name + ".json")
        if meta_json.exists():
            print(f"SUCCESS: Metadata written to {meta_json}")
        else:
            print(f"FAILURE: Metadata file NOT found at {meta_json}")

    except Exception as e:
        print(f"CRASH: Caught exception in mock_ingestion: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    if len(sys.argv) > 1:
        mock_ingestion(sys.argv[1])
    else:
        print("Usage: python test_ingestion.py <path_to_docx>")
