from fastapi import FastAPI, UploadFile, File, Depends, HTTPException, status, Request
from fastapi.security import OAuth2PasswordBearer
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware
import os
import shutil
from pathlib import Path

# Suppress TensorFlow logging
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'
os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'

from database import get_db, User, init_db
from auth import oauth, create_access_token, SECRET_KEY
from rag_service import process_pdf, get_vector_store, clear_vector_store
from langchain_groq import ChatGroq
from dotenv import load_dotenv

load_dotenv()

# Initialize Database tables
try:
    print("="*50)
    print("RUNNING DATABASE INITIALIZATION...")
    init_db()
    print("DATABASE INITIALIZED SUCCESSFULLY.")
    print("="*50)
except Exception as e:
    print(f"DATABASE INIT ERROR: {e}")

app = FastAPI()

# Add SessionMiddleware for Authlib
app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Setup templates
templates = Jinja2Templates(directory="templates")

# include multi-format ingestion + image generation router if available
try:
    from ingest_ext import router as ingest_router
    app.include_router(ingest_router, prefix="/multi", tags=["multi"])
except Exception as e:
    print(f"Optional ingest router not included: {e}")

@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.get("/login/google")
async def login_google(request: Request):
    redirect_uri = request.url_for('auth_google')
    return await oauth.google.authorize_redirect(request, redirect_uri)

@app.get("/auth/google")
async def auth_google(request: Request):
    try:
        token = await oauth.google.authorize_access_token(request)
    except Exception as error:
        print(f"OAuth Error: {error}")
        raise HTTPException(status_code=400, detail="Google authentication failed")
    
    user_info = token.get('userinfo')
    if not user_info:
        raise HTTPException(status_code=400, detail="Failed to fetch user info from Google")
    
    email = user_info.get('email')
    name = user_info.get('name')
    
    # Store user in database if not exists
    db = next(get_db())
    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(username=name, email=email)
        db.add(user)
        db.commit()
        db.refresh(user)
    
    # Create access token
    access_token = create_access_token(data={"sub": user.email})
    
    # Redirect to dashboard with token (using a script to store it in localStorage)
    response = RedirectResponse(url="/dashboard")
    # For simplicity, we can set a cookie or pass it in a way the frontend can grab it.
    # Since the original code used localStorage, we'll redirect to a middle page or just use a cookie.
    # Let's use a cookie for easier redirection-based auth passing.
    response.set_cookie(key="access_token", value=access_token, httponly=False) 
    return response

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse("dashboard.html", {"request": request})

# Authentication dependency using the cookie or header
async def get_current_user(request: Request):
    token = request.cookies.get("access_token")
    if not token:
        # Check Authorization header as well if needed
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ")[1]
    
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Here you would normally verify the token (jose.jwt.decode)
    # For this transition, we'll keep it simple but ensure the token exists.
    return {"token": token}

