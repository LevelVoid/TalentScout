"""Render a structured `MarketBrief` Pydantic model to client-ready Markdown."""

from __future__ import annotations

from talent_scout.models.schemas import MarketBrief

_CURRENCY_SYMBOLS: dict[str, str] = {
    "USD": "$",
    "INR": "₹",
    "GBP": "£",
    "EUR": "€",
    "CAD": "CA$",
    "AUD": "A$",
    "SGD": "S$",
}


def _fmt_money(value: float | None, currency: str) -> str:
    if value is None:
        return "N/A"
    sym = _CURRENCY_SYMBOLS.get(currency.upper(), f"{currency.upper()} ")
    return f"{sym}{value:,.0f}"


def render_brief_markdown(brief: MarketBrief) -> str:
    """Convert a structured `MarketBrief` into readable Markdown."""
    comp = brief.compensation
    lines: list[str] = [
        f"# Talent Market Brief: {brief.role} — {brief.location}",
        "",
        f"**Hiring Outlook:** `{brief.hiring_outlook.value}` — {brief.hiring_outlook_reason}",
        "",
        "## Executive Summary",
        brief.summary,
        "",
        "## Compensation Snapshot",
        f"- **Currency / Period:** {comp.currency} ({comp.period})",
        f"- **Median Salary:** {_fmt_money(comp.median, comp.currency)}",
        f"- **Middle 50% (P25–P75):** {_fmt_money(comp.p25, comp.currency)} – {_fmt_money(comp.p75, comp.currency)}",
        f"- **Pay Disclosure Rate:** {comp.disclosure_rate_pct:.1f}% ({comp.disclosed_count} of {comp.total_postings} postings)",
    ]
    if comp.notes:
        lines.append(f"- **Notes:** {comp.notes}")

    lines.extend(["", "## Key Market Insights"])
    for insight in brief.insights:
        lines.append(
            f"- **[{insight.confidence.value} · {insight.posting_count} postings]** "
            f"*({insight.category})* {insight.finding}"
        )

    rec = brief.recommendations
    lines.extend(
        [
            "",
            "## Recommendations",
            f"- **Suggested Job Title:** {rec.suggested_job_title}",
            f"- **Recommended Salary Band:** {rec.salary_band}",
            f"- **Top Skills to Lead With:** {', '.join(rec.top_skills)}",
        ]
    )
    if rec.rationale:
        lines.append(f"- **Rationale:** {rec.rationale}")

    if brief.top_skills:
        lines.extend(["", "## Most-Requested Skills (Once per Posting)"])
        lines.append("| Skill | Postings | Share |")
        lines.append("| :--- | :---: | :---: |")
        for s in brief.top_skills:
            lines.append(f"| {s.skill} | {s.posting_count} | {s.share_pct:.1f}% |")

    if brief.top_employers:
        lines.extend(["", "## Top Hiring Employers"])
        lines.append("| Employer | Open Postings |")
        lines.append("| :--- | :---: |")
        for e in brief.top_employers:
            lines.append(f"| {e.employer} | {e.posting_count} |")

    rn = brief.run_notes
    lines.extend(
        [
            "",
            "## Run Notes",
            f"- **Postings Fetched / Deduped / Analyzed:** {rn.postings_fetched} / {rn.postings_deduped} / {rn.postings_analyzed}",
        ]
    )
    if rn.total_market_count is not None:
        lines.append(f"- **Adzuna Total Market Count:** {rn.total_market_count:,}")
    lines.append(f"- **Broadening Retries Used:** {rn.broaden_retries}")
    lines.append(f"- **Live API Calls Made:** {rn.api_calls_made}")

    if rn.questions_asked:
        lines.append("- **Clarifying Q&A:**")
        for q in rn.questions_asked:
            lines.append(f"  - Q: {q}")
        for k, v in rn.answers_given.items():
            lines.append(f"  - A (`{k}`): {v}")
    else:
        lines.append("- **Clarifying Q&A:** None (request was clear; pause skipped)")

    if rn.assumptions:
        lines.append("- **Assumptions:**")
        for a in rn.assumptions:
            lines.append(f"  - {a}")

    if rn.warnings:
        lines.append("- **Warnings:**")
        for w in rn.warnings:
            lines.append(f"  - {w}")

    return "\n".join(lines).strip() + "\n"
