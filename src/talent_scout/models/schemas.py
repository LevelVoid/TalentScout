"""Pydantic v2 schemas for structured LLM outputs, jobs data, and the Market Brief."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class ConfidenceLevel(StrEnum):
    """Evidence strength tag attached to every insight."""

    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class HiringOutlook(StrEnum):
    """Overall market difficulty assessment (exactly one per brief)."""

    FAVOURABLE = "Favourable"
    COMPETITIVE = "Competitive"
    HARD_TO_FILL = "Hard to fill"


class HiringRequest(BaseModel):
    """Structured hiring request captured during intake."""

    role: str = Field(..., min_length=1, description="Target job title or role")
    location: str = Field(..., min_length=1, description="Target city, state, or country")
    seniority: str | None = Field(default=None, description="e.g., Junior, Mid, Senior, Lead")
    work_mode: Literal["remote", "hybrid", "on-site", "any"] = Field(
        default="any",
        description="Work arrangement preference",
    )
    currency: str | None = Field(
        default=None,
        description="Preferred ISO currency code (e.g., USD, INR, GBP); falls back to Store/default",
    )
    user_id: str = Field(
        default="default",
        description="User identifier for cross-run LangGraph Store preferences",
    )
    approve_search_plan: bool = Field(
        default=False,
        description="Optional 2nd HITL pause to review/edit the search plan before fetching",
    )


class ClarificationQuestion(BaseModel):
    """A single targeted question shown to the user during a HITL pause."""

    id: str = Field(..., description="Short snake_case key for the answer")
    question: str = Field(..., description="Clear, concise question for the hiring team")
    suggestions: list[str] = Field(
        default_factory=list,
        description="Optional quick-pick example answers",
    )


class ClarityAssessment(BaseModel):
    """LLM structured judgment on whether the hiring request needs clarification."""

    is_clear: bool = Field(
        ...,
        description="True if role and location are specific enough to search accurately",
    )
    reasoning: str = Field(..., description="Brief rationale for the clarity decision")
    questions: list[ClarificationQuestion] = Field(
        default_factory=list,
        max_length=3,
        description="1-3 targeted questions when is_clear is False; empty when True",
    )


class SearchPlan(BaseModel):
    """Structured search plan drafted before querying the Adzuna API."""

    primary_query: str = Field(..., description="Main job title search query")
    title_variants: list[str] = Field(
        default_factory=list,
        description="Alternative job titles packed via what_or to conserve API calls",
    )
    country_code: str = Field(
        ...,
        description="Adzuna 2-letter lowercase country code (e.g., us, in, gb, ca, au, de)",
    )
    location_query: str = Field(..., description="Normalized location string for Adzuna `where`")
    max_days_old: int = Field(default=30, ge=1, le=365, description="Posting recency window in days")
    target_postings: int = Field(
        default=50,
        ge=10,
        le=250,
        description="Target number of postings to gather",
    )
    exclude_terms: list[str] = Field(
        default_factory=list,
        description="Keywords to exclude (e.g., intern when seeking Senior)",
    )
    distance_km: int | None = Field(
        default=None,
        description="Optional search radius in km (expanded when broadening)",
    )
    rationale: str = Field(default="", description="Short explanation of the search strategy")


class JobPosting(BaseModel):
    """Normalized job posting returned by Adzuna."""

    id: str
    title: str
    company: str = "Unknown"
    location: str = ""
    location_area: list[str] = Field(default_factory=list)
    description: str = ""
    created: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_is_predicted: bool = False
    contract_time: str | None = None
    contract_type: str | None = None
    category: str | None = None
    redirect_url: str | None = None
    currency: str = "USD"


class PostingAnalysisItem(BaseModel):
    """LLM extraction for a single posting inside a batch."""

    posting_id: str
    is_relevant: bool = Field(
        ...,
        description="Whether this posting genuinely matches the requested role",
    )
    skills: list[str] = Field(
        default_factory=list,
        description="Canonicalized skills mentioned in title/snippet (e.g., PostgreSQL not Postgres)",
    )


class BatchExtractionResult(BaseModel):
    """Structured output returned by one parallel batch analysis worker."""

    batch_index: int = 0
    items: list[PostingAnalysisItem] = Field(default_factory=list)


class SkillFrequency(BaseModel):
    """Skill demand metric counted once per unique relevant posting."""

    skill: str
    posting_count: int
    share_pct: float


class EmployerFrequency(BaseModel):
    """Top hiring employer metric."""

    employer: str
    posting_count: int


class CompensationSummary(BaseModel):
    """Normalized annual compensation statistics."""

    currency: str
    period: Literal["annual"] = "annual"
    disclosed_count: int
    predicted_count: int = 0
    total_postings: int
    disclosure_rate_pct: float
    median: float | None = None
    p25: float | None = None
    p75: float | None = None
    min_salary: float | None = None
    max_salary: float | None = None
    notes: str = ""


class MarketInsight(BaseModel):
    """Evidence-backed market finding with confidence tag and posting count."""

    category: Literal["demand", "compensation", "skills", "market"]
    finding: str = Field(..., description="Specific, evidence-backed finding")
    confidence: ConfidenceLevel
    posting_count: int = Field(..., ge=0, description="Number of postings supporting this finding")


class HiringRecommendations(BaseModel):
    """Actionable CSM recommendations for the client campaign."""

    suggested_job_title: str
    salary_band: str
    top_skills: list[str] = Field(..., min_length=1, max_length=10)
    rationale: str = ""


class RunNotes(BaseModel):
    """Audit trail of questions asked, data coverage, retries, and assumptions."""

    questions_asked: list[str] = Field(default_factory=list)
    answers_given: dict[str, str] = Field(default_factory=dict)
    total_market_count: int | None = None
    postings_fetched: int = 0
    postings_deduped: int = 0
    postings_analyzed: int = 0
    broaden_retries: int = 0
    api_calls_made: int = 0
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class MarketBrief(BaseModel):
    """Final structured talent market brief (exported as JSON and Markdown)."""

    role: str
    location: str
    summary: str = Field(..., description="2-3 concise sentences summarizing the market")
    hiring_outlook: HiringOutlook
    hiring_outlook_reason: str = Field(..., description="One-line justification for the outlook")
    insights: list[MarketInsight] = Field(..., min_length=1)
    recommendations: HiringRecommendations
    compensation: CompensationSummary
    top_skills: list[SkillFrequency] = Field(default_factory=list)
    top_employers: list[EmployerFrequency] = Field(default_factory=list)
    run_notes: RunNotes