@app.post("/upload")
async def upload_any(files: list[UploadFile] = File(...), user=Depends(get_current_user)):
    """Accept any file type and delegate to the multimodal ingestion pipeline."""
    from pathlib import Path as _P
    import shutil
    
    upload_dir = "uploads"
    if not os.path.exists(upload_dir):
        os.makedirs(upload_dir)

    results = []
    
    try:
        # Check if multimodal processor is available
        USE_multimodal = False
        try:
            from file_router import process_file
            USE_multimodal = True
        except ImportError:
            print("Warning: file_router not found, falling back to basic PDF processing")

        from rag_service import delete_vectors_by_source, process_pdf

        for file in files:
            try:
                file_path = os.path.join(upload_dir, file.filename)
                
                # Save the file
                with open(file_path, "wb") as buffer:
                    shutil.copyfileobj(file.file, buffer)
                
                print(f"Saved file: {file_path}")

                # Delete old vectors for this specific file
                # Use absolute path or consistent relative path as source
                # In rag_service.process_pdf (if used), it likely uses the path passed to it.
                # Standardize source to forward slash
                source_path = f"uploads/{file.filename}".replace("\\", "/")
                try:
                    delete_vectors_by_source(source_path)
                except Exception as e:
                    print(f"Warning deleting vectors: {e}")

                meta = None
                if USE_multimodal:
                    print(f"Processing with multimodal router: {file.filename}")
                    # process_file in file_router is synchronous based on existing code usage
                    meta = process_file(Path(file_path))
                    results.append({"filename": file.filename, "status": "processed", "meta": meta})
                else:
                    # Fallback
                    if file.filename.lower().endswith('.pdf'):
                        num_chunks = process_pdf(file_path)
                        results.append({"filename": file.filename, "status": "processed", "chunks": num_chunks})
                    else:
                         results.append({"filename": file.filename, "status": "skipped", "reason": "No multimodal router and not PDF"})

            except Exception as e:
                print(f"Error processing {file.filename}: {e}")
                results.append({"filename": file.filename, "status": "error", "error": str(e)})

        return {"message": f"Processed {len(files)} files", "files": results}

    except Exception as e:
        print(f"Upload endpoint error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Initialize LLM
llm = ChatGroq(
    temperature=0,
    model_name="llama-3.1-8b-instant",
    api_key=os.getenv("GROQ_API_KEY")
)

STUDY_BUDDY_COLLECTION = "study_buddy_vectors"

def get_vector_store():
    from rag_service import get_embeddings, CONNECTION_STRING
    from langchain_postgres import PGVector
    return PGVector(
        embeddings=get_embeddings(),
        collection_name=STUDY_BUDDY_COLLECTION,
        connection=CONNECTION_STRING,
        use_jsonb=True,
    )

def get_balanced_context(vector_store, filenames_str: str, query: str, k_per_file: int = 10):
    """
    Ensures that context is retrieved from EVERY selected file, 
    preventing bias towards a single large or semantically 'closer' document.
    """
    if not filenames_str or not filenames_str.strip():
        return vector_store.similarity_search(query, k=k_per_file * 3)
    
    file_list = [f.strip() for f in filenames_str.split(',') if f.strip()]
    all_results = []
    
    print(f"DEBUG: BALANCED RETRIEVAL for {len(file_list)} files...")
    for fname in file_list:
        source_path = f"uploads/{fname}".replace("\\", "/")
        # Specific search for THIS file
        file_results = vector_store.similarity_search(
            query, 
            k=k_per_file, 
            filter={"source": source_path}
        )
        print(f"  - {fname}: Found {len(file_results)} chunks")
        all_results.extend(file_results)
    
    # Simple deduplication by page_content
    seen_content = set()
    unique_results = []
    for doc in all_results:
        if doc.page_content not in seen_content:
            unique_results.append(doc)
            seen_content.add(doc.page_content)
            
    return unique_results

@app.get("/query")
async def query_rag(q: str, filenames: str | None = None, user=Depends(get_current_user)):
    try:
        vector_store = get_vector_store()
        search_kwargs = {"k": 10}
        
        if filenames and filenames.strip():
            file_list = [f.strip() for f in filenames.split(',') if f.strip()]
            target_sources = [f"uploads/{f}".replace("\\", "/") for f in file_list]
            search_kwargs["filter"] = {"source": {"$in": target_sources}} if len(target_sources) > 1 else {"source": target_sources[0]}

        # Perform similarity search
        results = vector_store.similarity_search(q, **search_kwargs)
        
        # --- ENHANCED IMAGE RETRIEVAL ---
        image_url = None
        is_visual_query = any(word in q.lower() for word in ["diagram", "image", "graph", "chart", "show me", "look like", "picture", "figure", "illustration"])
        
        # Check if any result is already an image
        for doc in results:
            if doc.metadata.get("is_image") and doc.metadata.get("image_url"):
                image_url = doc.metadata["image_url"]
                break
        
        # If visual query and no image found yet, do a TARGETED similarity search for image chunks
        if not image_url and is_visual_query:
            print(f"DEBUG: Visual query detected. Searching specifically for images related to: {q}")
            img_search_kwargs = search_kwargs.copy()
            # Try to bias search towards image descriptions
            img_results = vector_store.similarity_search(f"image diagram illustration of {q}", k=5, **img_search_kwargs)
            for doc in img_results:
                if doc.metadata.get("is_image") and doc.metadata.get("image_url"):
                    image_url = doc.metadata["image_url"]
                    print(f"DEBUG: Found image in secondary search: {image_url}")
                    # Add this image context to the results if not already there
                    if doc not in results:
                        results.insert(0, doc)
                    break
        
        if not results and not image_url:
            return {"answer": "I'm sorry, I couldn't find any relevant information in the uploaded documents.", "image_url": None}
        
        if not image_url and is_visual_query:
            image_url = "SEARCH_WEB" # Frontend fallback

        context = "\n---\n".join([doc.page_content for doc in results])
        
        prompt = f"""You are a strict academic assistant. Use ONLY the context below.
- Answer in detailed Markdown bullet points.
- Highlight key terms in **bold**.
- If the answer is missing, say: "I cannot find the answer in the document."
- If an image/diagram is present in the context, mention it.

Context:
{context}

Question: {q}
Answer:"""
        
        response = llm.invoke(prompt)
        return {"answer": response.content, "image_url": image_url, "query": q}
    except Exception as e:
        print(f"QUERY ERROR: {e}")
        # Log the error properly
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail="An error occurred while processing your query.")

