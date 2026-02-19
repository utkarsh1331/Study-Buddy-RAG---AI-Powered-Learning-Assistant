# Study Buddy RAG - AI Powered Learning Assistant

Study Buddy RAG is a sophisticated **Retrieval-Augmented Generation (RAG)** platform designed to transform your educational documents into interactive study aids. Using the power of LLMs (Llama-3.1 via Groq) and Vector Databases (PostgreSQL + pgvector), it provides a seamless learning experience from single or multiple documents.

## 🚀 Features

- **Multimodal Ingestion**: Supports PDF, DOCX, PPTX, and Image files with integrated OCR (RapidOCR).
- **Interactive Q&A**: Ask questions about your documents and get precise answers with source citations.
- **Smart Summarization**: Generate structured, topic-wise summaries of one or more documents.
- **AI Exam Generation**: Instant creation of 5 distinct exam papers with varying difficulty (MCQs, Short & Long Answers).
- **Dynamic Flashcards**: Learn key terms and definitions extracted automatically from your study materials.
- **Balanced Retrieval**: Unique algorithm ensure all selected documents are equally represented in generated content.
- **Ice Cool UI**: A premium, responsive dark-mode interface designed for long study sessions.

## 🛠️ Tech Stack

- **Backend**: FastAPI (Python)
- **Database**: PostgreSQL with `pgvector` extension
- **LLM**: Llama-3.1-8b-instant (Groq)
- **Embeddings**: HuggingFace (`all-MiniLM-L6-v2`)
- **Frontend**: Bootstrap 5, Jinja2, Mermaid.js (for flowcharts)

## 🏗️ Installation & Setup

### 1. Prerequisites
- Python 3.9+
- PostgreSQL with `pgvector` enabled

### 2. Clone the Repository
```bash
git clone <your-repo-url>
cd Study_buddy_RAG
```

### 3. Create Virtual Environment
```bash
python -m venv venv
.\venv\Scripts\activate  # On Windows
# source venv/bin/activate # On Mac/Linux
```

### 4. Install Dependencies
```bash
pip install -r requirements.txt
```

### 5. Environment Variables
Create a `.env` file in the root directory:
```env
DATABASE_URL=postgresql://user:password@localhost:5432/dbname
GROQ_API_KEY=your_groq_api_key
HF_TOKEN=your_huggingface_token
SECRET_KEY=your_session_secret_key
```

### 6. Run the Application
```bash
python main.py
```
Open `http://localhost:8005` in your browser.

## 📁 Project Structure

- `main.py`: Core FastAPI application and API routes.
- `rag_service.py`: Vector search and context retrieval engine.
- `ingest_ext.py`: Multi-format document parser and processor.
- `image_processor.py`: OCR and Computer Vision logic.
- `templates/`: HTML UI components.
- `static/`: CSS and Client-side JS.

## 📄 License
Distributed under the MIT License. See `LICENSE` for more information.
