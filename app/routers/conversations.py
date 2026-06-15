"""
Conversation management + the SSE streaming chat endpoint.
This is the most critical router — it drives all AI interactions.
"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from app.auth import AuthenticatedUser, get_current_user
from app.database import get_supabase
from app.models.conversation import ConversationCreate, MessageCreate
from app.agent.agent import run_agent, start_onboarding
from app.agent.wiki_manager import ensure_wiki_exists
import uuid

router = APIRouter()


@router.post("")
async def create_conversation(
    body: ConversationCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_supabase),
):
    """Start a new conversation in the given section."""
    await ensure_wiki_exists(user.user_id)

    result = db.table("conversations").insert({
        "user_id": user.user_id,
        "section": body.section.value,
        "title": body.title,
    }).execute()

    conversation = result.data[0]

    # If this is the onboarding section, send the opening message
    if body.section.value == "onboarding":
        conv_id = conversation["id"]
        # Fire-and-forget the first message save; client will call /messages to stream it
        pass

    return conversation


@router.get("")
async def list_conversations(
    user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_supabase),
):
    """List all active conversations for the current user."""
    result = (
        db.table("conversations")
        .select("*")
        .eq("user_id", user.user_id)
        .eq("is_active", True)
        .order("last_message_at", desc=True)
        .execute()
    )
    return result.data or []


@router.get("/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_supabase),
):
    """Get a conversation with its full message history."""
    conv = db.table("conversations").select("*").eq("id", conversation_id).eq("user_id", user.user_id).single().execute()
    if not conv.data:
        raise HTTPException(status_code=404, detail="Conversation not found")

    messages = (
        db.table("messages")
        .select("*")
        .eq("conversation_id", conversation_id)
        .order("created_at")
        .execute()
    )

    return {"conversation": conv.data, "messages": messages.data or []}


@router.post("/{conversation_id}/messages")
async def send_message(
    conversation_id: str,
    body: MessageCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_supabase),
):
    """
    Send a user message and stream the agent's response via SSE.

    The response is a text/event-stream with events:
      data: {"type": "text_delta", "text": "..."}
      data: {"type": "tool_start", "tool": "read_user_wiki"}
      data: {"type": "wiki_updated", "section": "employment", "field": "basic_pay", "value": 35000}
      data: {"type": "fact_added", "key": "pf_not_deposited", "value": "..."}
      data: {"type": "done", "tokens": 423}
      data: {"type": "error", "message": "..."}
    """
    # Verify conversation belongs to this user
    conv = db.table("conversations").select("id, user_id, section").eq("id", conversation_id).eq("user_id", user.user_id).single().execute()
    if not conv.data:
        raise HTTPException(status_code=404, detail="Conversation not found")

    async def event_stream():
        async for chunk in run_agent(
            user_id=user.user_id,
            conversation_id=conversation_id,
            user_message=body.content,
        ):
            yield chunk

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # disable Nginx buffering
        },
    )


@router.post("/{conversation_id}/onboarding-start")
async def start_onboarding_stream(
    conversation_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_supabase),
):
    """Stream the opening onboarding message."""
    conv = db.table("conversations").select("id, user_id").eq("id", conversation_id).eq("user_id", user.user_id).single().execute()
    if not conv.data:
        raise HTTPException(status_code=404, detail="Conversation not found")

    async def event_stream():
        async for chunk in start_onboarding(user.user_id, conversation_id):
            yield chunk

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.delete("/{conversation_id}")
async def archive_conversation(
    conversation_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_supabase),
):
    conv = db.table("conversations").select("id").eq("id", conversation_id).eq("user_id", user.user_id).single().execute()
    if not conv.data:
        raise HTTPException(status_code=404, detail="Conversation not found")
    db.table("conversations").update({"is_active": False}).eq("id", conversation_id).execute()
    return {"archived": True}
