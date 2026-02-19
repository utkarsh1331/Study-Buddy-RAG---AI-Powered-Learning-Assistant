import os
import uuid
import json
import logging
from pathlib import Path
from datetime import datetime

from text_loader import load_documents_from_file
from image_processor import process_images_from_file, process_standalone_image
from chunker import chunk_documents
from embedding_service import store_documents_embeddings

logger = logging.getLogger("file_router")
logger.setLevel(logging.INFO)

UPLOAD_DIR = Path("uploads")
META_DIR = Path("uploads_metadata")
IMAGE_BASE_DIR = Path("static/extracted_images")
UPLOAD_DIR.mkdir(exist_ok=True)
META_DIR.mkdir(exist_ok=True)
IMAGE_BASE_DIR.mkdir(exist_ok=True, parents=True)


def process_file(path: Path, collection_name: str = "study_buddy_vectors"):
    """Top-level orchestration: load text, extract images, chunk, embed, and write metadata."""
    try:
        logger.info(f"Processing file: {path}")
        file_type = path.suffix.lower().lstrip('.')

        # 1. Load textual documents (may include per-page metadata)
        docs = load_documents_from_file(path)

        # 2. Extract images from document (if any) and generate descriptions
        image_records = []
        try:
            raw_images = process_images_from_file(path)
            # Limit to top 15 images to avoid excessive processing time/hangs
            images_to_process = raw_images[:15]
            print(f"DEBUG: Found {len(raw_images)} images, processing top {len(images_to_process)}.")
            
            file_image_dir = IMAGE_BASE_DIR / path.name
            file_image_dir.mkdir(exist_ok=True)
            
            for i, img_rec in enumerate(images_to_process):
                # Save image bytes to disk
                img_name = f"img_{i}.png"
                img_path = file_image_dir / img_name
                img_path.write_bytes(img_rec["image_bytes"])
                
                # Update metadata to include public URL
                img_metadata = img_rec.get("metadata", {})
                img_metadata["image_url"] = f"/static/extracted_images/{path.name}/{img_name}"
                img_metadata["is_image"] = True # Explicit flag for retrieval
                
                # img_rec should contain: image_bytes, metadata
                desc_doc = process_standalone_image(img_rec["image_bytes"], img_metadata)
                if desc_doc:
                    docs.append(desc_doc)
                    image_records.append(desc_doc.metadata)
        except Exception as e:
            logger.warning(f"Image processing failed for {path.name}: {e}")

        # 3. Chunk documents (uses page-level metadata if present)
        chunks = chunk_documents(docs)

        # 4. Add standard metadata fields
        upload_ts = datetime.utcnow().isoformat()
        # Extract topics for Visual Learning
        from ingest_ext import extract_topics_from_chunks
        plain_chunks = [d.page_content for d in chunks]
        topics = extract_topics_from_chunks(plain_chunks)

        for d in chunks:
            md = d.metadata or {}
            # Standardize to forward slash for cross-platform filtering consistency
            md["source"] = f"uploads/{path.name}".replace("\\", "/")
            md.setdefault("file_name", path.name)
            md.setdefault("file_type", file_type)
            md.setdefault("upload_timestamp", upload_ts)
            d.metadata = md

        # 5. Store embeddings
        stored = store_documents_embeddings(chunks, collection_name=collection_name)

        # 6. Persist metadata summary (used by Visual Learning gallery)
        meta = {
            "filename": path.name,
            "original_name": path.name,
            "file_type": file_type,
            "upload_timestamp": upload_ts,
            "chunks": plain_chunks,
            "images": image_records,
            "topics": topics # Needed for Visual Learning
        }
        meta_path = META_DIR / (path.name + ".json")
        meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

        logger.info(f"Processed {path.name}: {len(chunks)} chunks, {len(image_records)} image items")
        return meta

    except Exception as e:
        logger.exception("Failed to process file")
        raise
