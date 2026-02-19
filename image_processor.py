import os
import io
import logging
from pathlib import Path
from typing import List, Dict

logger = logging.getLogger("image_processor")
logger.setLevel(logging.INFO)

try:
    from rapidocr_onnxruntime import RapidOCR
    ocr_engine = RapidOCR()
except Exception:
    ocr_engine = None

try:
    from huggingface_hub import InferenceApi
    HF_AVAILABLE = True
except Exception:
    InferenceApi = None
    HF_AVAILABLE = False

def _vision_inference(image_bytes: bytes) -> str:
    """Call an external vision captioning API if configured via env variables.
    Falls back to a simple placeholder when not available.
    """
    model = os.environ.get("HF_VISION_MODEL")
    token = os.environ.get("HF_TOKEN")
    if model and token and InferenceApi:
        try:
            inf = InferenceApi(repo_id=model, token=token)
            # Many HF vision models accept an 'inputs' dict with image bytes
            res = inf(image_bytes, wait_for_model=True)
            # Try to extract text description
            if isinstance(res, dict) and "error" in res:
                logger.warning("HF vision error: %s", res.get("error"))
                return ""
            if isinstance(res, list):
                first = res[0]
                if isinstance(first, dict):
                    return first.get("caption") or first.get("description") or ""
                if isinstance(first, str):
                    return first
            if isinstance(res, str):
                return res
        except Exception as e:
            logger.warning("Vision inference failed: %s", e)
            return ""
    # fallback
    return ""


def _ocr_extract(image_bytes: bytes) -> str:
    try:
        if ocr_engine:
            res, _ = ocr_engine(image_bytes)
            if res:
                return " ".join([line[1] for line in res])
        else:
            # try PIL + pytesseract
            from PIL import Image
            import pytesseract
            img = Image.open(io.BytesIO(image_bytes))
            return pytesseract.image_to_string(img)
    except Exception as e:
        logger.debug("OCR failed: %s", e)
        return ""


def process_standalone_image(image_bytes: bytes, metadata: Dict = None):
    """Process a single image bytes and return a lightweight Document-like object
    with page_content = descriptive text and metadata containing image_index/page_number.
    This keeps a loose coupling with langchain Document shape (page_content, metadata).
    """
    try:
        meta = metadata or {}
        description = _vision_inference(image_bytes)
        ocr_text = _ocr_extract(image_bytes)

        # Build a descriptive text block that will be embedded as text
        parts = []
        if description:
            parts.append("Image description: " + description)
        if ocr_text:
            parts.append("OCR text: " + ocr_text)
        parts.append("Objects detected: " + (meta.get("objects", "unknown")))

        content = "\n".join(parts)

        # Create a lightweight Document-like object
        try:
            from langchain_core.documents import Document
            return Document(page_content=content, metadata={**meta, "is_image": True})
        except Exception:
            class _Doc:
                def __init__(self, page_content, metadata=None):
                    self.page_content = page_content
                    self.metadata = metadata or {}
            return _Doc(page_content=content, metadata={**meta, "is_image": True})

    except Exception as e:
        logger.exception("Failed to process image: %s", e)
        return None


def process_images_from_file(path: Path) -> List[Dict]:
    """Extract images from files (pdf, docx, html) and return a list of dicts
    each containing 'image_bytes' and 'metadata' (page_number/image_index etc.).
    """
    ext = path.suffix.lower()
    images = []
    try:
        if ext == ".pdf":
            import fitz
            doc = fitz.open(str(path))
            for i, page in enumerate(doc):
                for img_index, img in enumerate(page.get_images(full=True)):
                    xref = img[0]
                    base_image = doc.extract_image(xref)
                    img_bytes = base_image["image"]
                    images.append({"image_bytes": img_bytes, "metadata": {"page_number": i+1, "image_index": img_index}})

        elif ext == ".docx":
            try:
                from docx import Document as _Docx
                doc = _Docx(str(path))
                idx = 0
                for rel in doc.part._rels:
                    rel_obj = doc.part._rels[rel]
                    if "image" in rel_obj.target_ref:
                        img_bytes = rel_obj.target_part.blob
                        images.append({"image_bytes": img_bytes, "metadata": {"image_index": idx}})
                        idx += 1
            except Exception:
                pass

        elif ext in (".html", ".htm"):
            try:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="ignore"), "html.parser")
                for idx, img in enumerate(soup.find_all("img")):
                    src = img.get("src")
                    if not src:
                        continue
                    if src.startswith("data:"):
                        import base64
                        header, b64 = src.split(",", 1)
                        img_bytes = base64.b64decode(b64)
                        images.append({"image_bytes": img_bytes, "metadata": {"image_index": idx}})
                    else:
                        # try local file reference
                        img_path = (path.parent / src).resolve()
                        if img_path.exists():
                            images.append({"image_bytes": img_path.read_bytes(), "metadata": {"image_index": idx}})
            except Exception:
                pass

        else:
            # Not a document container
            pass

    except Exception as e:
        logger.exception("Failed extracting images from %s: %s", path, e)

    return images
