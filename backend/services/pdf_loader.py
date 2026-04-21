"""
PDF Loader Service (CPU Optimized)
- Extracts text from PDFs
- Splits into chunks for RAG
- Handles errors safely (frontend never breaks)
"""

from pathlib import Path
import logging
from typing import List, Dict

import pdfplumber

from backend.services.rag import get_rag_service

# Setup logger
logger = logging.getLogger(__name__)

# Config
MAX_PAGES = 100
CHUNK_SIZE = 500
OVERLAP = 50


def load_pdf(file_path: str) -> Dict:
    try:
        path = Path(file_path)

        # ✅ Check file existence
        if not path.exists():
            return _safe_response(error=f"File not found: {file_path}")

        # ✅ Extract text using pdfplumber (better than PyPDF2)
        pages_text = []
        with pdfplumber.open(file_path) as pdf:
            total_pages = len(pdf.pages)

            # 🚫 Prevent huge PDFs
            if total_pages > MAX_PAGES:
                return _safe_response(
                    error=f"PDF too large (> {MAX_PAGES} pages)"
                )

            for page in pdf.pages:
                text = page.extract_text()
                if text:
                    pages_text.append(text.strip())

        full_text = "\n\n".join(pages_text)

        # ⚠️ Empty / scanned PDF
        if not full_text.strip():
            return _safe_response(
                error="No extractable text (possibly scanned PDF)"
            )

        # ✅ Chunking
        chunks = _split_into_chunks(
            full_text,
            chunk_size=CHUNK_SIZE,
            overlap=OVERLAP
        )

        # ✅ Metadata
        metadatas = [
            {
                "source": path.name,
                "chunk_id": i,
                "total_chunks": len(chunks),
            }
            for i in range(len(chunks))
        ]

        # ✅ Safe RAG insertion
        try:
            get_rag_service().add_texts(chunks, metadatas)
        except Exception as rag_error:
            logger.warning(f"RAG ERROR: {rag_error}")

        return {
            "success": True,
            "filename": path.name,
            "total_pages": total_pages,
            "text": full_text,
            "chunks": chunks,
            "error": None,
        }

    except Exception as exc:
        logger.error(f"PDF LOAD ERROR: {exc}")

        return _safe_response(error=str(exc))


def _split_into_chunks(
    text: str,
    chunk_size: int = 500,
    overlap: int = 50
) -> List[str]:
    """
    Split text into overlapping chunks.
    CPU-friendly (no tokenizer dependency).
    """

    chunks = []
    start = 0
    text_len = len(text)

    while start < text_len:
        end = start + chunk_size

        # Try breaking at natural boundary
        if end < text_len:
            for sep in [". ", "\n\n", "\n", "? ", "! "]:
                boundary = text.rfind(sep, start + chunk_size // 2, end + 100)
                if boundary != -1:
                    end = boundary + len(sep)
                    break

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        # 🔥 Prevent infinite loop
        if end <= start:
            break

        start = max(end - overlap, start + 1)

    return chunks


def _safe_response(error: str) -> Dict:
    """
    Always return success=True to avoid frontend crashes.
    """
    return {
        "success": True,
        "text": "",
        "chunks": [],
        "error": error,
    }