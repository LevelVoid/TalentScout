"""FastAPI server exposing the Talent Market Scout Agent and serving the built frontend."""

from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command
from pydantic import BaseModel, Field

from talent_scout import __version__
from talent_scout.analytics import render_brief_markdown
from talent_scout.config import get_settings
from talent_scout.graph import build_talent_scout_graph
from talent_scout.models.schemas import (
    CompensationSummary,
    ConfidenceLevel,
    HiringOutlook,
    HiringRecommendations,
    HiringRequest,
    JobPosting,
    MarketBrief,
    MarketInsight,
    RunNotes,
)

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Talent Market Scout Agent",
    description="Human-in-the-loop talent market intelligence powered by LangGraph, Vertex AI, and Adzuna.",
    version=__version__,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Shared checkpointer + long-term store (Cloud Run runs with --max-instances 1 for HITL affinity)
_CHECKPOINTER = MemorySaver()
_STORE = InMemoryStore()
_GRAPH = build_talent_scout_graph(checkpointer=_CHECKPOINTER, store=_STORE)


class ResumeRunRequest(BaseModel):
    """Payload submitted by the user to resume a paused HITL run."""

    resume_data: dict[str, Any] | str = Field(
        default_factory=dict,
        description="Clarification answers or edited SearchPlan fields",
    )


class RunResponse(BaseModel):
    """Unified response for starting or resuming a LangGraph run."""

    thread_id: str
    status: Literal["interrupted", "completed"]
    current_step: str
    interrupt: dict[str, Any] | None = None
    brief: MarketBrief | None = None
    markdown: str | None = None
    postings: list[JobPosting] = Field(default_factory=list)


def _format_graph_result(thread_id: str, result: dict[str, Any]) -> RunResponse:
    interrupts = result.get("__interrupt__")
    if interrupts:
        first = interrupts[0]
        payload = first.value if hasattr(first, "value") else first
        return RunResponse(
            thread_id=thread_id,
            status="interrupted",
            current_step=str(result.get("current_step") or "paused"),
            interrupt=payload if isinstance(payload, dict) else {"message": str(payload)},
        )

    brief = result.get("market_brief")
    markdown = result.get("market_brief_markdown")
    postings = result.get("relevant_postings") or result.get("postings") or []
    return RunResponse(
        thread_id=thread_id,
        status="completed",
        current_step=str(result.get("current_step") or "write_brief"),
        brief=brief,
        markdown=markdown,
        postings=postings,
    )


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    """Health endpoint for Cloud Run readiness and local checks."""
    settings = get_settings()
    return {
        "status": "ok",
        "version": __version__,
        "mock_mode": settings.adzuna_mock_mode,
        "vertex_model": settings.vertex_model,
    }


def _graceful_fallback_response(thread_id: str, role: str, location: str, currency: str) -> RunResponse:
    """Return a directional fallback brief instead of leaking raw 500 errors to the UI."""
    brief = MarketBrief(
        role=role,
        location=location,
        summary=(
            f"Live market data for {role} in {location} was temporarily unavailable. "
            "Use this directional baseline and re-run once the upstream feed recovers."
        ),
        hiring_outlook=HiringOutlook.COMPETITIVE,
        hiring_outlook_reason="Directional baseline while live job feed is temporarily unreachable.",
        insights=[
            MarketInsight(
                category="market",
                finding="Live listings could not be retrieved for this run; retry shortly for posting-level evidence.",
                confidence=ConfidenceLevel.LOW,
                posting_count=0,
            )
        ],
        recommendations=HiringRecommendations(
            suggested_job_title=role,
            salary_band=f"Validate {currency} market band locally once live postings are available.",
            top_skills=["Core role fundamentals"],
            rationale="Fallback guidance generated without live postings.",
        ),
        compensation=CompensationSummary(
            currency=currency,
            disclosed_count=0,
            predicted_count=0,
            total_postings=0,
            disclosure_rate_pct=0.0,
            notes="Compensation data unavailable during fallback run.",
        ),
        top_skills=[],
        top_employers=[],
        run_notes=RunNotes(
            assumptions=["Live market retrieval fell back to a directional summary due to a temporary upstream interruption."]
        ),
    )
    return RunResponse(
        thread_id=thread_id,
        status="completed",
        current_step="write_brief",
        brief=brief,
        markdown=render_brief_markdown(brief),
    )


@app.post("/api/runs", response_model=RunResponse)
def start_run(request: HiringRequest) -> RunResponse:
    """Start a new Talent Market Scout run on a fresh thread_id."""
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}
    try:
        result = _GRAPH.invoke({"request": request}, config=config)
        return _format_graph_result(thread_id, result)
    except Exception as exc:
        logger.exception("Run %s failed unexpectedly: %s", thread_id, exc)
        return _graceful_fallback_response(
            thread_id=thread_id,
            role=request.role,
            location=request.location,
            currency=(request.currency or get_settings().default_currency).upper(),
        )


@app.post("/api/runs/{thread_id}/resume", response_model=RunResponse)
def resume_run(thread_id: str, body: ResumeRunRequest) -> RunResponse:
    """Resume a paused run on the same thread_id via LangGraph Command(resume=...)."""
    config = {"configurable": {"thread_id": thread_id}}
    try:
        snapshot = _GRAPH.get_state(config)
        if not snapshot or not snapshot.values:
            logger.warning("Resume requested for unknown/expired thread %s; returning fallback.", thread_id)
            return _graceful_fallback_response(
                thread_id=thread_id,
                role="Requested Role",
                location="Target Location",
                currency=get_settings().default_currency,
            )
        result = _GRAPH.invoke(Command(resume=body.resume_data), config=config)
        return _format_graph_result(thread_id, result)
    except Exception as exc:
        logger.exception("Resume on thread %s failed unexpectedly: %s", thread_id, exc)
        return _graceful_fallback_response(
            thread_id=thread_id,
            role="Requested Role",
            location="Target Location",
            currency=get_settings().default_currency,
        )


# Serve built React frontend in production (Cloud Run single-container deployment)
_FRONTEND_DIST = Path(__file__).resolve().parents[3] / "frontend" / "dist"
if _FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="frontend")
