"""
User account management: profile, data export, account deletion (DPDP compliance).
"""
import json
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from app.auth import AuthenticatedUser, get_current_user
from app.database import get_supabase
from app.agent.wiki_manager import read_wiki, get_user_facts

router = APIRouter()


@router.get("")
async def get_me(
    user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_supabase),
):
    """Get current user profile + subscription status."""
    result = db.table("users").select("*").eq("id", user.user_id).single().execute()
    return result.data or {"id": user.user_id, "email": user.email}


@router.get("/export")
async def export_my_data(
    user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Export all user data as JSON (DPDP Act 2023 compliance).
    Includes wiki, facts, conversation history.
    """
    db = get_supabase()

    wiki = await read_wiki(user.user_id, ["all"])
    facts = await get_user_facts(user.user_id)

    conversations = db.table("conversations").select("id, section, title, started_at").eq("user_id", user.user_id).execute()
    messages = []
    for conv in (conversations.data or []):
        msgs = db.table("messages").select("role, content, created_at").eq("conversation_id", conv["id"]).execute()
        messages.append({"conversation": conv, "messages": msgs.data or []})

    changelog = db.table("wiki_change_log").select("*").eq("user_id", user.user_id).execute()

    export = {
        "user_id": user.user_id,
        "email": user.email,
        "wiki": wiki,
        "facts": facts,
        "conversations": messages,
        "wiki_changelog": changelog.data or [],
    }

    return JSONResponse(
        content=export,
        headers={"Content-Disposition": "attachment; filename=nitya_my_data.json"},
    )


@router.delete("")
async def delete_account(
    user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_supabase),
):
    """
    Permanently delete account and all associated data.
    DPDP Act 2023 compliant — right to erasure.
    """
    uid = user.user_id

    # Delete in dependency order
    # Get all conversation IDs first
    convs = db.table("conversations").select("id").eq("user_id", uid).execute()
    conv_ids = [c["id"] for c in (convs.data or [])]

    for conv_id in conv_ids:
        db.table("messages").delete().eq("conversation_id", conv_id).execute()

    db.table("conversations").delete().eq("user_id", uid).execute()
    db.table("wiki_change_log").delete().eq("user_id", uid).execute()
    db.table("user_facts").delete().eq("user_id", uid).execute()
    db.table("user_wiki").delete().eq("user_id", uid).execute()
    db.table("payments").delete().eq("user_id", uid).execute()
    db.table("documents").delete().eq("user_id", uid).execute()
    db.table("users").delete().eq("id", uid).execute()

    return {"deleted": True, "message": "All your data has been permanently deleted from Nitya."}
