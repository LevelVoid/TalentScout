"""Deterministic analytics for deduplication, salary normalization, skills, and confidence tags."""

from __future__ import annotations

import re
import statistics
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from talent_scout.models.schemas import (
    BatchExtractionResult,
    CompensationSummary,
    ConfidenceLevel,
    EmployerFrequency,
    JobPosting,
    SkillFrequency,
)

# Reference FX rates to USD (used only when posting currency != target currency; noted in Run Notes)
_TO_USD: dict[str, float] = {
    "USD": 1.0,
    "EUR": 1.08,
    "GBP": 1.27,
    "CAD": 0.73,
    "AUD": 0.65,
    "INR": 0.0119,
    "SGD": 0.74,
    "CHF": 1.13,
    "NZD": 0.60,
    "BRL": 0.18,
    "ZAR": 0.055,
    "PLN": 0.25,
    "MXN": 0.055,
    "RUB": 0.011,
}

# Canonical skill alias map (lowercased key -> canonical display name)
_SKILL_ALIASES: dict[str, str] = {
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "postgre sql": "PostgreSQL",
    "powerbi": "Power BI",
    "power bi": "Power BI",
    "ms excel": "Excel",
    "microsoft excel": "Excel",
    "excel": "Excel",
    "python": "Python",
    "py": "Python",
    "sql": "SQL",
    "mysql": "MySQL",
    "tsql": "SQL",
    "t-sql": "SQL",
    "js": "JavaScript",
    "javascript": "JavaScript",
    "ts": "TypeScript",
    "typescript": "TypeScript",
    "node": "Node.js",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "react": "React",
    "reactjs": "React",
    "react.js": "React",
    "k8s": "Kubernetes",
    "kubernetes": "Kubernetes",
    "docker": "Docker",
    "aws": "AWS",
    "amazon web services": "AWS",
    "gcp": "GCP",
    "google cloud": "GCP",
    "google cloud platform": "GCP",
    "azure": "Azure",
    "ci/cd": "CI/CD",
    "cicd": "CI/CD",
    "rest": "REST APIs",
    "rest api": "REST APIs",
    "rest apis": "REST APIs",
    "restful apis": "REST APIs",
    "fastapi": "FastAPI",
    "tableau": "Tableau",
    "looker": "Looker",
    "snowflake": "Snowflake",
    "dbt": "dbt",
    "airflow": "Apache Airflow",
    "apache airflow": "Apache Airflow",
    "terraform": "Terraform",
    "go": "Go",
    "golang": "Go",
    "java": "Java",
    "spring boot": "Spring Boot",
    "kafka": "Kafka",
    "redis": "Redis",
    "linux": "Linux",
    "cobol": "COBOL",
    "jcl": "JCL",
    "db2": "DB2",
    "mainframe": "Mainframe",
    "a/b testing": "A/B Testing",
    "ab testing": "A/B Testing",
}


