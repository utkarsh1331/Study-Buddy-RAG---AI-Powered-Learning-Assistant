import os
import logging
from pathlib import Path
from typing import List

logger = logging.getLogger("text_loader")
logger.setLevel(logging.INFO)

try:
    from langchain_core.documents import Document
except Exception:
    # minimal Document fallback
    class Document:
        def __init__(self, page_content, metadata=None):
            self.page_content = page_content
            self.metadata = metadata or {}

def load_documents_from_file(path: Path) -> List[Document]:
    """Load text from a variety of file types and return a list of Documents.
    Preserve page numbers and basic metadata where possible.
    """
    ext = path.suffix.lower()
    docs = []
    try:
        if ext == ".pdf":
            # lazy import to avoid hard dependency at module import time
            import fitz
            doc = fitz.open(str(path))
            for i, page in enumerate(doc):
                text = page.get_text() or ""
                docs.append(Document(page_content=text, metadata={"page_number": i+1}))

        elif ext in (".txt", ".py", ".md", ".csv", ".json"):
            text = path.read_text(encoding="utf-8", errors="ignore")
            docs.append(Document(page_content=text, metadata={"page_number": 1}))

        elif ext == ".docx":
            try:
                import docx
                doc = docx.Document(str(path))
                full = []
                for para in doc.paragraphs:
                    full.append(para.text)
                text = "\n".join(full)
                docs.append(Document(page_content=text, metadata={"page_number": 1}))
            except Exception:
                text = path.read_text(encoding="utf-8", errors="ignore")
                docs.append(Document(page_content=text, metadata={"page_number": 1}))

        elif ext in (".pptx",):
            try:
                from pptx import Presentation
                prs = Presentation(str(path))
                slides = []
                for s in prs.slides:
                    for shape in s.shapes:
                        if hasattr(shape, "text"):
                            slides.append(shape.text)
                docs.append(Document(page_content="\n".join(slides), metadata={"page_number": 1}))
            except Exception:
                text = path.read_text(encoding="utf-8", errors="ignore")
                docs.append(Document(page_content=text, metadata={"page_number": 1}))

        elif ext in (".ipynb",):
            try:
                import nbformat
                nb = nbformat.read(str(path), as_version=4)
                cells = []
                for c in nb.cells:
                    if c.cell_type == "markdown":
                        cells.append(c.source)
                    elif c.cell_type == "code":
                        cells.append("# code\n" + c.source)
                docs.append(Document(page_content="\n\n".join(cells), metadata={"page_number": 1}))
            except Exception:
                text = path.read_text(encoding="utf-8", errors="ignore")
                docs.append(Document(page_content=text, metadata={"page_number": 1}))

        else:
            # fallback: attempt to read as text
            text = path.read_text(encoding="utf-8", errors="ignore")
            docs.append(Document(page_content=text, metadata={"page_number": 1}))

    except Exception as e:
        logger.exception("Failed to load text from %s: %s", path, e)
        # return an empty document to avoid breaking pipeline
        docs.append(Document(page_content="", metadata={"page_number": 1}))

    return docs
