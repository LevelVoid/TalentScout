"""FastAPI endpoint tests for clear runs and HITL pause/resume flows."""

from fastapi.testclient import TestClient

from talent_scout.api.app import app

client = TestClient(app)


def test_health_endpoint() -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"


def test_api_clear_run_completes_immediately() -> None:
    resp = client.post(
        "/api/runs",
        json={"role": "Data Analyst", "location": "Bangalore, India"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    assert data["brief"]["role"] == "Data Analyst"
    assert data["markdown"].startswith("# Talent Market Brief:")
    assert isinstance(data["postings"], list)
    assert len(data["postings"]) > 0


def test_api_ambiguous_run_pauses_and_resumes() -> None:
    start = client.post(
        "/api/runs",
        json={"role": "Engineer", "location": "Texas"},
    )
    assert start.status_code == 200
    paused = start.json()
    assert paused["status"] == "interrupted"
    assert paused["interrupt"]["type"] == "clarification"
    thread_id = paused["thread_id"]

    resumed = client.post(
        f"/api/runs/{thread_id}/resume",
        json={
            "resume_data": {
                "role_specialty": "Software Engineer",
                "location_scope": "Austin, Texas",
                "seniority": "Senior",
            }
        },
    )
    assert resumed.status_code == 200
    done = resumed.json()
    assert done["status"] == "completed"
    assert done["brief"]["role"] == "Software Engineer"
    assert done["brief"]["location"] == "Austin, Texas"


def test_api_unknown_thread_returns_graceful_fallback() -> None:
    resp = client.post(
        "/api/runs/nonexistent-thread-id/resume",
        json={"resume_data": {"role_specialty": "Backend Engineer"}},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    assert data["brief"]["summary"]
    assert "traceback" not in data["brief"]["summary"].lower()

