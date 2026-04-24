# Intervention Pipeline Documentation

## Overview
The intervention pipeline is designed to provide pedagogical suggestions based on student questions and analytics data. The pipeline now integrates a Retrieval-Augmented Generation (RAG) model to enhance the relevance and quality of suggestions.

## Key Components

### 1. Retrieval-Augmented Generation (RAG)
- **Retrieval**:
  - Utilizes FAISS for efficient context retrieval.
  - Embeddings generated using Sentence Transformers (`all-MiniLM-L6-v2`).
- **Generation**:
  - GROQ model is used to generate responses based on retrieved context.

### 2. Pipeline Workflow
1. **Data Collection**:
   - Student questions and analytics data are stored in the `_indices` directory.
2. **Context Retrieval**:
   - Relevant context is retrieved using FAISS.
3. **Suggestion Generation**:
   - GROQ model generates suggestions based on the retrieved context.
4. **Feedback Loop**:
   - Teacher feedback is stored and used to refine future suggestions.

## Implementation Details
- **File**: `apps/api/app/services/innovation_service.py`
- **Functions**:
  - `add_to_index(data: List[str])`: Adds data to the FAISS index.
  - `retrieve_context(query: str, top_k: int = 5)`: Retrieves relevant context for a query.
  - `build_subject_innovation_suggestions`: Generates suggestions using the RAG model.

## Docker Updates
- Dependencies added:
  - `faiss-cpu`
  - `sentence-transformers`

## Future Improvements
- Enhance the GROQ model with fine-tuning based on teacher feedback.
- Expand the FAISS index with additional pedagogical resources.

---