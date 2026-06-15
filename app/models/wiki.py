from pydantic import BaseModel, Field
from typing import Optional, Any
from datetime import date


class SpouseInfo(BaseModel):
    employed: Optional[bool] = None
    approximate_income: Optional[int] = None
    employer_type: Optional[str] = None


class InsurancePolicy(BaseModel):
    provider: Optional[str] = None
    type: Optional[str] = None  # individual | family_floater | group
    sum_insured: Optional[int] = None
    premium_annual: Optional[int] = None
    family_covered: list[str] = []
    waiting_period_done: Optional[bool] = None
    pre_existing_covered: Optional[bool] = None


class ActiveLoan(BaseModel):
    type: Optional[str] = None  # home | car | personal | education | gold | business
    outstanding_amount: Optional[int] = None
    emi: Optional[int] = None
    bank: Optional[str] = None
    interest_rate: Optional[float] = None


class OwnedProperty(BaseModel):
    type: Optional[str] = None  # flat | house | plot | commercial
    city: Optional[str] = None
    approximate_value: Optional[int] = None
    on_loan: Optional[bool] = None


class PersonalProfile(BaseModel):
    name: Optional[str] = None
    age: Optional[int] = None
    date_of_birth: Optional[date] = None
    gender: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    pin_code: Optional[str] = None
    native_state: Optional[str] = None
    language_preference: list[str] = ["English"]
    education_level: Optional[str] = None
    religion: Optional[str] = None


class EmploymentProfile(BaseModel):
    status: Optional[str] = None  # employed | self_employed | unemployed | student | retired
    employer_name: Optional[str] = None
    employer_size: Optional[str] = None  # startup | small | mid | large | enterprise
    employer_type: Optional[str] = None  # private | public_sector | government | ngo
    designation: Optional[str] = None
    department: Optional[str] = None
    monthly_ctc: Optional[int] = None
    monthly_take_home: Optional[int] = None
    basic_pay: Optional[int] = None
    hra: Optional[int] = None
    pf_deducted_employee: Optional[int] = None
    pf_deducted_employer: Optional[int] = None
    joining_date: Optional[date] = None
    years_of_experience: Optional[float] = None
    industry: Optional[str] = None
    pf_uan: Optional[str] = None  # stored masked
    esic_applicable: Optional[bool] = None
    notice_period_months: Optional[int] = None
    work_mode: Optional[str] = None  # office | home | hybrid
    has_variable_pay: Optional[bool] = None
    variable_pay_annual: Optional[int] = None


class FamilyProfile(BaseModel):
    marital_status: Optional[str] = None  # single | married | divorced | widowed
    spouse: Optional[SpouseInfo] = None
    children_count: Optional[int] = None
    children_ages: list[int] = []
    parents_alive: Optional[bool] = None
    parents_dependent: Optional[bool] = None
    in_laws_dependent: Optional[bool] = None
    total_dependents: Optional[int] = None


class HousingProfile(BaseModel):
    status: Optional[str] = None  # renting | owned | living_with_family | company_provided
    city: Optional[str] = None
    monthly_rent: Optional[int] = None
    rent_agreement_exists: Optional[bool] = None
    owned_properties: list[OwnedProperty] = []


class HealthProfile(BaseModel):
    blood_group: Optional[str] = None
    known_conditions: list[str] = []
    medications_regular: list[str] = []
    has_health_insurance: Optional[bool] = None
    insurance_policies: list[InsurancePolicy] = []
    last_health_checkup_date: Optional[date] = None


class InvestmentsProfile(BaseModel):
    ppf: bool = False
    elss: bool = False
    nps: bool = False
    mutual_funds: bool = False
    direct_stocks: bool = False
    fd: bool = False
    real_estate: bool = False
    gold: bool = False
    sovereign_gold_bonds: bool = False


class FinanceProfile(BaseModel):
    approximate_annual_income: Optional[int] = None
    income_tax_regime: Optional[str] = None  # old | new
    current_tax_slab: Optional[str] = None
    active_loans: list[ActiveLoan] = []
    investments: InvestmentsProfile = InvestmentsProfile()
    monthly_savings_approx: Optional[int] = None
    credit_score_approx: Optional[int] = None
    has_emergency_fund: Optional[bool] = None
    emergency_fund_months: Optional[int] = None
    has_pan: Optional[bool] = None
    has_aadhaar: Optional[bool] = None
    gst_registered: Optional[bool] = None


class LegalProfile(BaseModel):
    owned_vehicles: list[str] = []
    has_will: Optional[bool] = None
    active_legal_matters: list[str] = []
    has_filed_fir_ever: Optional[bool] = None
    consumer_complaints_pending: Optional[int] = None


class GovernmentProfile(BaseModel):
    voter_id_registered: Optional[bool] = None
    ration_card_category: Optional[str] = None  # APL | BPL | AAY | none
    caste_category: Optional[str] = None  # general | obc | sc | st
    is_farmer: Optional[bool] = None
    land_owned_acres: Optional[float] = None
    disability: Optional[bool] = None
    disability_percentage: Optional[int] = None
    schemes_applied: list[str] = []
    schemes_approved: list[str] = []
    schemes_rejected: list[str] = []


class PreferencesProfile(BaseModel):
    preferred_language: str = "English"
    risk_appetite: Optional[str] = None  # conservative | moderate | aggressive
    notification_enabled: bool = True
    sections_active: list[str] = []


class UserWiki(BaseModel):
    personal: PersonalProfile = PersonalProfile()
    employment: EmploymentProfile = EmploymentProfile()
    family: FamilyProfile = FamilyProfile()
    housing: HousingProfile = HousingProfile()
    health: HealthProfile = HealthProfile()
    finance: FinanceProfile = FinanceProfile()
    legal: LegalProfile = LegalProfile()
    government: GovernmentProfile = GovernmentProfile()
    preferences: PreferencesProfile = PreferencesProfile()


class WikiUpdateRequest(BaseModel):
    section: str
    field_path: str       # dot-notation: "employment.basic_pay"
    value: Any
    confidence: float = Field(ge=0.0, le=1.0)
    source: str           # user_stated | document_analysis | agent_inferred
    reason: str


class UserFactCreate(BaseModel):
    category: str
    fact_key: str
    fact_value: str
    confidence: float = Field(ge=0.0, le=1.0)
    source: str
