from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse
import shutil, os, uuid, json, re
from typing import List, Dict
from pathlib import Path
from difflib import SequenceMatcher
from hf_image import generate_images_for_topics
from langchain_groq import ChatGroq
router = APIRouter()

# Initialize LLM for flowchart generation
llm = ChatGroq(
    temperature=0,
    model_name="llama-3.1-8b-instant",
    api_key=os.getenv("GROQ_API_KEY")
)


UPLOAD_DIR = Path("uploads")
META_DIR = Path("uploads_metadata")
UPLOAD_DIR.mkdir(exist_ok=True)
META_DIR.mkdir(exist_ok=True)


def read_plain(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def chunk_text(text: str, chunk_size: int = 1200) -> List[str]:
    chunks = []
    i = 0
    L = len(text)
    while i < L:
        chunk = text[i:i+chunk_size]
        chunks.append(chunk.strip())
        i += chunk_size
    return [c for c in chunks if c]


def extract_topics_from_chunks(chunks: List[str], top_n: int = 6) -> List[str]:
    """Extract meaningful topics from chunks by finding headings and key phrases."""
    import re
    topics = []
    
    for c in chunks:
        lines = [ln.strip() for ln in c.splitlines() if ln.strip()]
        if not lines:
            continue
            
        # Priority 1: Look for headings
        for line in lines:
            # Skip noise
            if len(line) < 10 or line.lower() in ["table of contents", "index", "introduction", "conclusion"]:
                continue
                
            if (line.endswith(':') or line.isupper() or 
                re.match(r'^(\d+\.|\d+\))\s+', line) or
                line.startswith('#')):
                topic = line.replace(':', '').replace('#', '').strip()[:100]
                if topic and len(topic) > 8:
                    topics.append(topic)
                    break
        
        # Priority 2: If no heading found, extract key phrases (2-4 word chunks)
        if not topics or topics[-1] not in [t for t in topics[:-1]]:
            full_text = ' '.join(lines[:3])  # first 3 lines
            # Extract noun phrases or important terms
            words = [w for w in full_text.split() if len(w) > 3]
            if words:
                key_phrase = ' '.join(words[:4])
                if key_phrase and len(key_phrase) > 5:
                    topics.append(key_phrase[:120])
    
    # Deduplicate and remove very similar topics
    seen = []
    for t in topics:
        # Skip if too similar to existing
        skip = False
        for s in seen:
            if difflib_ratio(t.lower(), s.lower()) > 0.7:
                skip = True
                break
        if not skip:
            seen.append(t)
        if len(seen) >= top_n:
            break
    
    return seen if seen else ['Document Overview', 'Key Concepts', 'Important Details']


def difflib_ratio(a: str, b: str) -> float:
    """Simple similarity ratio between two strings."""
    return SequenceMatcher(None, a, b).ratio()


def extract_text_and_chunks(path: Path) -> Dict:
    # Minimal multi-format support: text-based files + basic fallback
    ext = path.suffix.lower()
    text = ""
    if ext in [".txt", ".py", ".json", ".md", ".csv"]:
        text = read_plain(path)
    elif ext in [".pdf"]:
        try:
            from PyPDF2 import PdfReader
            reader = PdfReader(str(path))
            pages = []
            for p in reader.pages:
                try:
                    pages.append(p.extract_text() or "")
                except Exception:
                    pass
            text = "\n".join(pages)
        except Exception:
            text = ""
    elif ext in [".docx"]:
        try:
            import docx2txt
            text = docx2txt.process(str(path)) or ""
        except Exception:
            text = ""
    elif ext in [".pptx"]:
        try:
            from pptx import Presentation
            prs = Presentation(str(path))
            slides = []
            for s in prs.slides:
                for shape in s.shapes:
                    if hasattr(shape, "text"):
                        slides.append(shape.text)
            text = "\n".join(slides)
        except Exception:
            text = ""
    elif ext in [".png", ".jpg", ".jpeg", ".tiff", ".bmp", ".gif"]:
        try:
            from PIL import Image
            import pytesseract
            img = Image.open(str(path))
            text = pytesseract.image_to_string(img)
        except Exception:
            text = ""
    else:
        text = read_plain(path)

    chunks = chunk_text(text)
    topics = extract_topics_from_chunks(chunks)
    return {"chunks": chunks, "topics": topics, "full_text": text}


@router.post("/upload_any")
async def upload_any(file: UploadFile = File(...)):
    # Save uploaded file
    fname = f"{uuid.uuid4().hex}_{file.filename}"
    path = UPLOAD_DIR / fname
    with open(path, "wb") as out:
        shutil.copyfileobj(file.file, out)

    # Delegate to new multimodal router while remaining backward compatible
    try:
        from file_router import process_file
        meta = process_file(path)
        return JSONResponse({"filename": fname, "chunks_count": meta.get("chunks", 0), "meta": meta})
    except Exception as e:
        # fallback to legacy extraction if new pipeline fails
        try:
            result = extract_text_and_chunks(path)
            meta = {"filename": fname, "original_name": file.filename, **result}
            meta_path = META_DIR / (fname + ".json")
            meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            return JSONResponse({"filename": fname, "chunks_count": len(result["chunks"]), "topics": result.get("topics")})
        except Exception:
            raise HTTPException(status_code=500, detail=f"Failed to process upload: {e}")


@router.post("/qa")
async def simple_qa(filename: str = Form(...), q: str = Form(...), top_k: int = Form(3)):
    meta_path = META_DIR / (filename + ".json")
    if not meta_path.exists():
        raise HTTPException(status_code=404, detail="file metadata not found; upload first")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    chunks = meta.get("chunks", [])
    # simple keyword match ranking
    scores = []
    q_low = q.lower()
    for i, c in enumerate(chunks):
        cnt = c.lower().count(q_low)
        # also check overlap of words
        overlap = sum(1 for w in set(q_low.split()) if w in c.lower())
        score = cnt * 3 + overlap
        scores.append((score, i, c))
    scores.sort(reverse=True, key=lambda x: x[0])
    top = [s[2] for s in scores if s[0] > 0][:top_k]
    if not top:
        return {"answer": "I cannot find the answer in the uploaded file."}
    context = "\n---\n".join(top)
    return {"answer": f"Found in document:\n\n{context}"}


@router.post("/generate_images")
async def generate_images(filenames: str = Form(...), mode: str = Form("topics"), max_images: int = Form(5)):
    """
    mode: 'topics' -> generate per-topic images
          'whole'  -> split whole content into N topics and generate images covering the whole
    """
    file_list = filenames.split(',')
    combined_topics = []
    
    for filename in file_list:
        meta_path = META_DIR / (filename + ".json")
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if mode == "topics" and meta.get("topics"):
                combined_topics.extend(meta["topics"])
            else:
                chunks = meta.get("chunks", [])
                for c in chunks:
                    lines = [ln.strip() for ln in c.splitlines() if ln.strip()]
                    if lines:
                        combined_topics.append(lines[0][:120])
                    if len(combined_topics) >= max_images * 2:
                        break

    if not combined_topics:
        return {"images": [], "error": "No topics found"}

    # Limit and deduplicate
    unique_topics = list(dict.fromkeys(combined_topics))[:max_images]
    
    images = generate_images_for_topics(unique_topics, max_images=max_images)
    return {"images": images, "query": ", ".join(unique_topics[:2])}


@router.post("/generate_flowchart")
async def generate_flowchart(filenames: str = Form(...)):
    """Generate a high-quality, professional Mermaid flowchart/mindmap representing aggregated document hierarchy."""
    file_list = filenames.split(',')
    all_chunks = []
    all_topics = []
    
    for filename in file_list:
        meta_path = META_DIR / (filename + ".json")
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            all_chunks.extend(meta.get("chunks", [])[:10]) # Take top 10 from each
            all_topics.extend(meta.get("topics", []))
    
    if not all_chunks and not all_topics:
        raise HTTPException(status_code=404, detail="No metadata found for selected files")
    
    # Use more context for better coverage
    if all_chunks:
        context = "\n---\n".join(all_chunks[:25])
    else:
        context = f"Main Topics: {', '.join(all_topics)}"
    
    prompt = f"""You are an expert information architect specializing in hierarchical conceptual mapping.
Analyze the provided educational content and create a professional, highly readable mind-map / flowchart.

Format it strictly as a Mermaid.js diagram using 'graph LR' (Left-to-Right layout).

### Requirements:
1. **Vertical Efficiency (graph LR)**:
   - Use `graph LR` to ensure the diagram is readable through vertical scrolling.
2. **Modular Organization (Subgraphs)**:
   - Group related nodes into logical clusters using `subgraph "Cluster Name" ... end`.
   - Each major topic should be its own subgraph.
3. **Professional Aesthetics**:
   - Apply these specific class definitions for vertical visual hierarchy:
     - `classDef main fill:#667eea,stroke:#fff,stroke-width:2px,color:#fff,font-weight:bold,font-size:16px`
     - `classDef sub fill:#764ba2,stroke:#fff,stroke-width:1px,color:#fff,font-size:14px`
     - `classDef detail fill:#f8f9fa,stroke:#764ba2,stroke-width:1px,color:#333,font-size:12px`
   - Use varied node shapes:
     - Root: `NodeID((Main Topic))` (Double circle)
     - Clusters: `subgraph "Category Header"`
     - Sub-topics: `NodeID{{Sub Topic}}` (Hexagon)
     - Technical details: `NodeID(Detail node)` (Rounded)
4. **Anti-Spaghetti Hierarchy**:
   - Limit the diagram to **3 hierarchical layers**.
   - **Avoid excessive crossovers**: Each node should ideally have only 1 parent.
   - Summarize complex branches into 2-3 essential nodes maximum.
5. **Output Requirements**:
   - Return ONLY the Mermaid code block starting with 'graph LR'.
   - Include all `classDef` and `NodeID:::className` assignments.

Content:
{context}
"""
    try:
        response = llm.invoke(prompt)
        mermaid_code = response.content.strip()
        
        # Clean up possible markdown wrappers
        if "```" in mermaid_code:
            match = re.search(r"```(?:mermaid)?\n?(.*?)```", mermaid_code, re.DOTALL)
            if match:
                mermaid_code = match.group(1).strip()
        
        # Ensure it doesn't return an empty or broken diagram
        if not mermaid_code or "graph " not in mermaid_code:
            mermaid_code = "graph TD\n    Root((Document Overview)):::main\n    Root --> A{{Content Extraction Error}}:::sub\n    classDef main fill:#667eea,stroke:#fff,stroke-width:2px,color:#fff,font-weight:bold\n    classDef sub fill:#764ba2,stroke:#fff,stroke-width:1px,color:#fff"

        return {"mermaid": mermaid_code}
    except Exception as e:
        print(f"FLOWCHART ERROR: {e}")
        return {"error": str(e), "mermaid": "graph TD\n    Error([Error generating flowchart]):::main\n    classDef main fill:#ff6b6b,color:#fff"}


@router.get("/list_uploads")
async def list_uploads(limit: int = 10):
    """Return recent uploaded files metadata (filename and original_name)."""
    items = []
    try:
        for p in sorted(META_DIR.glob('*.json'), key=os.path.getmtime, reverse=True)[:limit]:
            try:
                data = json.loads(p.read_text(encoding='utf-8'))
                items.append({"filename": data.get('filename'), "original_name": data.get('original_name')})
            except Exception:
                continue
    except Exception:
        pass
    return {"uploads": items}
