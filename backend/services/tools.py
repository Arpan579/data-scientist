"""
Tools for the AI agent
Includes:
- python_repl (for code + graphs)
- rag_search (for PDF/FAISS search)
- generate_research_paper (PDF generation)
"""

import os
import io
import contextlib
from typing import List
from langchain_core.tools import Tool
from backend.services.rag import get_rag_service

# ─────────────────────────────────────────────
# 🔧 Utility Cleaner (VERY IMPORTANT)
# ─────────────────────────────────────────────

def clean_output(text: str) -> str:
    """Remove LangChain parsing garbage and duplicates."""
    if not isinstance(text, str):
        text = str(text)

    # Remove invalid format spam
    if "Invalid Format" in text:
        text = text.split("Invalid Format")[0].strip()

    # Remove duplicate markdown images
    lines = text.split("\n")
    seen = set()
    filtered = []
    for line in lines:
        if line.strip().startswith("![") and line in seen:
            continue
        seen.add(line)
        filtered.append(line)

    return "\n".join(filtered).strip()


# ─────────────────────────────────────────────
# 🧠 Tool 1: Python REPL (graphs, computation)
# ─────────────────────────────────────────────

def python_repl(code: str) -> str:
    """Execute Python safely and return clean output."""
    try:
        local_vars = {}

        # 🔥 FIX: REMOVE MARKDOWN BACKTICKS BEFORE EXECUTION
        code = code.replace("```python", "").replace("```", "").strip()

        # Capture print output
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            exec(code, {}, local_vars)

        output = buffer.getvalue()

        # If nothing printed, check variable
        if not output and "output" in local_vars:
            output = str(local_vars["output"])

        return clean_output(output or "Execution completed.")

    except Exception as e:
        return f"Error: {str(e)}"


# ─────────────────────────────────────────────
# 📄 Tool 2: RAG Search (PDF/FAISS)
# ─────────────────────────────────────────────

def rag_search(query: str) -> str:
    """Search uploaded documents using FAISS."""
    try:
        result = get_rag_service().search(query)
        return clean_output(result)
    except Exception as e:
        return f"Error searching documents: {str(e)}"


# ─────────────────────────────────────────────
# 📑 Tool 3: Research Paper Generator
# ─────────────────────────────────────────────

def generate_research_paper(topic: str) -> str:
    try:
        from backend.services.research_tool import generate_research_paper as create_pdf

        pdf_path = create_pdf.invoke(topic)
        pdf_path = pdf_path.replace("\\", "/")

        # ✅ Return as download link, not image
        return f"Research paper generated! [Download PDF]({pdf_path})"

    except Exception as e:
        return f"Error generating research paper: {str(e)}"


# ─────────────────────────────────────────────
# 🧰 Register Tools
# ─────────────────────────────────────────────

def get_tools() -> List[Tool]:
    return [
        Tool(
            name="python_repl",
            func=python_repl,
            description="Execute Python code for calculations, data analysis, or plotting graphs."
        ),
        Tool(
            name="rag_search",
            func=rag_search,
            description="Search inside uploaded PDF documents and return relevant content."
        ),
        Tool(
            name="generate_research_paper",
            func=generate_research_paper,
            description="Generate a structured research paper PDF on a given topic."
        ),
    ]