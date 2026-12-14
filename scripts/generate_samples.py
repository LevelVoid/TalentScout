"""Generate the two required sample runs (clear + ambiguous HITL) into samples/."""

from __future__ import annotations

import json
from pathlib import Path

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from talent_scout.graph import build_talent_scout_graph
from talent_scout.models.schemas import HiringRequest


def main() -> None:
    graph = build_talent_scout_graph(checkpointer=MemorySaver())

    # 1. Clear request: Data Analyst, Bangalore (skips HITL pause)
    clear_dir = Path("samples/clear_request")
    clear_dir.mkdir(parents=True, exist_ok=True)
    clear_req = HiringRequest(role="Data Analyst", location="Bangalore, India", currency="INR")
    clear_res = graph.invoke(
        {"request": clear_req},
        config={"configurable": {"thread_id": "sample-clear-run"}},
    )
    assert "__interrupt__" not in clear_res, "Expected clear request to skip pause"
    (clear_dir / "brief.json").write_text(
        clear_res["market_brief"].model_dump_json(indent=2), encoding="utf-8"
    )
    (clear_dir / "brief.md").write_text(clear_res["market_brief_markdown"], encoding="utf-8")
    (clear_dir / "run_info.json").write_text(
        json.dumps(
            {
                "input_request": clear_req.model_dump(),
                "clarification_skipped": True,
                "questions_asked": [],
                "answers_given": {},
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print("CLEAR RUN:", clear_res["market_brief"].run_notes.model_dump())

    # 2. Ambiguous request: Engineer, Texas (triggers HITL pause + resumes on same thread)
    amb_dir = Path("samples/ambiguous_request")
    amb_dir.mkdir(parents=True, exist_ok=True)
    amb_req = HiringRequest(role="Engineer", location="Texas", currency="USD")
    amb_cfg = {"configurable": {"thread_id": "sample-ambiguous-run"}}
    paused = graph.invoke({"request": amb_req}, config=amb_cfg)
    assert "__interrupt__" in paused, "Expected ambiguous request to pause"

    interrupt_payload = paused["__interrupt__"][0].value
    questions = interrupt_payload.get("questions", [])
    answers: dict[str, str] = {}
    for q in questions:
        qid = q["id"]
        qtext = q["question"].lower()
        if any(k in qid.lower() or k in qtext for k in ("role", "specialty", "discipline", "type", "kind")):
            answers[qid] = "Software Engineer"
        elif any(k in qid.lower() or k in qtext for k in ("location", "city", "metro", "state", "area", "where")):
            answers[qid] = "Austin, Texas"
        elif any(k in qid.lower() or k in qtext for k in ("seniority", "level", "experience")):
            answers[qid] = "Senior"
        else:
            answers[qid] = (q.get("suggestions") or ["Software Engineer"])[0]

    resumed = graph.invoke(Command(resume=answers), config=amb_cfg)
    assert "__interrupt__" not in resumed, "Expected resumed run to complete"
    (amb_dir / "brief.json").write_text(
        resumed["market_brief"].model_dump_json(indent=2), encoding="utf-8"
    )
    (amb_dir / "brief.md").write_text(resumed["market_brief_markdown"], encoding="utf-8")
    (amb_dir / "clarification_qa.json").write_text(
        json.dumps(
            {
                "input_request": amb_req.model_dump(),
                "clarification_skipped": False,
                "pause_reasoning": interrupt_payload.get("reasoning", ""),
                "questions_asked": questions,
                "answers_given": answers,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print("AMBIGUOUS RUN:", resumed["market_brief"].run_notes.model_dump())


if __name__ == "__main__":
    main()
