import os
import logging
from backend.config import get_settings
from langchain_community.embeddings import HuggingFaceEmbeddings

logger = logging.getLogger(__name__)

FAISS_INDEX_PATH = "backend/faiss_index"

class FAISSRetriever:
    def __init__(self):
        self.settings = get_settings()
        
        # Lazy import to prevent gRPC multi-processing deadlock on Windows Uvicorn workers
        from langchain_google_genai import GoogleGenerativeAIEmbeddings
        self.embeddings = HuggingFaceEmbeddings(
     model_name="sentence-transformers/all-MiniLM-L6-v2"
      )
        self.vectorstore = None
        self._load_index()

    def _load_index(self):
        if os.path.exists(FAISS_INDEX_PATH):
            try:
                # Lazy import FAISS to prevent OpenMP multi-processing deadlock on Windows Uvicorn workers
                from langchain_community.vectorstores import FAISS
                self.vectorstore = FAISS.load_local(
                    FAISS_INDEX_PATH, 
                    self.embeddings, 
                    allow_dangerous_deserialization=True
                )
            except Exception as e:
                logger.error(f"Failed to load FAISS index: {e}")
        
    def add_texts(self, texts: list[str], metadatas: list[dict] = None):
        """Add chunks of text to the FAISS index."""
        if not texts:
            return
            
        if self.vectorstore is None:
            from langchain_community.vectorstores import FAISS
            self.vectorstore = FAISS.from_texts(texts, self.embeddings, metadatas=metadatas)
        else:
            self.vectorstore.add_texts(texts, metadatas=metadatas)
        
        # Save explicitly
        os.makedirs(FAISS_INDEX_PATH, exist_ok=True)
        self.vectorstore.save_local(FAISS_INDEX_PATH)

    def search(self, query: str, k: int = 4) -> str:
        """Search the FAISS index and return formatted chunks."""
        if not self.vectorstore:
            return "No documents have been uploaded or indexed yet."
            
        try:
            results = self.vectorstore.similarity_search(query, k=k)
            if not results:
                return "No relevant information found in the documents."
                
            formatted_results = []
            for i, doc in enumerate(results):
                source = doc.metadata.get("source", "Unknown Document")
                formatted_results.append(f"--- Document Snippet {i+1} (Source: {source}) ---\n{doc.page_content}")
                
            return "\n\n".join(formatted_results)
        except Exception as e:
            logger.error(f"FAISS search error: {e}")
            return f"Error searching documents: {str(e)}"

_rag_service_instance = None

def get_rag_service() -> FAISSRetriever:
    """Lazy initialize the RAG service to prevent FastAPI startup deadlocks."""
    global _rag_service_instance
    if _rag_service_instance is None:
        _rag_service_instance = FAISSRetriever()
    return _rag_service_instance
