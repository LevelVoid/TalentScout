"""Deterministic analytics exports."""

from talent_scout.analytics.formatter import render_brief_markdown
from talent_scout.analytics.metrics import (
    aggregate_skills,
    assign_confidence,
    canonicalize_skill,
    compute_compensation_summary,
    compute_demand_metrics,
    convert_currency,
    deduplicate_postings,
    fallback_extract_skills,
    normalize_to_annual,
)

__all__ = [
    "aggregate_skills",
    "assign_confidence",
    "canonicalize_skill",
    "compute_compensation_summary",
    "compute_demand_metrics",
    "convert_currency",
    "deduplicate_postings",
    "fallback_extract_skills",
    "normalize_to_annual",
    "render_brief_markdown",
]