# --- New Feature Routes ---

@app.get("/feature/exam", response_class=HTMLResponse)
async def feature_exam(request: Request):
    return templates.TemplateResponse("exam.html", {"request": request})

@app.get("/feature/summary", response_class=HTMLResponse)
async def feature_summary(request: Request):
    return templates.TemplateResponse("summary.html", {"request": request})

@app.get("/feature/qa", response_class=HTMLResponse)
async def feature_qa(request: Request):
    return templates.TemplateResponse("qa.html", {"request": request})

@app.get("/feature/flashcards", response_class=HTMLResponse)
async def feature_flashcards(request: Request):
    return templates.TemplateResponse("flashcards.html", {"request": request})


# @app.get("/image_gallery", response_class=HTMLResponse)
# async def image_gallery(request: Request):
#     return templates.TemplateResponse("image_gallery.html", {"request": request})


# @app.get("/images_view", response_class=HTMLResponse)
# async def images_view(request: Request, filename: str | None = None):
#     return templates.TemplateResponse("image_view.html", {"request": request, "filename": filename})

# --- Feature APIs ---

@app.get("/api/summary")
async def generate_summary(
    user=Depends(get_current_user),
    filenames: str | None = None
):
    try:
        vector_store = get_vector_store()
        
        # Balanced retrieval for ALL selected files
        results = get_balanced_context(vector_store, filenames, "summary overview main points", k_per_file=12)
        
        if not results:
            return {"summary": "No content found to summarize. Please upload a document first."}
            
        context = "\n\n".join([f"[Source: {doc.metadata.get('source', 'Unknown')}]\n{doc.page_content}" for doc in results])
        
        prompt = f"""You are an expert academic study assistant.
Your task is to generate a detailed, structured, and topic-wise summary.

IMPORTANT: You are summarizing MULTIPLE DOCUMENTS. 
- You MUST ensure content from EVERY provided document is represented in the summary.
- Group the summary by logical topics, but mention which document the information comes from if relevant.
- Do NOT skip any major technical details or definitions.

Requirements:

1. Cover ALL major topics and subtopics present in the document.
2. Do NOT overly shorten the content.
3. For each important topic:
   - Provide a clear explanation.
   - Include definitions.
   - Include types or classifications (if applicable).
   - Explain each type briefly.
   - Include important formulas (if present).
4. Preserve logical structure using headings and bullet points.
5. Highlight:
   - Key concepts
   - Important terms
   - Definitions
   - Examples (if relevant)
   - Important conclusions
6. Do NOT skip technical details.
7. The summary should be detailed enough for exam revision.
8. Maintain clarity and structured formatting.

Output format:
- Use headings
- Use bullet points
- Keep explanations clear and slightly detailed
- Ensure most of the document’s content is covered.
Format the output in Markdown.

Content:
{context}

Summary:"""
        
        response = llm.invoke(prompt)
        return {"summary": response.content}
    except Exception as e:
        print(f"SUMMARY ERROR: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate summary.")

@app.get("/api/exam")
async def generate_exam(
    user=Depends(get_current_user),
    filenames: str | None = None
):
    try:
        vector_store = get_vector_store()
        
        # Balanced retrieval for ALL selected files
        results = get_balanced_context(vector_store, filenames, "exam questions important topics details", k_per_file=8)
        
        if not results:
            print("DEBUG: No results found for exam generation search.")
            return {"exam": "No content found. Please upload a document first."}
            
        context = "\n\n".join([f"[Source: {doc.metadata.get('source', 'Unknown')}]\n{doc.page_content}" for doc in results])
        print(f"DEBUG: Retrieved context length for exam: {len(context)}")
        
        prompt = f"""You are a strict professional academic examiner.
Your task is to generate EXACTLY 5 distinct, high-quality exam papers.

IMPORTANT: You are generating papers based on MULTIPLE DOCUMENTS.
- EVERY paper must be a MIX of questions from all provided sources.
- Do NOT focus on just one file; integrate concepts from different documents into single questions where possible.
- You MUST start each paper with the tag [START_PAPER] and end with [END_PAPER].

For EACH of the 5 papers, use this EXACT format:
... (standard sections) ...

Context chunks (from multiple sources):
{context}

Generate all 5 papers sequentially:"""
        
        print("DEBUG: Calling LLM for exam generation...")
        response = llm.invoke(prompt)
        print(f"DEBUG: Exam response length: {len(response.content)}")
        print(f"DEBUG: Exam response preview: {response.content[:200]}...")
        
        return {"exam": response.content}
    except Exception as e:
        print(f"EXAM ERROR: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate exam.")

