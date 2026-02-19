# Study Buddy RAG: Zero to Advanced Technical Guide

## 1. Executive Summary: What is Study Buddy RAG?
Study Buddy RAG is an advanced **Retrieval-Augmented Generation (RAG)** system. Unlike standard AI that relies only on its training data, this system "reads" your specific documents (PDFs, Images, Docs) and uses them as a private knowledge base to generate accurate, source-verified study materials.

---

## 2. Theoretical Architecture (The RAG Pipeline)

The system follows a 4-stage "Lifecycle of a Document":

### Stage 1: Multimodal Ingestion (The "Eyes")
- **Conceptual View**: The AI must see and understand different formats just like a human.
- **Tools**: `PyMuPDF` (text), `RapidOCR` (scanned images), `Pillow` (image formatting).
- **Advanced Logic**: When a PDF contains an image, the system doesn't just skip it. It runs OCR to extract text *and* uses **HF Vision Inference** to describe the image content (e.g., "A graph showing upward stock trends"). This description is then embedded so you can "search" for topics inside images.

### Stage 2: Chunking & Embedding (The "Memory")
- **Semantic Splitting**: We use `RecursiveCharacterTextSplitter`. Instead of splitting by fixed length, it looks for natural breaks like `\n\n` (paragraphs) to keep context together.
- **The Vector Space**: Each chunk is converted into a **384-dimensional vector** using the `all-MiniLM-L6-v2` model. This model maps the *meaning* of words into mathematical coordinates.
- **Why this model?**: It's extremely fast and lightweight while maintaining high "Reasoning Density" for educational text.

### Stage 3: Vector Storage (The "Infinite Library")
- **Database**: `PostgreSQL` + `pgvector`.
- **Relational Power**: Unlike standalone vector DBs, using Postgres allows us to store complex metadata (source filename, page number, image flags) alongside the vectors.
- **Filtering**: We use strict metadata filtering so your queries are isolated to the specific files you selected on the dashboard.

### Stage 4: Balanced Retrieval & Generation (The "Brain")
- **The Retriever**: When you ask a question, the system converts it to a vector and finds the closest chunks in the database.
- **Balanced Logic (Advanced)**: Standard RAG often biases towards the largest document. We implement **Per-File Balanced Retrieval**, forcing the system to pull an equal number of relevant chunks from *every* selected document.
- **The LLM**: We use **Llama-3.1-8b-instant** via Groq. Groq's LPU (Language Processing Unit) architecture allows for generation speeds of 200+ tokens/sec, making the app feel real-time.

---

## 3. The Technical Tech Stack

### Backend Logic
| Component | Technology | Role |
| :--- | :--- | :--- |
| **Orchestration** | `LangChain` | The glue connecting LLMs, Vector DBs, and Document Loaders. |
| **API Framework** | `FastAPI` | Asynchronous handling of multiple user requests and file uploads. |
| **Authentication** | `Authlib` + `JWT` | Google OAuth2 integration and secure session management via cookies. |

### Models & Intelligence
| Component | Model Name | Role |
| :--- | :--- | :--- |
| **Large Language Model** | `Llama-3.1-8b-instant` | Reasoning, Exam generation, Summarization. |
| **Text Embeddings** | `all-MiniLM-L6-v2` | Converting text to math for search. |
| **OCR Engine** | `RapidOCR` | High-speed text extraction from scanned nodes. |
| **Vision Model** | `HF Inference` | Summarizing visual content into searchable text. |

---

## 4. Advanced RAG Functionalities

### A. Balanced Context Aggregation
Instead of a single search:
`Context = VectorDB.search(query, k=30, files=[A, B, C])`
We do:
`Context = [FileA.search(10) + FileB.search(10) + FileC.search(10)]`
**Why?** This prevents one file from "drowning out" others, ensuring your Exam Papers are a true mix of all your study materials.

### B. Visual Re-ranking (Implicit)
If a user asks about "diagrams" or "charts", the system identifies the "Visual Intent" and triggers a secondary search specifically for chunks marked with `is_image: True`. This prioritizes visual content when the user is looking for diagrams.

### C. Synthesis Prompting
We use "Few-Shot" prompting style for Exam Generation. The AI is given empty templates and instructed to fill them using ONLY the retrieved chunks, reducing hallucinations to near-zero.

---

## 5. Summary of Why We Chose This Stack

1. **Groq + Llama 3.1**: Lowest latency on the market. Students hate waiting for AI to "think."
2. **PostgreSQL/pgvector**: Future-proof. It handles millions of chunks while still acting as a standard database for users and logs.
3. **Vanilla CSS + JS**: Maximum performance and no package-bloat. The Ice Cool theme is rendered with standard CSS variables for instant load times.
4. **HuggingFace Integration**: Allows us to swap models easily if a better embedding or vision model is released.
