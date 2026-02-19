import os
import fitz
import cv2
import numpy as np
from sqlalchemy import create_engine, text
from rapidocr_onnxruntime import RapidOCR
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_postgres import PGVector
from langchain_core.documents import Document
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
CONNECTION_STRING = DATABASE_URL

_embeddings = None
_ocr_engine = None

def get_embeddings():
    global _embeddings
    if _embeddings is None:
        print("Lazy Loading Embeddings (all-MiniLM-L6-v2)...")
        _embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
    return _embeddings

def get_ocr_engine():
    global _ocr_engine
    if _ocr_engine is None:
        print("Lazy Loading OCR Engine (RapidOCR)...")
        _ocr_engine = RapidOCR()
    return _ocr_engine

def delete_vectors_by_source(source: str):
    """
    Deletes vectors associated with a specific source file.
    """
    try:
        engine = create_engine(CONNECTION_STRING)
        with engine.connect() as connection:
            # We need to find the collection id for 'pdf_docs' normally, but PGVector in langchain 
            # stores metadata in cmetadata field.
            # However, standard PGVector implementation might vary. 
            # For langchain_postgres.PGVector, it uses a table structure where cmetadata is a jsonb column.
            
            print(f"Deleting existing vectors for source versions: {source} and alternate...")
            
            alt_source = source.replace("/", "\\") if "/" in source else source.replace("\\", "/")
            
            query = text("DELETE FROM langchain_pg_embedding WHERE cmetadata ->> 'source' IN (:s1, :s2)")
            result = connection.execute(query, {"s1": source, "s2": alt_source})
            connection.commit()
            print(f"Deleted {result.rowcount} vectors total for {source} variants.")
            
    except Exception as e:
        print(f"Error deleting vectors for {source}: {e}")

def clear_vector_store():
    """
    Clears the existing vector data using direct SQL execution.
    """
    try:
        engine = create_engine(CONNECTION_STRING)
        with engine.connect() as connection:
            print("Checking current vector count...")
            result = connection.execute(text("SELECT count(*) FROM langchain_pg_embedding;"))
            count_before = result.scalar()
            print(f"Vectors before clear: {count_before}")

            print("Clearing old vector data...")
            connection.execute(text("TRUNCATE TABLE langchain_pg_embedding CASCADE;"))
            connection.execute(text("TRUNCATE TABLE langchain_pg_collection CASCADE;"))
            connection.commit()
            
            result = connection.execute(text("SELECT count(*) FROM langchain_pg_embedding;"))
            count_after = result.scalar()
            print(f"Vector store cleared. Count is now: {count_after}")
            
    except Exception as e:
        print(f"Warning: Could not clear vector store: {e}")

def process_pdf(file_path: str):
    print(f"Starting processing for: {file_path}")
    doc = fitz.open(file_path)
    all_text_debug = ""
    all_pages_docs = []

    for i, page in enumerate(doc):
        print(f"Processing page {i+1}/{len(doc)}...")
        page_text = ""
        
        # 1. Try standard text extraction
        standard_text = page.get_text().strip()
        
        if len(standard_text) > 50:
            # Used for clean digital PDFs
            page_text += standard_text
        
        # 2. Check for images (OCR) - Optimize: Only if text is very sparse and images are large
        images = page.get_images(full=True)
        if images and (len(standard_text) < 200): 
             for img_index, img in enumerate(images):
                xref = img[0]
                base_image = doc.extract_image(xref)
                
                # OPTIMIZATION: Skip small images (icons, logos, decorative lines)
                if base_image["width"] < 50 or base_image["height"] < 50:
                    continue
                    
                print(f"OCR on Image {img_index+1} (Page {i+1})...")
                image_bytes = base_image["image"]
                
                # Pass RAW bytes to RapidOCR directly (skip external preprocessing for speed)
                result, _ = get_ocr_engine()(image_bytes)
                if result:
                    page_text += "\n[Image Content]:\n"
                    for line in result:
                        page_text += line[1] + " "
                    page_text += "\n"

        # 3. Fallback: Full Page OCR if text is still empty
        if len(page_text.strip()) < 50:
            print(f"Page {i+1} yielded little text. Running Full Page OCR...")
            # OPTIMIZATION: Reduce zoom from 3 to 2 (approx 300dpi -> 200dpi, much faster)
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
            img_bytes = pix.tobytes("png")
            result, _ = get_ocr_engine()(img_bytes)
            if result:
                for line in result:
                    page_text += line[1] + " "
        
        # Debug Log
        all_text_debug += f"--- Page {i+1} ---\n{page_text}\n\n"

        all_pages_docs.append(Document(
            page_content=page_text, 
            metadata={"source": f"uploads/{os.path.basename(file_path)}", "page": i+1}
        ))

    # Write debug file
    with open("last_extracted_text.log", "w", encoding="utf-8") as f:
        f.write(all_text_debug)

    # Split text
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1200, 
        chunk_overlap=150,
        separators=["\n\n", "\n", " ", ""]
    )
    docs = text_splitter.split_documents(all_pages_docs)
    print(f"Generated {len(docs)} chunks from {len(doc)} pages.")

    # Store in pgvector
    print(f"Syncing {len(docs)} chunks to PGVector...")
    if docs:
        vector_store = PGVector.from_documents(
            embedding=get_embeddings(),
            documents=docs,
            collection_name="study_buddy_vectors",
            connection=CONNECTION_STRING,
            use_jsonb=True,
        )
    print("Processing complete and vectors stored.")
    return len(docs)

def get_vector_store():
    return PGVector(
        embeddings=get_embeddings(),
        collection_name="study_buddy_vectors",
        connection=CONNECTION_STRING,
        use_jsonb=True,
    )
