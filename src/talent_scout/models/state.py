"""Typed LangGraph StateGraph schemas and reducers."""

import operator
from typing import Annotated, Any, TypedDict

from talent_scout.models.schemas import (
    BatchExtractionResult,
    ClarificationQuestion,
    HiringRequest,
    JobPosting,
    MarketBrief,
    SearchPlan,
)


class AgentState(TypedDict, total=False):
    """Primary state passed across all nodes of the Talent Market Scout StateGraph."""

    # 1. Intake & user preferences
    request: HiringRequest
    resolved_currency: str

    # 2. Clarity check & HITL clarification
    is_clear: bool
    clarity_reasoning: str
    clarifying_questions: list[ClarificationQuestion]
    clarification_answers: dict[str, str]
    clarification_skipped: bool

    # 3. Search planning & optional 2nd HITL approval
    search_plan: SearchPlan
    search_plan_approved: bool

    # 4. Fetching, deduplication & bounded retry loop (max 2 retries)
    raw_postings: list[JobPosting]
    postings: list[JobPosting]
    total_market_count: int | None
    broaden_retries: int
    api_calls_made: int
    fetch_warnings: Annotated[list[str], operator.add]

    # 5. Parallel batch analysis (LangGraph Send API fan-out / fan-in)
    batch_results: Annotated[list[BatchExtractionResult], operator.add]
    relevant_postings: list[JobPosting]
    computed_metrics: dict[str, Any]

    # 6. Final structured outputs
    market_brief: MarketBrief
    market_brief_markdown: str

    # 7. Execution trace for UI & debugging
    current_step: str
    assumptions: Annotated[list[str], operator.add]


class BatchWorkerState(TypedDict):
    """Isolated payload dispatched to each parallel batch worker via LangGraph Send."""

    batch_index: int
    role: str
    location: str
    seniority: str | None
    postings: list[JobPosting]
