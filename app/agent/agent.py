"""
Core Nitya agent loop.
Handles the full conversation turn: load history → build prompt → run Claude with tool use → stream response → save messages.
"""
import json
import asyncio
from typing import AsyncGenerator
from datetime import datetime, timezone

import anthropic

from app.config import settings
from app.database import get_db
from app.agent import wiki_manager
from app.agent.prompts import build_system_prompt
from app.agent.tools import AGENT_TOOLS, handle_tool_call

_anthropic = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)


# ─── Message persistence ───────────────────────────────────────────────────────

def _save_message(conversation_id: str, role: str, content: str, tokens_used: int = 0) -> None:
    db = get_db()
    db.table("messages").insert({
        "conversation_id": conversation_id,
        "role": role,
        "content": content,
        "tokens_used": tokens_used,
    }).execute()
    db.table("conversations").update({
        "last_message_at": datetime.now(timezone.utc).isoformat()
    }).eq("id", conversation_id).execute()


def _load_history(conversation_id: str, limit: int = 20) -> list[dict]:
    """Load the last N message pairs for the conversation."""
    db = get_db()
    result = (
        db.table("messages")
        .select("role, content")
        .eq("conversation_id", conversation_id)
        .in_("role", ["user", "assistant"])
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    messages = result.data or []
    messages.reverse()  # chronological order
    return [{"role": m["role"], "content": m["content"]} for m in messages]


def _get_conversation_meta(conversation_id: str) -> dict:
    db = get_db()
    result = db.table("conversations").select("section, user_id").eq("id", conversation_id).single().execute()
    return result.data or {}


# ─── Main agent generator ──────────────────────────────────────────────────────

async def run_agent(
    user_id: str,
    conversation_id: str,
    user_message: str,
) -> AsyncGenerator[str, None]:
    """
    Async generator that yields SSE-formatted strings.

    Event types emitted:
      {"type": "text_delta", "text": "..."}           — streaming text chunk
      {"type": "tool_start", "tool": "..."}           — agent is calling a tool
      {"type": "wiki_updated", "section": "...", "field": "...", "value": ...}  — wiki was changed
      {"type": "fact_added", "key": "...", "value": "..."}  — new fact recorded
      {"type": "done", "tokens": N}                   — turn complete
      {"type": "error", "message": "..."}             — something went wrong
    """

    try:
        # ── 1. Load context ────────────────────────────────────────────────────
        meta = _get_conversation_meta(conversation_id)
        section = meta.get("section", "wiki_chat")

        wiki = await wiki_manager.read_wiki(user_id, sections=["personal", "preferences"])
        language = wiki.get("preferences", {}).get("preferred_language", "English")

        system_prompt = build_system_prompt(wiki={}, section=section, language=language)
        # Wiki is passed via system prompt as context; agent fetches details via read_user_wiki tool
        history = _load_history(conversation_id)

        # ── 2. Persist user message ────────────────────────────────────────────
        _save_message(conversation_id, "user", user_message)
        history.append({"role": "user", "content": user_message})

        # ── 3. Agentic loop ────────────────────────────────────────────────────
        total_tokens = 0
        full_assistant_text = ""
        max_iterations = 8  # prevent runaway loops

        for iteration in range(max_iterations):
            # Build current messages list
            messages = history.copy()

            # Stream from Claude
            async with _anthropic.messages.stream(
                model=settings.ANTHROPIC_MODEL,
                max_tokens=settings.ANTHROPIC_MAX_TOKENS,
                system=system_prompt,
                messages=messages,
                tools=AGENT_TOOLS,
            ) as stream:
                # Collect content blocks while streaming text
                text_buffer = ""
                tool_use_blocks = []
                current_block_type = None
                current_tool_block = None

                async for event in stream:
                    if event.type == "content_block_start":
                        if event.content_block.type == "tool_use":
                            current_block_type = "tool_use"
                            current_tool_block = {
                                "id": event.content_block.id,
                                "name": event.content_block.name,
                                "input_raw": "",
                            }
                            # Notify frontend a tool is starting
                            yield _sse({"type": "tool_start", "tool": event.content_block.name})
                        else:
                            current_block_type = "text"

                    elif event.type == "content_block_delta":
                        if event.delta.type == "text_delta":
                            chunk = event.delta.text
                            text_buffer += chunk
                            full_assistant_text += chunk
                            yield _sse({"type": "text_delta", "text": chunk})

                        elif event.delta.type == "input_json_delta" and current_tool_block:
                            current_tool_block["input_raw"] += event.delta.partial_json

                    elif event.type == "content_block_stop":
                        if current_block_type == "tool_use" and current_tool_block:
                            try:
                                current_tool_block["input"] = json.loads(current_tool_block["input_raw"] or "{}")
                            except json.JSONDecodeError:
                                current_tool_block["input"] = {}
                            tool_use_blocks.append(current_tool_block)
                            current_tool_block = None
                        current_block_type = None

                    elif event.type == "message_delta":
                        if hasattr(event, "usage"):
                            total_tokens += event.usage.output_tokens

                final_message = stream.get_final_message()

            stop_reason = final_message.stop_reason

            if stop_reason == "end_turn":
                # No more tool calls — we're done
                break

            elif stop_reason == "tool_use":
                # ── 4. Handle all tool calls in this turn ─────────────────────
                assistant_content = []

                # Re-add text block if any
                if text_buffer.strip():
                    assistant_content.append({"type": "text", "text": text_buffer})

                tool_results_content = []

                for tb in tool_use_blocks:
                    tool_input = tb.get("input", {})
                    tool_name = tb["name"]

                    # Execute tool
                    result = await handle_tool_call(
                        tool_name=tool_name,
                        tool_input=tool_input,
                        user_id=user_id,
                        conversation_id=conversation_id,
                    )

                    # Emit wiki update events to frontend
                    if tool_name == "update_user_wiki" and result.get("success"):
                        yield _sse({
                            "type": "wiki_updated",
                            "section": tool_input.get("section"),
                            "field": tool_input.get("field_path"),
                            "value": tool_input.get("value"),
                            "source": tool_input.get("source"),
                        })
                    elif tool_name == "add_user_fact" and result.get("success"):
                        yield _sse({
                            "type": "fact_added",
                            "key": tool_input.get("fact_key"),
                            "value": tool_input.get("fact_value"),
                        })

                    assistant_content.append({
                        "type": "tool_use",
                        "id": tb["id"],
                        "name": tool_name,
                        "input": tool_input,
                    })
                    tool_results_content.append({
                        "type": "tool_result",
                        "tool_use_id": tb["id"],
                        "content": json.dumps(result, default=str),
                    })

                # Append this assistant turn + tool results to history for next iteration
                history.append({"role": "assistant", "content": assistant_content})
                history.append({"role": "user", "content": tool_results_content})

                # Reset for next iteration
                text_buffer = ""
                tool_use_blocks = []

            else:
                # max_tokens or other stop — break cleanly
                break

        # ── 5. Persist final assistant response ────────────────────────────────
        if full_assistant_text.strip():
            _save_message(conversation_id, "assistant", full_assistant_text, total_tokens)

        yield _sse({"type": "done", "tokens": total_tokens})

    except anthropic.APIError as e:
        yield _sse({"type": "error", "message": f"AI service error: {str(e)}"})
    except Exception as e:
        yield _sse({"type": "error", "message": f"Unexpected error: {str(e)}"})


def _sse(data: dict) -> str:
    """Format a dict as an SSE data line."""
    return f"data: {json.dumps(data, default=str)}\n\n"


# ─── Onboarding helper ─────────────────────────────────────────────────────────

async def start_onboarding(user_id: str, conversation_id: str) -> AsyncGenerator[str, None]:
    """Send the first onboarding message to kick off profile building."""
    opening = (
        "Hey! I'm Nitya — your personal AI assistant for navigating life in India. "
        "To give you truly useful help, I'd love to learn a bit about you. "
        "Let's start simple: what do you do for work?"
    )
    _save_message(conversation_id, "assistant", opening)
    yield _sse({"type": "text_delta", "text": opening})
    yield _sse({"type": "done", "tokens": 0})
