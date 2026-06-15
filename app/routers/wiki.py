from fastapi import APIRouter, Depends, HTTPException
from app.auth import AuthenticatedUser, get_current_user
from app.database import get_supabase
from app.agent.wiki_manager import read_wiki, update_wiki_field, get_user_facts, ensure_wiki_exists
from app.models.wiki import WikiUpdateRequest
import uuid

router = APIRouter()


@router.get("")
async def get_wiki(
    user: AuthenticatedUser = Depends(get_current_user),
):
    """Return the full user wiki for the authenticated user."""
    await ensure_wiki_exists(user.user_id)
    wiki = await read_wiki(user.user_id, sections=["all"])
    return {"wiki": wiki}


@router.patch("")
async def update_wiki(
    body: WikiUpdateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
):
    """Manually update a wiki field (user-initiated correction)."""
    result = await update_wiki_field(
        user_id=user.user_id,
        conversation_id="manual",
        section=body.section,
        field_path=body.field_path,
        value=body.value,
        confidence=body.confidence,
        source="user_stated",
        reason=body.reason or "User manual update",
    )
    return result


@router.get("/facts")
async def get_facts(
    category: str | None = None,
    user: AuthenticatedUser = Depends(get_current_user),
):
    """Get all active facts recorded about the user."""
    facts = await get_user_facts(user.user_id, category)
    return {"facts": facts}


@router.get("/changelog")
async def get_changelog(
    limit: int = 50,
    user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_supabase),
):
    """Return the wiki change history — every field the agent has updated."""
    result = (
        db.table("wiki_change_log")
        .select("*")
        .eq("user_id", user.user_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    return {"changelog": result.data or []}
