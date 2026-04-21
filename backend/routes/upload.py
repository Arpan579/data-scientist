"""
File upload routes – handles CSV and PDF file uploads.
Saves files to disk and returns parsed metadata.
"""

import os
import uuid
import math
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, HTTPException
from backend.config import get_settings
from backend.services.csv_loader import load_csv
from backend.services.pdf_loader import load_pdf

router = APIRouter(prefix="/api/upload", tags=["upload"])

# Allowed file extensions
ALLOWED_EXTENSIONS = {".csv", ".pdf"}


def clean_nan(obj):
    """Recursively replace NaN/Inf float values with None for JSON compliance."""
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    if isinstance(obj, dict):
        return {k: clean_nan(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [clean_nan(v) for v in obj]
    return obj


@router.post("")
async def upload_file(file: UploadFile = File(...)):
    """
    Upload a CSV or PDF file.
    - Saves to the uploads/ directory with a unique filename
    - Parses the file and returns metadata
    """

    # Validate file extension
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Only CSV and PDF files are allowed.",
        )

    # Generate unique filename to avoid collisions
    settings = get_settings()

    # ✅ NEW: Ensure upload directory exists (FIX)
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

    unique_name = f"{uuid.uuid4().hex[:8]}_{file.filename}"
    save_path = os.path.join(settings.UPLOAD_DIR, unique_name)

    # Save file to disk
    try:
        content = await file.read()
        with open(save_path, "wb") as f:
            f.write(content)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(exc)}")

    # Parse file based on type
    try:
        if ext == ".csv":
            result = load_csv(save_path)
        elif ext == ".pdf":
            result = load_pdf(save_path)
        else:
            result = {"success": False, "error": "Unknown file type"}
    except Exception as e:
        # ✅ NEW: Prevent crash → return safe response
        return {
            "success": False,
            "error": f"File processing failed: {str(e)}",
            "file_path": save_path,
            "original_name": file.filename,
            "file_type": ext.replace(".", "")
        }

    # ✅ NEW: Ensure success flag always exists (CRITICAL for frontend)
    if not isinstance(result, dict):
        result = {"success": True}
    elif "success" not in result:
        result["success"] = True

    # Add the saved file path to the result (for later agent use)
    result["file_path"] = save_path
    result["original_name"] = file.filename
    result["file_type"] = ext.replace(".", "")

    # Clean NaN/Inf values before returning JSON
    result = clean_nan(result)

    return result


@router.get("/files")
async def list_uploaded_files():
    """List all uploaded files in the uploads directory."""
    settings = get_settings()
    upload_dir = Path(settings.UPLOAD_DIR)

    if not upload_dir.exists():
        return {"files": []}

    files = []
    for f in upload_dir.iterdir():
        if f.is_file() and f.suffix.lower() in ALLOWED_EXTENSIONS:
            files.append({
                "filename": f.name,
                "size_kb": round(f.stat().st_size / 1024, 1),
                "type": f.suffix.lower().replace(".", ""),
                "path": str(f),
            })

    return {"files": files}