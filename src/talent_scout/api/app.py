"""FastAPI server exposing the Talent Market Scout Agent and serving the built frontend."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command
from pydantic import BaseModel, Field

from talent_scout import __version__
from talent_scout.config import get_settings
from talent_scout.graph import build_talent_scout_graph
from talent_scout.models.schemas import HiringRequest, MarketBrief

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
    return RunResponse(
        thread_id=thread_id,
        status="completed",
        current_step=str(result.get("current_step") or "write_brief"),
        brief=brief,
        markdown=markdown,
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


@app.post("/api/runs", response_model=RunResponse)
def start_run(request: HiringRequest) -> RunResponse:
    """Start a new Talent Market Scout run on a fresh thread_id."""
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}
    result = _GRAPH.invoke({"request": request}, config=config)
    return _format_graph_result(thread_id, result)


@app.post("/api/runs/{thread_id}/resume", response_model=RunResponse)
def resume_run(thread_id: str, body: ResumeRunRequest) -> RunResponse:
    """Resume a paused run on the same thread_id via LangGraph Command(resume=...)."""
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = _GRAPH.get_state(config)
    if not snapshot or not snapshot.values:
        raise HTTPException(status_code=404, detail=f"Run thread '{thread_id}' not found.")

    result = _GRAPH.invoke(Command(resume=body.resume_data), config=config)
    return _format_graph_result(thread_id, result)


# Serve built React frontend in production (Cloud Run single-container deployment)
_FRONTEND_DIST = Path(__file__).resolve().parents[3] / "frontend" / "dist"
if _FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="frontend")
