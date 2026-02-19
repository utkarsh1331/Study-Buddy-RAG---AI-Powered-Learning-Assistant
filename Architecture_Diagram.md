# Study Buddy RAG Architecture Flow

This diagram illustrates the two primary pipelines in the Study Buddy RAG system: the **Ingestion Pipeline** (how documents are stored) and the **Retrieval Pipeline** (how answers and study aids are generated).

```mermaid
graph TD
    subgraph "1. Ingestion Pipeline (Data Storage)"
        U[User Uploads File] -->|PDF, DOCX, Image| P[File Router / Processor]
        P -->|Text| T[PyMuPDF / docx2txt]
        P -->|Scanned/Image| O[RapidOCR / Computer Vision]
        T & O --> CH[Recursive Chunking - 1200 char]
        CH --> E[HuggingFace Embeddings - all-MiniLM-L6-v2]
        E -->|384D Vectors| DB[(PostgreSQL + pgvector)]
    end

    subgraph "2. Retrieval Pipeline (Data Consumption)"
        Q[User Query / Feature Request] --> QE[Query Embedding]
        QE --> BR{Balanced Retrieval Helper}
        BR -->|Filter by Filename| DB
        DB -->|Relevant Chunks| C[Context Aggregator / Deduplication]
        C -->|Synthesized Context| LLM[Llama-3.1-8b LLM - Groq]
        LLM -->|RAG Output| R[Response: Answer / Summary / Exam / Flashcard]
    end

    subgraph "3. Feature Logic"
        R -->|Regex Parser| EX[Multi-Tab Exam UI]
        R -->|JSON Parser| FL[Interactive Flashcards]
        R -->|Markdown Renderer| SU[Topic-wise Summary]
    end

    style U fill:#667eea,color:#fff,stroke:#fff,stroke-width:2px
    style DB fill:#764ba2,color:#fff,stroke:#fff,stroke-width:2px
    style LLM fill:#ff6b6b,color:#fff,stroke:#fff,stroke-width:2px
    style R fill:#48bb78,color:#fff,stroke:#fff,stroke-width:2px
```

---

## Component Breakdown

1.  **Ingestion**: Files are decomposed into text and image descriptions. These are split into overlapping chunks to maintain context and stored as mathematical vectors in Postgres.
2.  **Retriever**: When a user selects multiple files, the **Balanced Retrieval** logic ensures that the vector database returns an equal representation from *each* selected document.
3.  **Generator**: The Groq-hosted Llama-3.1 model receives the query and the retrieved context. It follows strict system prompts to generate structured study aids (Exams, Flashcards, or Q&A).
4.  **UI Rendering**: The frontend uses standard Web technologies (HTML/JS) and specific libraries like `Mermaid.js` to render the complex outputs (like flowcharts and multi-tab exams) cleanly.
