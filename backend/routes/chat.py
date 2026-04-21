"""
Chat API Route
Receives user messages, orchestrates the response (LangChain agent),
and returns the AI's reply.
"""

import logging
import asyncio
import os  # ✅ ADD THIS

from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import FileResponse  # ✅ ADD THIS
from pydantic import BaseModel
from typing import Optional, Dict, Any, List

from backend.services.agent import run_agent
from supabase import create_client, ClientOptions
from backend.config import get_settings

os.makedirs("graphs", exist_ok=True)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chat", tags=["chat"])

class ChatRequest(BaseModel):
    message: str
    file_context: Optional[Dict[str, Any]] = None
    session_id: Optional[str] = None

class ChatResponse(BaseModel):
    reply: str
    session_id: str
    steps: Optional[List[Dict[str, Any]]] = None

class RenameRequest(BaseModel):
    title: str

class SessionItem(BaseModel):
    id: str
    title: str
    last_message: Optional[str] = None
    updated_at: str

class SessionsResponse(BaseModel):
    sessions: List[SessionItem]

class MessageItem(BaseModel):
    id: int
    role: str
    content: str
    created_at: str

class ChatHistoryResponse(BaseModel):
    history: List[MessageItem]

def get_auth_data(request: Request) -> tuple:
    """Extract user_id from Supabase JWT token and return an Authenticated Client instance."""
    authorization = request.headers.get("Authorization")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid token")
    token = authorization.split(" ")[1]
    
    settings = get_settings()
    sb = create_client(
        settings.SUPABASE_URL,
        settings.SUPABASE_KEY,
        options=ClientOptions(headers={'Authorization': f'Bearer {token}'})
    )
    
    try:
        user_response = sb.auth.get_user(token)
        if not user_response.user:
            raise HTTPException(status_code=401, detail="Invalid token")
        return sb, str(user_response.user.id)
    except Exception as e:
        raise HTTPException(status_code=401, detail=f"Authentication error: {str(e)}")

async def generate_title_async(sb, session_id: str, user_msg: str, user_id: str):
    """Asynchronous background task to generate smart title without blocking the UI."""
    try:
        from langchain_groq import ChatGroq
        settings = get_settings()
        llm = ChatGroq(model="llama-3.1-8b-instant", api_key=settings.GROQ_API_KEY)
        title = llm.invoke(f"Generate a short chat title (3-5 words max) for this message: {user_msg}. No quotes. No extra text.").content.strip().replace('"', '')
        # Direct DB commit safely using isolated RLS identity
        sb.table("chat_sessions").update({"title": title}).eq("id", session_id).eq("user_id", user_id).execute()
    except Exception as e:
        logger.error(f"Async title generation failed: {e}")

@router.get("/sessions", response_model=SessionsResponse)
async def get_chat_sessions(auth_data: tuple = Depends(get_auth_data)):
    """Fetch all active chat sessions sorted by newest."""
    sb, user_id = auth_data
    try:
        res = sb.table("chat_sessions").select("*").eq("user_id", user_id).eq("is_deleted", False).order("updated_at", desc=True).limit(50).execute()
        sessions = [SessionItem(**row) for row in res.data]
        return SessionsResponse(sessions=sessions)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

@router.get("/history", response_model=ChatHistoryResponse)
async def get_chat_history(session_id: str, limit: int = 50, offset: int = 0, auth_data: tuple = Depends(get_auth_data)):
    """Paginated load of historical chat bubbles for a clicked session."""
    sb, user_id = auth_data
    try:
        # Step 1: Prove Ownership & Non-Deletion
        val = sb.table("chat_sessions").select("id").eq("id", session_id).eq("user_id", user_id).eq("is_deleted", False).execute()
        if not val.data: 
            return ChatHistoryResponse(history=[])
        
        # Step 2: Extract ordered chunks natively aligned
        res = sb.table("chat_messages").select("*").eq("session_id", session_id).eq("user_id", user_id).order("created_at", desc=False).range(offset, offset + limit - 1).execute()
        return ChatHistoryResponse(history=[MessageItem(**row) for row in res.data])
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

