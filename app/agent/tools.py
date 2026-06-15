"""
Tool definitions and handlers for the Nitya agent.
Each tool is defined for Claude's tool_use API and has a matching async handler.
"""
import json
from typing import Any
from app.agent import wiki_manager
from app.services import scheme_matcher, employment_calc


# ─── Tool Definitions (sent to Claude API) ────────────────────────────────────

AGENT_TOOLS = [
    {
        "name": "read_user_wiki",
        "description": (
            "Read sections of the user's personal knowledge wiki. "
            "ALWAYS call this before answering non-trivial questions so you can give personalised responses. "
            "Specify only the sections you need to keep context concise."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "sections": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Sections to read. Options: personal, employment, family, housing, "
                        "health, finance, legal, government, preferences, all"
                    ),
                }
            },
            "required": ["sections"],
        },
    },
    {
        "name": "update_user_wiki",
        "description": (
            "Update a field in the user's wiki when you learn new or corrected information. "
            "Call this AFTER every response where you learned something new. "
            "Use dot-notation for nested fields (e.g. 'employment.basic_pay', 'health.blood_group')."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "section": {
                    "type": "string",
                    "description": "Top-level wiki section: personal, employment, family, housing, health, finance, legal, government, preferences",
                },
                "field_path": {
                    "type": "string",
                    "description": "Dot-notation path within the section. E.g. 'basic_pay' or 'insurance_policies'",
                },
                "value": {"description": "The new value to set. Can be string, number, boolean, list, or object."},
                "confidence": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 1,
                    "description": "0.0–1.0. Use 1.0 for user_stated, 0.9 for document_analysis, 0.5–0.8 for agent_inferred.",
                },
                "source": {
                    "type": "string",
                    "enum": ["user_stated", "document_analysis", "agent_inferred"],
                },
                "reason": {
                    "type": "string",
                    "description": "Brief explanation of why this update is being made.",
                },
            },
            "required": ["section", "field_path", "value", "confidence", "source", "reason"],
        },
    },
    {
        "name": "add_user_fact",
        "description": (
            "Record a discrete fact about the user that doesn't fit neatly into the structured wiki fields. "
            "Use for specific situations: 'employer has not paid PF for 3 months', 'user's landlord is refusing to return deposit', etc."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "description": "Category: employment, health, finance, legal, government, housing, consumer",
                },
                "fact_key": {
                    "type": "string",
                    "description": "Short snake_case identifier: 'pf_not_deposited', 'landlord_dispute_active'",
                },
                "fact_value": {
                    "type": "string",
                    "description": "Full description of the fact.",
                },
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "source": {
                    "type": "string",
                    "enum": ["user_stated", "document_analysis", "agent_inferred"],
                },
            },
            "required": ["category", "fact_key", "fact_value", "confidence", "source"],
        },
    },
    {
        "name": "search_government_schemes",
        "description": (
            "Search the schemes database for government schemes the user may be eligible for. "
            "Provide the user's relevant profile data. Returns ranked list of matching schemes."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "profile_snapshot": {
                    "type": "object",
                    "description": "Relevant profile fields: state, income, caste_category, is_farmer, age, etc.",
                },
                "category": {
                    "type": "string",
                    "enum": ["all", "housing", "agriculture", "employment", "education", "health", "women", "senior_citizen", "disability", "startup", "finance"],
                    "description": "Filter by scheme category. Use 'all' if unsure.",
                },
            },
            "required": ["profile_snapshot"],
        },
    },
    {
        "name": "calculate_employment_entitlements",
        "description": (
            "Calculate statutory employment entitlements: PF check, gratuity, ESIC check, notice pay, basic pay ratio. "
            "Use this to give precise numbers rather than generic percentages."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "calculation_type": {
                    "type": "string",
                    "enum": ["pf_check", "gratuity", "esic_check", "notice_pay", "basic_pay_ratio"],
                },
                "params": {
                    "type": "object",
                    "description": "Params depend on calculation_type. For pf_check: {basic_pay, pf_deducted_employee, pf_deducted_employer}. For gratuity: {monthly_ctc, years_of_service}. For esic_check: {gross_salary}.",
                },
            },
            "required": ["calculation_type", "params"],
        },
    },
    {
        "name": "get_state_specific_info",
        "description": "Get state-specific laws or procedures relevant to the user's query.",
        "input_schema": {
            "type": "object",
            "properties": {
                "state": {"type": "string", "description": "Indian state name"},
                "info_type": {
                    "type": "string",
                    "enum": ["rent_laws", "labour_laws", "property_registration", "consumer_courts", "schemes"],
                },
            },
            "required": ["state", "info_type"],
        },
    },
]


