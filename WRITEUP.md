# Talent Market Scout — Design Write-up

## 1. Architecture

I built the agent as a 10-node LangGraph `StateGraph` (`src/talent_scout/graph/builder.py`) backed by a single typed `AgentState` (`TypedDict`) and Pydantic v2 models for every structured LLM boundary (`ClarityAssessment`, `SearchPlan`, `BatchExtractionResult`, `MarketBrief`).

The main split in the design is keeping **language tasks** separate from **math and aggregation**:
- The LLM (Vertex AI Gemini, with a fallback model wired via `.with_fallbacks()`) judges clarity, drafts the search plan, calls the Adzuna `@tool`, filters posting relevance and extracts canonical skills per batch, and writes the final brief narrative.
- Deterministic Python (`src/talent_scout/analytics/metrics.py`) handles deduplication (by ID and normalized title/company/location), recency buckets, hourly/monthly-to-annual pay normalization, median and middle-50% (P25–P75) calculations, pay disclosure rates, and once-per-posting skill counting.

Doing the math in Python keeps every number in the brief traceable to real postings and stops the model from hallucinating medians or double-counting skills across batches. To handle >200 postings without blowing the context window, `route_after_fetch` splits postings into chunks of 40 and dispatches them in parallel via LangGraph's `Send` API (`BatchWorkerState`), merging outputs into `AgentState.batch_results` with an `operator.add` reducer.

Because free Adzuna keys have tight request quotas, the fetch layer requests `results_per_page=50`, packs title variants into `what_or` in a single call, caches responses on disk for 24 hours, and caps live calls per run. `InMemoryStore` remembers a user's preferred currency across separate runs.

## 2. Human-in-the-loop

The graph has two `interrupt()` checkpoints backed by `MemorySaver` so paused runs resume on the exact same `thread_id` via `Command(resume=...)`:

1. **Clarification pause (`clarify_with_user`):** After `assess_clarity`, a conditional edge routes clear requests (like *"Data Analyst, Bangalore"*) straight to `plan_search`. Ambiguous requests (like *"Engineer, Texas"*) pause with 1–3 targeted questions and optional suggestions. When resumed, the answers update the effective role/location/seniority and get logged in `RunNotes`. If the user gives a vague or empty answer (e.g., *"not sure"*), the node records an assumption and proceeds with broad defaults instead of looping forever.
2. **Optional search-plan approval (`approve_search_plan`):** When toggled on in the UI or CLI, the graph pauses after `plan_search` so the user can review or edit `primary_query`, `location_query`, `title_variants`, `country_code`, and `max_days_old` before spending an Adzuna call.

The FastAPI backend exposes `/api/runs` and `/api/runs/{thread_id}/resume`. Both the CLI and the React UI handle chaining both pauses on the same thread seamlessly.

## 3. Failure modes (honest assessment)

- **Adzuna only returns description snippets (~300–500 chars):** Skills buried lower in a job description are missed. The skill table reflects skills employers lead with, not total skill incidence, so we note this in every brief's Run Notes.
- **Predicted vs. disclosed salaries:** Adzuna frequently populates `salary_min`/`salary_max` with its own estimates (`salary_is_predicted=1`). Treating those as employer-disclosed pay inflates the disclosure rate. We exclude predicted pay from disclosed stats, which is more honest, though it can leave compensation `Low` confidence in markets where employers rarely post pay.
- **Pay-period and FX heuristics:** Detecting hourly vs. monthly vs. annual pay by numeric thresholds works for standard roles, but part-time stipends, internships, or unusual currencies can still be misclassified. Cross-currency conversion also uses static reference rates rather than a live FX feed.
- **Thin or niche markets:** Broadening retries (capped at 2: first expanding recency/radius, then relaxing city to country-wide) help recover some volume, but ultra-niche roles still end up with thin samples. We flag those with `Low` confidence rather than pretending the numbers are solid.
- **In-memory checkpointer on Cloud Run:** `MemorySaver` loses paused threads if a container restarts or scales across instances. For this project we pin Cloud Run to `--max-instances 1` and return a graceful fallback brief if an expired thread is resumed.

## 4. What's next

With more time, I would:
1. Swap `MemorySaver` and `InMemoryStore` for `PostgresSaver` / `PostgresStore` (or Cloud SQL / Firestore) so HITL threads survive restarts and multi-instance autoscaling.
2. Stream node-by-node progress to the UI over Server-Sent Events (SSE) instead of waiting for each HTTP POST to finish.
3. Pull live FX rates once per day and add a second jobs source (e.g., Greenhouse/Lever public boards) so the agent isn't limited to Adzuna's snippet length or quota.
4. Add an offline evaluation suite comparing extracted skills and salary bands against manually labeled postings to catch prompt regressions.
