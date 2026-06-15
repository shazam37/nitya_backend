"""
Handles all read/write operations on the user's knowledge wiki.
Called by the agent's tool handlers — not by routers directly.
"""
import json
from datetime import datetime, timezone
from typing import Any
from app.database import get_db


def _set_nested(obj: dict, path: str, value: Any) -> dict:
    """Set a value in a nested dict using dot-notation path."""
    keys = path.split(".")
    current = obj
    for key in keys[:-1]:
        if key not in current or not isinstance(current[key], dict):
            current[key] = {}
        current = current[key]
    current[keys[-1]] = value
    return obj


def _get_nested(obj: dict, path: str) -> Any:
    """Get a value from a nested dict using dot-notation path."""
    keys = path.split(".")
    current = obj
    for key in keys:
        if not isinstance(current, dict) or key not in current:
            return None
        current = current[key]
    return current


async def read_wiki(user_id: str, sections: list[str] | None = None) -> dict:
    """
    Read specified sections of user's wiki. Pass None or ["all"] for full wiki.
    Returns dict of profile data.
    """
    db = get_db()
    result = db.table("user_wiki").select("profile, version, last_updated_at").eq("user_id", user_id).single().execute()

    if not result.data:
        return {}

    profile = result.data.get("profile", {})

    if not sections or "all" in sections:
        return profile

    return {section: profile.get(section, {}) for section in sections}


async def update_wiki_field(
    user_id: str,
    conversation_id: str,
    section: str,
    field_path: str,
    value: Any,
    confidence: float,
    source: str,
    reason: str,
) -> dict:
    """
    Update a single field in the user's wiki.
    Logs the change to wiki_change_log.
    Returns the updated field value.
    """
    db = get_db()

    # Fetch current profile
    result = db.table("user_wiki").select("profile, version").eq("user_id", user_id).single().execute()

    if not result.data:
        # First wiki entry — create empty profile
        profile = {}
        version = 1
        db.table("user_wiki").insert({
            "user_id": user_id,
            "profile": profile,
            "version": version,
            "last_updated_by": "agent",
        }).execute()
    else:
        profile = result.data["profile"] or {}
        version = result.data["version"]

    # Capture old value for change log
    full_path = f"{section}.{field_path}" if not field_path.startswith(section) else field_path
    old_value = _get_nested(profile, full_path)

    # Update the nested field
    profile = _set_nested(profile, full_path, value)

    # Write updated profile back
    db.table("user_wiki").update({
        "profile": profile,
        "version": version + 1,
        "last_updated_at": datetime.now(timezone.utc).isoformat(),
        "last_updated_by": "agent",
    }).eq("user_id", user_id).execute()

    # Log the change
    db.table("wiki_change_log").insert({
        "user_id": user_id,
        "changed_by": "agent",
        "section": section,
        "field_path": field_path,
        "old_value": json.dumps(old_value),
        "new_value": json.dumps(value),
        "confidence": confidence,
        "source": source,
        "reason": reason,
        "conversation_id": conversation_id,
    }).execute()

    return {"field": full_path, "value": value, "confidence": confidence}


async def add_user_fact(
    user_id: str,
    category: str,
    fact_key: str,
    fact_value: str,
    confidence: float,
    source: str,
) -> dict:
    """Record a discrete fact about the user that doesn't fit the structured wiki fields."""
    db = get_db()

    # Deactivate any existing fact with same key to avoid duplicates
    db.table("user_facts").update({"is_active": False}).eq("user_id", user_id).eq("fact_key", fact_key).execute()

    result = db.table("user_facts").insert({
        "user_id": user_id,
        "category": category,
        "fact_key": fact_key,
        "fact_value": fact_value,
        "confidence": confidence,
        "source": source,
        "last_confirmed_at": datetime.now(timezone.utc).isoformat(),
    }).execute()

    return {"fact_key": fact_key, "fact_value": fact_value, "recorded": True}


async def get_user_facts(user_id: str, category: str | None = None) -> list[dict]:
    """Get all active facts for a user, optionally filtered by category."""
    db = get_db()
    query = db.table("user_facts").select("*").eq("user_id", user_id).eq("is_active", True)
    if category:
        query = query.eq("category", category)
    result = query.execute()
    return result.data or []


async def ensure_wiki_exists(user_id: str) -> None:
    """Create an empty wiki entry if one doesn't exist yet."""
    db = get_db()
    existing = db.table("user_wiki").select("user_id").eq("user_id", user_id).execute()
    if not existing.data:
        db.table("user_wiki").insert({
            "user_id": user_id,
            "profile": {},
            "version": 1,
            "last_updated_by": "system",
        }).execute()