# ─── Tool Handlers ─────────────────────────────────────────────────────────────

async def handle_tool_call(
    tool_name: str,
    tool_input: dict,
    user_id: str,
    conversation_id: str,
) -> Any:
    """Dispatch a tool call to the appropriate handler. Returns JSON-serialisable result."""

    if tool_name == "read_user_wiki":
        sections = tool_input.get("sections", ["all"])
        wiki = await wiki_manager.read_wiki(user_id, sections)
        return {"wiki": wiki, "sections_returned": sections}

    elif tool_name == "update_user_wiki":
        result = await wiki_manager.update_wiki_field(
            user_id=user_id,
            conversation_id=conversation_id,
            section=tool_input["section"],
            field_path=tool_input["field_path"],
            value=tool_input["value"],
            confidence=tool_input["confidence"],
            source=tool_input["source"],
            reason=tool_input["reason"],
        )
        return {"success": True, **result}

    elif tool_name == "add_user_fact":
        result = await wiki_manager.add_user_fact(
            user_id=user_id,
            category=tool_input["category"],
            fact_key=tool_input["fact_key"],
            fact_value=tool_input["fact_value"],
            confidence=tool_input["confidence"],
            source=tool_input["source"],
        )
        return {"success": True, **result}

    elif tool_name == "search_government_schemes":
        results = await scheme_matcher.search_schemes(
            profile=tool_input["profile_snapshot"],
            category=tool_input.get("category", "all"),
        )
        return {"schemes": results, "count": len(results)}

    elif tool_name == "calculate_employment_entitlements":
        result = employment_calc.calculate(
            calculation_type=tool_input["calculation_type"],
            params=tool_input["params"],
        )
        return result

    elif tool_name == "get_state_specific_info":
        info = _get_state_info(tool_input["state"], tool_input["info_type"])
        return info

    else:
        return {"error": f"Unknown tool: {tool_name}"}


def _get_state_info(state: str, info_type: str) -> dict:
    """Static state-specific information. Will be moved to DB in later phase."""
    state_data = {
        "rent_laws": {
            "Maharashtra": "Model Tenancy Act 2021 adopted. Security deposit capped at 3 months rent for residential. Notice period: 1 month. Rent increase must be mutually agreed.",
            "Karnataka": "Karnataka Rent Control Act 2001. Security deposit typically 10 months (negotiable). Rent Court for disputes.",
            "Tamil Nadu": "Tamil Nadu Buildings (Lease and Rent Control) Act 1960. Security deposit 5–10 months typical. Rent Controller for disputes.",
            "Delhi": "Delhi Rent Control Act 1958 (properties <₹3,500/month). Newer properties under Model Tenancy Act. Notice: 1 month minimum.",
            "default": "Model Tenancy Act 2021 is a central guideline. Your state may have its own Rent Control Act. Security deposit typically 2–3 months. Always register rent agreement.",
        },
        "labour_laws": {
            "default": "4 Labour Codes now consolidated: Wages (2019), Industrial Relations (2020), Social Security (2020), OSHWC (2020). PF: 12% of basic. ESIC: applicable if gross ≤ ₹21,000. Gratuity after 5 years.",
        },
        "property_registration": {
            "Maharashtra": "Stamp duty: 5% (men), 4% (women) for Mumbai. Registration: 1% of value. Online booking via IGR Maharashtra.",
            "Karnataka": "Stamp duty: 5% + 10% cess + 2% surcharge = ~5.6%. Registration: 1%. Kaveri Online portal.",
            "Tamil Nadu": "Stamp duty: 7%. Registration: 4%. Tamil Nadu Registration Department portal.",
            "default": "Stamp duty varies 3–8% by state. Registration typically 1%. Always check circle rate.",
        },
        "consumer_courts": {
            "default": "3 tiers: District Commission (claims up to ₹1 crore), State Commission (₹1–10 crore), National Commission (above ₹10 crore). File at edaakhil.nic.in. Filing fee ₹200–5000. Case resolves in 3–5 months typically.",
        },
    }

    info = state_data.get(info_type, {})
    state_info = info.get(state, info.get("default", "Information not available for this state. Please check the official state government website."))
    return {"state": state, "info_type": info_type, "info": state_info}