def _norm_text(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


def deduplicate_postings(postings: list[JobPosting]) -> list[JobPosting]:
    """Remove exact ID duplicates and near-duplicate (title, company, location) postings."""
    seen_ids: set[str] = set()
    seen_fingerprints: set[tuple[str, str, str]] = set()
    unique: list[JobPosting] = []

    for p in postings:
        if p.id in seen_ids:
            continue
        fp = (_norm_text(p.title), _norm_text(p.company), _norm_text(p.location))
        if fp in seen_fingerprints:
            continue
        seen_ids.add(p.id)
        seen_fingerprints.add(fp)
        unique.append(p)
    return unique


def canonicalize_skill(raw_skill: str) -> str:
    """Normalize skill spelling variants (e.g. 'Postgres' -> 'PostgreSQL')."""
    cleaned = re.sub(r"\s+", " ", raw_skill.strip())
    if not cleaned:
        return ""
    low = cleaned.lower()
    if low in _SKILL_ALIASES:
        return _SKILL_ALIASES[low]
    # Preserve acronyms (e.g., ETL, NLP, BI, ML)
    if cleaned.isupper() and len(cleaned) <= 5:
        return cleaned
    return cleaned


def convert_currency(amount: float, from_currency: str, to_currency: str) -> float:
    """Convert an amount between currencies via USD reference rates."""
    src = from_currency.upper()
    dst = to_currency.upper()
    if src == dst:
        return amount
    usd_rate_src = _TO_USD.get(src, 1.0)
    usd_rate_dst = _TO_USD.get(dst, 1.0)
    return (amount * usd_rate_src) / usd_rate_dst


def normalize_to_annual(amount: float, currency: str) -> tuple[float, str | None]:
    """Normalize obviously hourly/daily/monthly pay to an annual figure.

    Returns (annual_amount, assumption_note_or_none).
    """
    cur = currency.upper()
    # Convert to USD temporarily for scale detection
    usd_equiv = convert_currency(amount, cur, "USD")

    if usd_equiv <= 0:
        return 0.0, None
    if usd_equiv < 300:
        # Hourly rate (e.g., $65/hr -> * 2,080 hours/year)
        return amount * 2080.0, "Normalized hourly pay rates to annual using 2,080 hours/year."
    if usd_equiv < 1500:
        # Daily rate (e.g., $600/day -> * 260 workdays/year)
        return amount * 260.0, "Normalized daily pay rates to annual using 260 workdays/year."
    if usd_equiv < 12000:
        # Monthly rate (e.g., $6,000/mo -> * 12 months/year)
        return amount * 12.0, "Normalized monthly pay rates to annual using 12 months/year."
    return amount, None


def _percentile(sorted_vals: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile (0..100) on a non-empty sorted list."""
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return sorted_vals[f]
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def compute_compensation_summary(
    postings: list[JobPosting],
    target_currency: str,
) -> tuple[CompensationSummary, list[str]]:
    """Compute annual median, middle 50% (P25-P75), and pay disclosure rate."""
    target = target_currency.upper()
    total = len(postings)
    disclosed_midpoints: list[float] = []
    predicted_count = 0
    assumptions: set[str] = set()

    for p in postings:
        if p.salary_min is None and p.salary_max is None:
            continue
        if p.salary_is_predicted:
            predicted_count += 1
            continue

        low = p.salary_min if p.salary_min is not None else p.salary_max
        high = p.salary_max if p.salary_max is not None else p.salary_min
        assert low is not None and high is not None
        if low > high:
            low, high = high, low

        mid = (low + high) / 2.0
        annual_mid, norm_note = normalize_to_annual(mid, p.currency)
        if norm_note:
            assumptions.add(norm_note)

        if p.currency.upper() != target:
            annual_mid = convert_currency(annual_mid, p.currency, target)
            assumptions.add(
                f"Converted salaries from {p.currency.upper()} to {target} using reference FX rates."
            )

        if annual_mid > 0:
            disclosed_midpoints.append(round(annual_mid, 2))

    disclosed_count = len(disclosed_midpoints)
    disclosure_rate = round((disclosed_count / total) * 100.0, 1) if total > 0 else 0.0

    if not disclosed_midpoints:
        note = (
            "No employer-disclosed salaries found in the analyzed postings."
            + (
                f" ({predicted_count} postings carried Adzuna predicted estimates, excluded from disclosed pay.)"
                if predicted_count
                else ""
            )
        )
        return (
            CompensationSummary(
                currency=target,
                disclosed_count=0,
                predicted_count=predicted_count,
                total_postings=total,
                disclosure_rate_pct=0.0,
                notes=note,
            ),
            sorted(assumptions),
        )

    sorted_vals = sorted(disclosed_midpoints)
    median_val = round(statistics.median(sorted_vals), 0)
    p25_val = round(_percentile(sorted_vals, 25), 0)
    p75_val = round(_percentile(sorted_vals, 75), 0)

    notes = (
        f"Based on {disclosed_count} of {total} postings ({disclosure_rate}%) with employer-disclosed pay."
    )
    if predicted_count:
        notes += f" Excluded {predicted_count} Adzuna-predicted estimates from disclosed pay stats."

    return (
        CompensationSummary(
            currency=target,
            disclosed_count=disclosed_count,
            predicted_count=predicted_count,
            total_postings=total,
            disclosure_rate_pct=disclosure_rate,
            median=median_val,
            p25=p25_val,
            p75=p75_val,
            min_salary=round(sorted_vals[0], 0),
            max_salary=round(sorted_vals[-1], 0),
            notes=notes,
        ),
        sorted(assumptions),
    )


def compute_demand_metrics(postings: list[JobPosting]) -> dict[str, Any]:
    """Compute posting recency distribution and top hiring employers."""
    now = datetime.now(UTC)
    buckets = {"last_7_days": 0, "last_14_days": 0, "last_30_days": 0, "older_or_unknown": 0}
    employers: Counter[str] = Counter()

    for p in postings:
        emp = p.company.strip() if p.company else "Unknown"
        if emp and emp.lower() != "unknown":
            employers[emp] += 1

        if not p.created:
            buckets["older_or_unknown"] += 1
            continue
        try:
            dt = datetime.fromisoformat(p.created.replace("Z", "+00:00"))
            age_days = max(0, (now - dt).days)
            if age_days <= 7:
                buckets["last_7_days"] += 1
            elif age_days <= 14:
                buckets["last_14_days"] += 1
            elif age_days <= 30:
                buckets["last_30_days"] += 1
            else:
                buckets["older_or_unknown"] += 1
        except ValueError:
            buckets["older_or_unknown"] += 1

    top_employers = [
        EmployerFrequency(employer=name, posting_count=count)
        for name, count in employers.most_common(10)
    ]
    return {
        "relevant_count": len(postings),
        "recency": buckets,
        "top_employers": top_employers,
    }


def aggregate_skills(
    batch_results: list[BatchExtractionResult],
    relevant_ids: set[str],
    top_n: int = 12,
) -> list[SkillFrequency]:
    """Count canonicalized skills at most once per unique relevant posting."""
    total = len(relevant_ids)
    if total == 0:
        return []

    seen_per_posting: dict[str, set[str]] = {}
    for batch in batch_results:
        for item in batch.items:
            if item.posting_id not in relevant_ids or not item.is_relevant:
                continue
            bucket = seen_per_posting.setdefault(item.posting_id, set())
            for raw_skill in item.skills:
                canon = canonicalize_skill(raw_skill)
                if canon:
                    bucket.add(canon)

    counts: Counter[str] = Counter()
    for skills_set in seen_per_posting.values():
        for skill in skills_set:
            counts[skill] += 1

    return [
        SkillFrequency(
            skill=skill,
            posting_count=count,
            share_pct=round((count / total) * 100.0, 1),
        )
        for skill, count in counts.most_common(top_n)
    ]


def assign_confidence(posting_count: int, *, is_compensation: bool = False) -> ConfidenceLevel:
    """Deterministic confidence tag thresholds (documented in README and write-up).

    - Demand/Skills: High >= 20 postings, Medium >= 8, Low < 8
    - Compensation (disclosed count): High >= 12 disclosed, Medium >= 5, Low < 5
    """
    if is_compensation:
        if posting_count >= 12:
            return ConfidenceLevel.HIGH
        if posting_count >= 5:
            return ConfidenceLevel.MEDIUM
        return ConfidenceLevel.LOW

    if posting_count >= 20:
        return ConfidenceLevel.HIGH
    if posting_count >= 8:
        return ConfidenceLevel.MEDIUM
    return ConfidenceLevel.LOW


def fallback_extract_skills(posting: JobPosting) -> list[str]:
    """Deterministic keyword fallback used when running without a live LLM or on batch error."""
    text = f"{posting.title} {posting.description}".lower()
    found: set[str] = set()
    for alias, canonical in _SKILL_ALIASES.items():
        if re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", text):
            found.add(canonical)
    return sorted(found)
