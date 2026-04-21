"""
FastAPI entry-point for the Autonomous Data Scientist Agent.

Responsibilities
- Mount API routers (auth, chat, upload – added in later chunks)
- Serve the frontend as static files
- Configure CORS for local development
"""

import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

from backend.config import get_settings
from backend.routes.auth import router as auth_router
from backend.routes.upload import router as upload_router
from backend.routes.chat import router as chat_router

# ── App instance ────────────────────────────────────────────
settings = get_settings()

app = FastAPI(
    title=settings.APP_TITLE,
    version="0.1.0",
    description="Autonomous AI Agent for data analysis, RAG, web search & code execution.",
)

# ── CORS (allow frontend during development) ───────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── API Routers ─────────────────────────────────────────────
app.include_router(auth_router)
app.include_router(upload_router)
app.include_router(chat_router)

# ── Ensure uploads directory exists ─────────────────────────
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

# ── Serve Frontend Static Files ─────────────────────────────
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

# Mount CSS and JS directories
app.mount("/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")
app.mount("/js", StaticFiles(directory=str(FRONTEND_DIR / "js")), name="js")

# Mount dynamic AI-generated graphs directory
GRAPHS_DIR = FRONTEND_DIR / "graphs"
os.makedirs(GRAPHS_DIR, exist_ok=True)
app.mount("/graphs", StaticFiles(directory=str(GRAPHS_DIR)), name="graphs")


@app.get("/")
async def serve_index():
    """Serve the login page as the default landing page."""
    return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.get("/signup.html")
async def serve_signup():
    """Serve the signup page."""
    return FileResponse(str(FRONTEND_DIR / "signup.html"))


@app.get("/chat.html")
async def serve_chat():
    """Serve the main chat interface."""
    return FileResponse(str(FRONTEND_DIR / "chat.html"))


# ── Health check ────────────────────────────────────────────
@app.get("/api/health")
async def health_check():
    """Quick health check for monitoring."""
    return {"status": "healthy", "app": settings.APP_TITLE}
