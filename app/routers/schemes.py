from fastapi import APIRouter, Depends
from app.auth import AuthenticatedUser, get_current_user
from app.database import get_supabase
from app.agent.wiki_manager import read_wiki
from app.services.scheme_matcher import search_schemes

router = APIRouter()


@router.get("/eligible")
async def get_eligible_schemes(
    category: str = "all",
    user: AuthenticatedUser = Depends(get_current_user),
):
    """Return schemes the user is likely eligible for, matched against their wiki profile."""
    profile = await read_wiki(user.user_id, sections=["all"])
    schemes = await search_schemes(profile, category)
    return {"schemes": schemes, "count": len(schemes), "category": category}


@router.post("/{scheme_id}/track")
async def track_scheme(
    scheme_id: str,
    status: str,  # applied | approved | rejected
    user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_supabase),
):
    """Update the user's scheme application status in their wiki."""
    from app.agent.wiki_manager import read_wiki, update_wiki_field

    profile = await read_wiki(user.user_id, ["government"])
    gov = profile.get("government", {})

    field_map = {
        "applied": "schemes_applied",
        "approved": "schemes_approved",
        "rejected": "schemes_rejected",
    }

    if status not in field_map:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="status must be: applied | approved | rejected")

    field = field_map[status]
    current_list = gov.get(field, [])
    if scheme_id not in current_list:
        current_list.append(scheme_id)

    await update_wiki_field(
        user_id=user.user_id,
        conversation_id="scheme_tracker",
        section="government",
        field_path=field,
        value=current_list,
        confidence=1.0,
        source="user_stated",
        reason=f"User marked scheme {scheme_id} as {status}",
    )

    return {"scheme_id": scheme_id, "status": status, "recorded": True}
