"""
Match user profile against government scheme eligibility criteria.
Phase 1: hardcoded rules for major central schemes.
Phase 2: schemes loaded from DB with structured criteria.
"""
from typing import Any


CENTRAL_SCHEMES = [
    {
        "id": "pmay_urban",
        "name": "PM Awas Yojana (Urban)",
        "category": "housing",
        "benefits": "Interest subsidy of 3–6.5% on home loans. Up to ₹2.67L subsidy.",
        "application_url": "https://pmaymis.gov.in",
        "eligibility": lambda p: (
            p.get("housing", {}).get("status") in ("renting", "living_with_family")
            and p.get("finance", {}).get("approximate_annual_income", 999999) <= 1800000
            and not any(prop for prop in p.get("housing", {}).get("owned_properties", []) if prop.get("type") in ("flat", "house"))
        ),
        "reason": "You don't own a home and your income qualifies for CLSS benefit.",
    },
    {
        "id": "pmjjby",
        "name": "PM Jeevan Jyoti Bima Yojana",
        "category": "finance",
        "benefits": "₹2L life insurance at ₹436/year. Renewable annually.",
        "application_url": "https://jansuraksha.gov.in",
        "eligibility": lambda p: (
            18 <= p.get("personal", {}).get("age", 0) <= 50
        ),
        "reason": "You fall in the eligible age group (18–50). Very affordable life cover.",
    },
    {
        "id": "pmsby",
        "name": "PM Suraksha Bima Yojana",
        "category": "finance",
        "benefits": "₹2L accidental death/disability cover at ₹20/year.",
        "application_url": "https://jansuraksha.gov.in",
        "eligibility": lambda p: (
            18 <= p.get("personal", {}).get("age", 0) <= 70
        ),
        "reason": "Eligible by age. At ₹20/year, this is the cheapest insurance possible.",
    },
    {
        "id": "apy",
        "name": "Atal Pension Yojana",
        "category": "finance",
        "benefits": "Guaranteed pension of ₹1,000–5,000/month after age 60. Govt co-contributes for some.",
        "application_url": "https://npscra.nsdl.co.in/nps-lite.php",
        "eligibility": lambda p: (
            18 <= p.get("personal", {}).get("age", 0) <= 40
            and p.get("employment", {}).get("employer_type") not in ("government",)
        ),
        "reason": "Available for private sector employees under 40. Guaranteed pension product.",
    },
    {
        "id": "pmjay",
        "name": "Ayushman Bharat (PM Jan Arogya Yojana)",
        "category": "health",
        "benefits": "₹5L/year health cover per family. Cashless at 25,000+ hospitals.",
        "application_url": "https://beneficiary.nha.gov.in",
        "eligibility": lambda p: (
            p.get("government", {}).get("ration_card_category") in ("BPL", "AAY")
            or p.get("government", {}).get("caste_category") in ("sc", "st")
            or p.get("finance", {}).get("approximate_annual_income", 999999) < 200000
        ),
        "reason": "Based on your income/category, you may be eligible for free ₹5L health cover.",
    },
    {
        "id": "pm_mudra",
        "name": "PM Mudra Yojana",
        "category": "finance",
        "benefits": "Collateral-free loans ₹50K–₹10L for small businesses. 3 tiers: Shishu, Kishore, Tarun.",
        "application_url": "https://www.mudra.org.in",
        "eligibility": lambda p: (
            p.get("employment", {}).get("status") in ("self_employed",)
        ),
        "reason": "Self-employed individuals can get collateral-free business loans under Mudra.",
    },
    {
        "id": "sukanya_samriddhi",
        "name": "Sukanya Samriddhi Yojana",
        "category": "education",
        "benefits": "8.2% interest (tax-free), 80C deduction up to ₹1.5L. For girl children under 10.",
        "application_url": "https://www.nsiindia.gov.in",
        "eligibility": lambda p: (
            any(age < 10 for age in p.get("family", {}).get("children_ages", []))
            and p.get("family", {}).get("children_count", 0) > 0
        ),
        "reason": "You have a daughter under 10 — SSY offers the best guaranteed returns for girl child savings.",
    },
    {
        "id": "pm_kisan",
        "name": "PM Kisan Samman Nidhi",
        "category": "agriculture",
        "benefits": "₹6,000/year (₹2,000 every 4 months) directly to farmer's bank account.",
        "application_url": "https://pmkisan.gov.in",
        "eligibility": lambda p: (
            p.get("government", {}).get("is_farmer") is True
        ),
        "reason": "You indicated you are a farmer — PM Kisan gives ₹6,000/year directly to your account.",
    },
    {
        "id": "startup_india",
        "name": "Startup India Initiative",
        "category": "startup",
        "benefits": "3-year tax holiday, fund of funds access, regulatory relaxations, self-certification.",
        "application_url": "https://www.startupindia.gov.in",
        "eligibility": lambda p: (
            p.get("employment", {}).get("status") in ("self_employed",)
            and p.get("personal", {}).get("age", 0) < 45
        ),
        "reason": "Self-employed and under 45 — eligible to register as a recognized startup.",
    },
]


async def search_schemes(profile: dict, category: str = "all") -> list[dict]:
    """
    Match user profile against scheme eligibility criteria.
    Returns list of matching schemes sorted by relevance.
    """
    matches = []

    for scheme in CENTRAL_SCHEMES:
        if category != "all" and scheme["category"] != category:
            continue

        try:
            is_eligible = scheme["eligibility"](profile)
        except Exception:
            is_eligible = False

        if is_eligible:
            matches.append({
                "id": scheme["id"],
                "name": scheme["name"],
                "category": scheme["category"],
                "benefits": scheme["benefits"],
                "application_url": scheme["application_url"],
                "reason": scheme["reason"],
                "level": "central",
            })

    return matches
