"""End-to-end LangGraph StateGraph tests (0 live Adzuna or Vertex AI calls)."""

from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command

from talent_scout.graph import build_talent_scout_graph
from talent_scout.models.schemas import ConfidenceLevel, HiringOutlook, HiringRequest, MarketBrief


def test_clear_request_skips_pause_and_produces_brief() -> None:
    graph = build_talent_scout_graph()
    config = {"configurable": {"thread_id": "test-clear-1"}}

    result = graph.invoke(
        {"request": HiringRequest(role="Data Analyst", location="Bangalore, India")},
        config=config,
    )

    assert "__interrupt__" not in result
    assert result["clarification_skipped"] is True
    assert result["resolved_currency"] == "INR"
    brief: MarketBrief = result["market_brief"]
    assert brief.run_notes.api_calls_made == 0
    assert brief.run_notes.postings_fetched == 36
    assert brief.run_notes.postings_deduped < brief.run_notes.postings_fetched
    assert brief.run_notes.postings_analyzed >= 20
    assert brief.compensation.currency == "INR"
    assert any(s.skill == "PostgreSQL" for s in brief.top_skills)
    assert "# Talent Market Brief:" in result["market_brief_markdown"]


def test_ambiguous_request_pauses_and_resumes_on_same_thread() -> None:
    graph = build_talent_scout_graph(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "test-ambiguous-1"}}

    # Step 1: Initial invoke pauses on interrupt()
    paused = graph.invoke(
        {"request": HiringRequest(role="Engineer", location="Texas")},
        config=config,
    )
    assert "__interrupt__" in paused
    interrupt_payload = paused["__interrupt__"][0].value
    assert interrupt_payload["type"] == "clarification"
    assert 1 <= len(interrupt_payload["questions"]) <= 3

    # Step 2: Resume on the exact same thread_id with Command(resume=...)
    resumed = graph.invoke(
        Command(
            resume={
                "role_specialty": "Software Engineer",
                "location_scope": "Austin, Texas",
                "seniority": "Senior",
            }
        ),
        config=config,
    )
    assert "__interrupt__" not in resumed
    brief: MarketBrief = resumed["market_brief"]
    assert brief.role == "Software Engineer"
    assert brief.location == "Austin, Texas"
    assert len(brief.run_notes.questions_asked) >= 2
    assert brief.run_notes.answers_given["role_specialty"] == "Software Engineer"
    assert brief.run_notes.postings_analyzed > 20
    # Hourly postings in fixture were normalized to annual
    assert any("hourly" in a.lower() for a in brief.run_notes.assumptions)


def test_vague_clarification_answer_handled_gracefully() -> None:
    graph = build_talent_scout_graph(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "test-vague-answer"}}

    paused = graph.invoke(
        {"request": HiringRequest(role="Engineer", location="Texas")},
        config=config,
    )
    assert "__interrupt__" in paused

    resumed = graph.invoke(
        Command(resume={"role_specialty": "not sure", "location_scope": "any"}),
        config=config,
    )
    brief: MarketBrief = resumed["market_brief"]
    assert brief.summary
    assert any("non-specific" in a.lower() for a in brief.run_notes.assumptions)


def test_optional_second_pause_search_plan_approval() -> None:
    graph = build_talent_scout_graph(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "test-plan-approval"}}

    paused = graph.invoke(
        {
            "request": HiringRequest(
                role="Data Analyst",
                location="Bangalore, India",
                approve_search_plan=True,
            )
        },
        config=config,
    )
    assert "__interrupt__" in paused
    payload = paused["__interrupt__"][0].value
    assert payload["type"] == "search_plan_approval"

    resumed = graph.invoke(
        Command(resume={"max_days_old": 14}),
        config=config,
    )
    assert resumed["search_plan"].max_days_old == 14
    assert resumed["search_plan_approved"] is True
    assert resumed["market_brief"].run_notes.postings_analyzed > 0


def test_niche_role_triggers_bounded_two_retry_broadening() -> None:
    graph = build_talent_scout_graph()
    config = {"configurable": {"thread_id": "test-niche-retry"}}

    result = graph.invoke(
        {"request": HiringRequest(role="COBOL Mainframe Architect", location="Boise, Idaho")},
        config=config,
    )
    brief: MarketBrief = result["market_brief"]
    # Bounded to at most 2 retries
    assert brief.run_notes.broaden_retries == 2
    assert brief.run_notes.postings_analyzed == 9


def test_zero_postings_edge_case_does_not_crash() -> None:
    graph = build_talent_scout_graph()
    config = {"configurable": {"thread_id": "test-zero-postings"}}

    result = graph.invoke(
        {"request": HiringRequest(role="Zero Quantum Specialist", location="Remote, US")},
        config=config,
    )
    brief: MarketBrief = result["market_brief"]
    assert brief.run_notes.postings_analyzed == 0
    assert brief.hiring_outlook == HiringOutlook.HARD_TO_FILL
    assert brief.insights[0].confidence == ConfidenceLevel.LOW


def test_high_volume_over_200_postings_uses_parallel_send_batches() -> None:
    graph = build_talent_scout_graph()
    config = {"configurable": {"thread_id": "test-high-volume"}}

    result = graph.invoke(
        {"request": HiringRequest(role="High Volume Software Engineer", location="New York, NY")},
        config=config,
    )
    brief: MarketBrief = result["market_brief"]
    assert brief.run_notes.postings_analyzed == 240
    # 240 postings / batch_size 40 = 6 parallel Send batches merged via operator.add
    assert len(result["batch_results"]) == 6


def test_long_term_store_remembers_currency_across_runs() -> None:
    store = InMemoryStore()
    graph = build_talent_scout_graph(store=store)

    # Run 1: user specifies GBP
    r1 = graph.invoke(
        {
            "request": HiringRequest(
                role="Data Analyst",
                location="Bangalore, India",
                currency="GBP",
                user_id="recruiter-alice",
            )
        },
        config={"configurable": {"thread_id": "store-run-1"}},
    )
    assert r1["resolved_currency"] == "GBP"

    # Run 2: same user omits currency -> loaded automatically from LangGraph Store
    r2 = graph.invoke(
        {
            "request": HiringRequest(
                role="Data Analyst",
                location="Bangalore, India",
                currency=None,
                user_id="recruiter-alice",
            )
        },
        config={"configurable": {"thread_id": "store-run-2"}},
    )
    assert r2["resolved_currency"] == "GBP"
    assert any("long-term memory" in a.lower() for a in r2["market_brief"].run_notes.assumptions)
