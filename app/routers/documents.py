"""
Document upload, text extraction, and analysis routing.
Documents are analyzed then auto-deleted after 24h (privacy by design).
"""
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from datetime import datetime, timezone, timedelta
from app.auth import AuthenticatedUser, get_current_user
from app.database import get_supabase
from app.services.document_parser import get_document_text
from app.config import settings

router = APIRouter()

ALLOWED_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/webp"}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB


@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    document_type: str = Form(...),
    conversation_id: str = Form(None),
    user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_supabase),
):
    """
    Upload a document (payslip, lab report, rent agreement, etc.).
    Extracts text and returns it for the agent to analyze.
    File is stored in Supabase Storage with auto-delete scheduled.
    """
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=400, detail=f"File type '{file.content_type}' not supported. Use PDF or image.")

    file_bytes = await file.read()
    if len(file_bytes) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="File too large. Maximum 10MB.")

    # Extract text / get base64 for vision
    try:
        extracted_text, base64_image = get_document_text(file_bytes, file.content_type)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    # Store in Supabase Storage (path: {user_id}/{uuid}/{filename})
    import uuid
    file_id = str(uuid.uuid4())
    storage_path = f"{user.user_id}/{file_id}/{file.filename}"

    db.storage.from_("documents").upload(storage_path, file_bytes, {"content-type": file.content_type})

    # Record document metadata in DB
    delete_after = (datetime.now(timezone.utc) + timedelta(hours=settings.DOCUMENT_DELETE_AFTER_HOURS)).isoformat()
    result = db.table("documents").insert({
        "id": file_id,
        "user_id": user.user_id,
        "conversation_id": conversation_id,
        "document_type": document_type,
        "storage_path": storage_path,
        "original_filename": file.filename,
        "delete_after": delete_after,
    }).execute()

    return {
        "document_id": file_id,
        "document_type": document_type,
        "extracted_text": extracted_text,
        "has_image": base64_image is not None,
        "base64_image": base64_image,  # included only if image; client passes to agent
        "delete_after": delete_after,
        "message": "Document extracted. Pass the extracted_text to the chat for analysis.",
    }


@router.get("/{document_id}")
async def get_document_info(
    document_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_supabase),
):
    result = db.table("documents").select("id, document_type, original_filename, created_at, delete_after").eq("id", document_id).eq("user_id", user.user_id).single().execute()
    if not result.data:
        raise HTTPException(status_code=404, detail="Document not found")
    return result.data


@router.delete("/{document_id}")
async def delete_document(
    document_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_supabase),
):
    doc = db.table("documents").select("storage_path").eq("id", document_id).eq("user_id", user.user_id).single().execute()
    if not doc.data:
        raise HTTPException(status_code=404, detail="Document not found")

    db.storage.from_("documents").remove([doc.data["storage_path"]])
    db.table("documents").delete().eq("id", document_id).execute()
    return {"deleted": True}
