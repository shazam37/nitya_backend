"""
Statutory employment entitlement calculations (India).
All figures based on Labour Code 2020 and EPF Act.
"""
from typing import Any


def calculate(calculation_type: str, params: dict) -> dict:
    handlers = {
        "pf_check": _pf_check,
        "gratuity": _gratuity,
        "esic_check": _esic_check,
        "notice_pay": _notice_pay,
        "basic_pay_ratio": _basic_pay_ratio,
    }
    handler = handlers.get(calculation_type)
    if not handler:
        return {"error": f"Unknown calculation type: {calculation_type}"}
    return handler(params)


def _pf_check(params: dict) -> dict:
    basic_pay = params.get("basic_pay", 0)
    pf_employee = params.get("pf_deducted_employee", 0)
    pf_employer = params.get("pf_deducted_employer", 0)

    # PF is 12% of basic pay (capped at ₹15,000 basic for mandatory contribution)
    # If basic > ₹15,000, both can contribute on ₹15,000 or actual basic (employer choice)
    pf_base = min(basic_pay, 15000)
    expected_employee = round(pf_base * 0.12)
    expected_employer = round(pf_base * 0.12)

    # Of employer's 12%: 8.33% goes to EPS (pension), 3.67% to EPF
    eps_contribution = round(min(basic_pay, 15000) * 0.0833)
    epf_employer = expected_employer - eps_contribution

    issues = []
    if pf_employee < expected_employee:
        issues.append(f"Employee PF deduction (₹{pf_employee}) is less than the required ₹{expected_employee}.")
    if pf_employer < expected_employer:
        issues.append(f"Employer PF contribution (₹{pf_employer}) is less than the required ₹{expected_employer}.")

    return {
        "basic_pay": basic_pay,
        "pf_base_used": pf_base,
        "expected_employee_pf": expected_employee,
        "expected_employer_pf": expected_employer,
        "eps_contribution": eps_contribution,
        "epf_employer_contribution": epf_employer,
        "actual_employee_pf": pf_employee,
        "actual_employer_pf": pf_employer,
        "is_correct": len(issues) == 0,
        "issues": issues,
        "note": "PF is mandatory for all establishments with 20+ employees. Employer must match employee contribution.",
    }


def _gratuity(params: dict) -> dict:
    monthly_ctc = params.get("monthly_ctc", 0)
    years_of_service = params.get("years_of_service", 0)
    last_drawn_basic = params.get("basic_pay", monthly_ctc * 0.5)  # estimate if not provided

    eligible = years_of_service >= 5

    # Gratuity = (Last drawn basic + DA) / 26 × 15 × years of service
    # For private sector without DA, use basic pay only
    gratuity_amount = round((last_drawn_basic / 26) * 15 * years_of_service) if eligible else 0

    # Tax exemption: up to ₹20,00,000 is tax-free for private sector employees
    tax_free_limit = 2000000
    taxable_gratuity = max(0, gratuity_amount - tax_free_limit)

    return {
        "years_of_service": years_of_service,
        "eligible": eligible,
        "gratuity_amount": gratuity_amount,
        "tax_free_limit": tax_free_limit,
        "taxable_gratuity": taxable_gratuity,
        "note": (
            "Gratuity requires minimum 5 years of continuous service. "
            "Formula: (Basic/26) × 15 × years. Tax-free up to ₹20L for private sector."
        ) if not eligible else (
            f"You are eligible for gratuity of ₹{gratuity_amount:,}. "
            "Tax-free up to ₹20L."
        ),
    }


def _esic_check(params: dict) -> dict:
    gross_salary = params.get("gross_salary", 0)
    threshold = 21000  # ESIC applicable if gross ≤ ₹21,000/month

    applicable = gross_salary <= threshold
    employee_contribution = round(gross_salary * 0.0075) if applicable else 0  # 0.75%
    employer_contribution = round(gross_salary * 0.0325) if applicable else 0  # 3.25%

    return {
        "gross_salary": gross_salary,
        "esic_applicable": applicable,
        "employee_contribution": employee_contribution,
        "employer_contribution": employer_contribution,
        "total_contribution": employee_contribution + employer_contribution,
        "note": (
            f"ESIC is applicable for employees with gross salary ≤ ₹{threshold:,}/month. "
            "Employee contributes 0.75%, employer 3.25%."
        ),
    }


def _notice_pay(params: dict) -> dict:
    monthly_ctc = params.get("monthly_ctc", 0)
    notice_period_months = params.get("notice_period_months", 1)
    days_served = params.get("days_served_in_notice", 0)

    daily_ctc = monthly_ctc / 30
    days_remaining = max(0, (notice_period_months * 30) - days_served)
    notice_pay_in_lieu = round(daily_ctc * days_remaining)

    return {
        "notice_period_months": notice_period_months,
        "days_remaining": days_remaining,
        "notice_pay_in_lieu": notice_pay_in_lieu,
        "note": f"If serving notice, no pay deducted. If employer waives notice: they pay ₹{notice_pay_in_lieu:,}. If you leave without notice: you owe ₹{notice_pay_in_lieu:,}.",
    }


def _basic_pay_ratio(params: dict) -> dict:
    basic_pay = params.get("basic_pay", 0)
    monthly_ctc = params.get("monthly_ctc", 0)

    if monthly_ctc == 0:
        return {"error": "monthly_ctc required"}

    ratio = round((basic_pay / monthly_ctc) * 100, 1)
    # New Labour Codes recommend basic ≥ 50% of CTC to prevent PF evasion
    compliant = ratio >= 50

    return {
        "basic_pay": basic_pay,
        "monthly_ctc": monthly_ctc,
        "basic_ratio_percent": ratio,
        "labour_code_compliant": compliant,
        "shortfall": max(0, round(monthly_ctc * 0.5) - basic_pay) if not compliant else 0,
        "pf_impact": (
            f"Because basic is artificially low at {ratio}% of CTC, your employer saves ₹{round((monthly_ctc * 0.06) - (basic_pay * 0.12)):,}/month on PF contributions. "
            "This also reduces your PF corpus, gratuity, and other statutory benefits."
        ) if not compliant else "Basic pay ratio is compliant.",
        "note": "New Labour Codes (2020) recommend basic pay ≥ 50% of CTC. Many companies artificially suppress basic pay to reduce PF liability.",
    }