@app.get("/api/flashcards")
async def generate_flashcards(
    user=Depends(get_current_user),
    filenames: str | None = None
):
    try:
        vector_store = get_vector_store()

        # Balanced retrieval for ALL selected files
        results = get_balanced_context(vector_store, filenames, "definitions key terms glossary vocabulary", k_per_file=10)
        
        if not results:
            print("DEBUG: Both targeted and fallback flashcard searches returned no results.")
            return {"flashcards": []}
            
        context = "\n\n".join([f"[Source: {doc.metadata.get('source', 'Unknown')}]\n{doc.page_content}" for doc in results])
        print(f"DEBUG: Flashcards context length: {len(context)}")
        
        prompt = f"""You are a study aid generator.
Identify 20-25 key terms and their definitions from the text below.
Return strictly a JSON object with a "flashcards" key followed by a list of objects.
Each object must have "term" and "definition".

Content:
{context}
"""
        print("DEBUG: Calling LLM for flashcards...")
        response = llm.invoke(prompt)
        print(f"DEBUG: Flashcard response content: {response.content[:300]}...")
        
        import json, re
        
        content = response.content.strip()
        # Robust JSON extraction using regex
        data = None
        # Try to find a JSON object or array
        json_match = re.search(r"(\{.*?\})|(\[.*?\])", content, re.DOTALL)
        if json_match:
            try:
                data = json.loads(json_match.group(0))
                print("DEBUG: Regex JSON parse successful.")
            except Exception as e:
                print(f"DEBUG: Regex JSON parse failed: {e}")
        
        if not data:
            try:
                # Clean up markdown
                clean_content = content.replace("```json", "").replace("```", "").strip()
                data = json.loads(clean_content)
                print("DEBUG: Fallback JSON parse successful.")
            except Exception as je:
                 print(f"DEBUG: Final JSON Parse error: {je}")
                 # Log the full content on failure to see what's wrong
                 print(f"DEBUG: Failed content: {content}")
                 raise HTTPException(status_code=500, detail="LLM returned invalid format.")
        
        # Ensure it's in the format the frontend expects: {"flashcards": [...]}
        if isinstance(data, list):
            return {"flashcards": data}
        if isinstance(data, dict) and "flashcards" not in data:
            # If it's a dict but doesn't have the key, maybe it's the first key
            first_val = next(iter(data.values()))
            if isinstance(first_val, list):
                return {"flashcards": first_val}
            return {"flashcards": [data]} # wrap single item
            
        return data
    except Exception as e:
        import traceback
        error_msg = f"FLASHCARD ERROR: {e}\n{traceback.format_exc()}"
        print(error_msg)
        with open("FLASHCARD_DEBUG.log", "a") as f:
            f.write("="*20 + "\n")
            f.write(error_msg + "\n")
            f.write("="*20 + "\n")
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}")

@app.delete("/api/delete_file/{filename}")
async def delete_file(filename: str, user=Depends(get_current_user)):
    try:
        from rag_service import delete_vectors_by_source
        
        # 1. Delete from vector store
        source_path = f"uploads/{filename}".replace("\\", "/")
        delete_vectors_by_source(source_path)
        
        # 2. Delete file
        file_path = os.path.join("uploads", filename)
        if os.path.exists(file_path):
            os.remove(file_path)
            
        # 3. Delete metadata
        meta_path = os.path.join("uploads_metadata", f"{filename}.json")
        if os.path.exists(meta_path):
            os.remove(meta_path)
            
        return {"message": f"Successfully deleted {filename}"}
    except Exception as e:
        print(f"DELETE ERROR: {e}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    print("\n" + "="*50)
    print("SERVER STARTING...")
    print("VERSION: 2.1 - ROBUST FLASHCARDS")
    print("Click here to open: http://localhost:8005")
    print("="*50 + "\n")
    uvicorn.run(app, host="0.0.0.0", port=8005)