@router.post("", response_model=ChatResponse)
async def chat_endpoint(payload: ChatRequest, auth_data: tuple = Depends(get_auth_data)):
    """Enterprise execution routing for fault-tolerant query pipelining."""
    sb, user_id = auth_data
    user_msg = payload.message.strip()
    if not user_msg: raise HTTPException(status_code=400, detail="Message cannot be empty")

    try:
        is_new_session = False
        session_id = payload.session_id
        
        if not session_id:
            # Generate Session
            sess_res = sb.table("chat_sessions").insert({
                "user_id": user_id, 
                "title": "New Chat", 
                "last_message": user_msg[:100]
            }).execute()
            session_id = sess_res.data[0]["id"]
            is_new_session = True
        else:
            # Ownership trap
            check = sb.table("chat_sessions").select("title").eq("id", session_id).eq("user_id", user_id).eq("is_deleted", False).execute()
            if not check.data:
                raise HTTPException(status_code=404, detail="Session missing or deleted")
            
        # 1. Pipeline history for AI context
        history_res = sb.table("chat_messages").select("role, content").eq("session_id", session_id).order("created_at").limit(10).execute()
        chat_history = history_res.data
        
        # 2. Immutable persistence lock -> Write unconditionally to prevent client dropouts
        sb.table("chat_messages").insert({
            "session_id": session_id, 
            "user_id": user_id, 
            "role": "user", 
            "content": user_msg
        }).execute()
        
        # 3. Fire-and-forget Title Generation
        if is_new_session:
            asyncio.create_task(generate_title_async(sb, session_id, user_msg, user_id))

        # 4. Safe AI Execution Container
        ai_reply_text = "⚠️ Service Error: Safe generation mode activated. Please try again."
        steps = []
        try:
            agent_result = run_agent(user_msg, file_context=payload.file_context, chat_history=chat_history)
            ai_reply_text = agent_result.get("reply", "")
            steps = agent_result.get("steps", [])
        except Exception as e:
            logger.error(f"Failover AI Trap Caught: {e}")

        # 5. Insert AI Completion natively tracked
        sb.table("chat_messages").insert({
            "session_id": session_id, 
            "user_id": user_id, 
            "role": "assistant", 
            "content": ai_reply_text
        }).execute()

        # 6. Sidebar UI Precomputation Hook
        from datetime import datetime
        last_preview = ai_reply_text[:100] + ("..." if len(ai_reply_text) > 100 else "")
        sb.table("chat_sessions").update({
            "last_message": last_preview, 
            "updated_at": datetime.now().isoformat()
        }).eq("id", session_id).execute()

        return ChatResponse(reply=ai_reply_text, session_id=session_id, steps=steps)
    except Exception as exc:
        logger.exception("Chat execution pipeline crashed")
        raise HTTPException(status_code=500, detail=str(exc))

@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str, auth_data: tuple = Depends(get_auth_data)):
    """Soft delete mutation flag."""
    sb, user_id = auth_data
    try:
        sb.table("chat_sessions").update({"is_deleted": True}).eq("id", session_id).eq("user_id", user_id).execute()
        return {"message": "Session securely deleted"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/sessions/{session_id}")
async def rename_session(session_id: str, payload: RenameRequest, auth_data: tuple = Depends(get_auth_data)):
    """Manual Title override bypass."""
    sb, user_id = auth_data
    try:
        title = payload.title.strip()[:40]
        sb.table("chat_sessions").update({"title": title}).eq("id", session_id).eq("user_id", user_id).execute()
        return {"message": "Session renamed", "title": title}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    

@router.get("/download/{filename}")
async def download_file(filename: str):
    file_path = os.path.join("graphs", filename)

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")

    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        filename=filename
    )