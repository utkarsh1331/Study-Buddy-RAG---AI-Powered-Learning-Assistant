import logging
from typing import List

logger = logging.getLogger("chunker")
logger.setLevel(logging.INFO)

try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    from langchain_core.documents import Document
except Exception:
    # Provide minimal fallback
    class Document:
        def __init__(self, page_content, metadata=None):
            self.page_content = page_content
            self.metadata = metadata or {}

    def RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=150, separators=None):
        class _Splitter:
            def __init__(self):
                self.chunk_size = chunk_size
                self.chunk_overlap = chunk_overlap
            def split_documents(self, docs):
                out = []
                for d in docs:
                    text = d.page_content or ""
                    i = 0
                    L = len(text)
                    while i < L:
                        chunk = text[i:i+chunk_size]
                        out.append(Document(page_content=chunk, metadata=d.metadata))
                        i += chunk_size - chunk_overlap
                return out
        return _Splitter()


def chunk_documents(docs: List[Document], chunk_size: int = 800, overlap: int = 150):
    """Chunk documents using RecursiveCharacterTextSplitter with required params."""
    try:
        splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=overlap,
                                                  separators=["\n\n", "\n", " ", ""]) 
        chunks = splitter.split_documents(docs)
        logger.info(f"Split into {len(chunks)} chunks")
        return chunks
    except Exception as e:
        logger.exception("Chunking failed: %s", e)
        # fallback: return original docs as single chunks
        return docs
