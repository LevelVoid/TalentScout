"""Unit tests for deterministic market analytics and edge-case normalization."""

from talent_scout.analytics import (
    aggregate_skills,
    assign_confidence,
    canonicalize_skill,
    compute_compensation_summary,
    deduplicate_postings,
    normalize_to_annual,
)
from talent_scout.models.schemas import (
    BatchExtractionResult,
    ConfidenceLevel,
    JobPosting,
    PostingAnalysisItem,
)


def test_deduplicate_by_id_and_fingerprint() -> None:
    p1 = JobPosting(id="1", title="Data Analyst", company="Acme", location="Austin, TX")
    p2 = JobPosting(id="1", title="Data Analyst", company="Acme", location="Austin, TX")
    p3 = JobPosting(id="2", title="  data   analyst ", company="ACME", location="austin, tx")
    p4 = JobPosting(id="3", title="Senior Data Analyst", company="Acme", location="Austin, TX")

    deduped = deduplicate_postings([p1, p2, p3, p4])
    assert [p.id for p in deduped] == ["1", "3"]


def test_hourly_and_monthly_salary_normalization() -> None:
    annual_from_hourly, note_h = normalize_to_annual(75.0, "USD")
    assert annual_from_hourly == 75.0 * 2080
    assert note_h is not None and "hourly" in note_h.lower()

    annual_from_monthly, note_m = normalize_to_annual(8000.0, "USD")
    assert annual_from_monthly == 96000.0
    assert note_m is not None and "monthly" in note_m.lower()

    annual_already, note_a = normalize_to_annual(140000.0, "USD")
    assert annual_already == 140000.0
    assert note_a is None


def test_compensation_excludes_predicted_from_disclosed_rate() -> None:
    postings = [
        JobPosting(id="1", title="A", salary_min=100000, salary_max=120000, salary_is_predicted=False, currency="USD"),
        JobPosting(id="2", title="B", salary_min=60, salary_max=80, salary_is_predicted=False, currency="USD"),
        JobPosting(id="3", title="C", salary_min=130000, salary_max=150000, salary_is_predicted=True, currency="USD"),
        JobPosting(id="4", title="D", salary_min=None, salary_max=None, salary_is_predicted=False, currency="USD"),
    ]
    comp, assumptions = compute_compensation_summary(postings, "USD")
    assert comp.total_postings == 4
    assert comp.disclosed_count == 2
    assert comp.predicted_count == 1
    assert comp.disclosure_rate_pct == 50.0
    assert comp.median is not None
    assert any("hourly" in a.lower() for a in assumptions)


def test_skill_canonicalization_and_once_per_posting_counting() -> None:
    assert canonicalize_skill("Postgres") == "PostgreSQL"
    assert canonicalize_skill("PowerBI") == "Power BI"
    assert canonicalize_skill("k8s") == "Kubernetes"

    batches = [
        BatchExtractionResult(
            batch_index=0,
            items=[
                PostingAnalysisItem(
                    posting_id="1",
                    is_relevant=True,
                    skills=["Postgres", "PostgreSQL", "Python"],
                ),
                PostingAnalysisItem(
                    posting_id="2",
                    is_relevant=True,
                    skills=["PostgreSQL", "SQL"],
                ),
            ],
        )
    ]
    skills = aggregate_skills(batches, {"1", "2"})
    by_name = {s.skill: s for s in skills}
    # Counted once per posting -> 2 out of 2 (100%), not 3!
    assert by_name["PostgreSQL"].posting_count == 2
    assert by_name["PostgreSQL"].share_pct == 100.0


def test_confidence_thresholds() -> None:
    assert assign_confidence(25) == ConfidenceLevel.HIGH
    assert assign_confidence(10) == ConfidenceLevel.MEDIUM
    assert assign_confidence(3) == ConfidenceLevel.LOW
    assert assign_confidence(12, is_compensation=True) == ConfidenceLevel.HIGH
    assert assign_confidence(6, is_compensation=True) == ConfidenceLevel.MEDIUM
    assert assign_confidence(2, is_compensation=True) == ConfidenceLevel.LOW
