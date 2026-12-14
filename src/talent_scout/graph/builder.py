"""LangGraph StateGraph wiring with HITL interrupts, bounded retry loop, Send batching, and Store."""

from __future__ import annotations

from typing import Literal

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.store.base import BaseStore
from langgraph.store.memory import InMemoryStore
from langgraph.types import Send

from talent_scout.config import get_settings
from talent_scout.graph.nodes import (
    analyze_batch_node,
    approve_search_plan_node,
    assess_clarity_node,
    broaden_search_node,
    clarify_with_user_node,
    fetch_postings_node,
    intake_node,
    merge_and_compute_node,
    plan_search_node,
    write_brief_node,
)
from talent_scout.models.state import AgentState


def route_after_clarity(state: AgentState) -> Literal["ambiguous", "clear"]:
    """Decision 1: Pause to ask clarifying questions if ambiguous, else skip straight to planning."""
    return "clear" if state.get("is_clear", True) else "ambiguous"


def route_after_plan(state: AgentState) -> Literal["review_plan", "skip_review"]:
    """Optional 2nd HITL pause: let the user approve/edit the search plan before fetching."""
    req = state["request"]
    return "review_plan" if req.approve_search_plan else "skip_review"


def route_after_fetch(
    state: AgentState,
) -> Literal["too_few_retry", "no_postings"] | list[Send]:
    """Decision 2: Broaden & retry (max 2 retries) if too few postings, else fan out batches via Send."""
    settings = get_settings()
    postings = state.get("postings", [])
    retries = state.get("broaden_retries", 0)
    api_calls = state.get("api_calls_made", 0)

    budget_allows_retry = settings.adzuna_mock_mode or api_calls < settings.adzuna_max_calls_per_run
    if (
        len(postings) < settings.min_relevant_postings
        and retries < settings.max_broaden_retries
        and budget_allows_retry
    ):
        return "too_few_retry"

    if not postings:
        return "no_postings"

    # Parallel batch fan-out using LangGraph's Send API (handles >200 postings safely)
    req = state["request"]
    batch_size = max(1, settings.batch_size)
    sends: list[Send] = []
    for idx, start in enumerate(range(0, len(postings), batch_size)):
        chunk = postings[start : start + batch_size]
        sends.append(
            Send(
                "analyze_batch",
                {
                    "batch_index": idx,
                    "role": req.role,
                    "location": req.location,
                    "seniority": req.seniority,
                    "postings": chunk,
                },
            )
        )
    return sends


def build_talent_scout_graph(
    *,
    checkpointer: BaseCheckpointSaver | None = None,
    store: BaseStore | None = None,
):
    """Compile the Talent Market Scout StateGraph with checkpointer and long-term Store."""
    builder = StateGraph(AgentState)

    # Register nodes
    builder.add_node("intake", intake_node)
    builder.add_node("assess_clarity", assess_clarity_node)
    builder.add_node("clarify_with_user", clarify_with_user_node)
    builder.add_node("plan_search", plan_search_node)
    builder.add_node("approve_search_plan", approve_search_plan_node)
    builder.add_node("fetch_postings", fetch_postings_node)
    builder.add_node("broaden_search", broaden_search_node)
    builder.add_node("analyze_batch", analyze_batch_node)
    builder.add_node("merge_and_compute", merge_and_compute_node)
    builder.add_node("write_brief", write_brief_node)

    # Linear & conditional edges
    builder.add_edge(START, "intake")
    builder.add_edge("intake", "assess_clarity")

    builder.add_conditional_edges(
        "assess_clarity",
        route_after_clarity,
        {
            "ambiguous": "clarify_with_user",
            "clear": "plan_search",
        },
    )
    builder.add_edge("clarify_with_user", "plan_search")

    builder.add_conditional_edges(
        "plan_search",
        route_after_plan,
        {
            "review_plan": "approve_search_plan",
            "skip_review": "fetch_postings",
        },
    )
    builder.add_edge("approve_search_plan", "fetch_postings")

    builder.add_conditional_edges(
        "fetch_postings",
        route_after_fetch,
        {
            "too_few_retry": "broaden_search",
            "enough_batch": "analyze_batch",
            "no_postings": "merge_and_compute",
        },
    )
    builder.add_edge("broaden_search", "fetch_postings")
    builder.add_edge("analyze_batch", "merge_and_compute")
    builder.add_edge("merge_and_compute", "write_brief")
    builder.add_edge("write_brief", END)

    return builder.compile(
        checkpointer=checkpointer if checkpointer is not None else MemorySaver(),
        store=store if store is not None else InMemoryStore(),
    )
