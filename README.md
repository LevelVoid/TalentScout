# Talent Market Scout

A human-in-the-loop agent built with LangGraph, LangChain, Vertex AI (Gemini), and the Adzuna Jobs API. Given a hiring request (role, location, and optional seniority, work mode, or currency), it checks if the request is specific enough, pauses to ask clarifying questions if not, pulls real job listings, analyzes demand, pay, and skills in batches, and outputs a structured market brief as both JSON and Markdown.

## How the graph works

```mermaid
flowchart TD
    START([Start]) --> intake[intake<br/>load/save currency in Store]
    intake --> assess[assess_clarity]
    assess -->|ambiguous| clarify[clarify_with_user<br/>HITL interrupt]
    assess -->|clear| plan[plan_search]
    clarify --> plan
    plan -->|approval enabled| approve[approve_search_plan<br/>optional 2nd interrupt]
    plan -->|default| fetch[fetch_postings<br/>Adzuna @tool + dedupe]
    approve --> fetch
    fetch -->|too few & retries < 2| broaden[broaden_search]
    broaden --> fetch
    fetch -->|enough or retries done| batch[analyze_batch<br/>parallel Send fan-out]
    fetch -->|0 postings| merge[merge_and_compute]
    batch --> merge
    merge --> brief[write_brief<br/>Pydantic JSON + Markdown]
    brief --> END([End])
```

### Core design choices
- **Split math from language:** Python handles deduplication, recency counts, hourly/monthly-to-annual pay normalization, median and middle-50% (P25–P75) ranges, disclosure rates, and confidence tags. The LLM handles clarity judgment, search planning, tool calling, batch relevance/skill extraction, and writing the brief around those exact numbers. That way every figure in the brief traces back to actual postings.
- **Strict API budget protection:** Free Adzuna keys have tight request quotas, so every search asks for `results_per_page=50`, packs title variants into `what_or` in a single call, caches responses on disk for 24 hours, and caps live calls per run (`ADZUNA_MAX_CALLS_PER_RUN=3`). Local development and tests run with `ADZUNA_MOCK_MODE=true` so they spend zero live calls.
- **Parallel batching:** When a query returns a large set of postings (including >200), `route_after_fetch` splits them into chunks of `BATCH_SIZE` (default 40) and fans out via LangGraph's `Send` API, then merges results through an `operator.add` reducer.
- **Long-term memory:** `InMemoryStore` saves a user's preferred currency across separate `thread_id` runs.

### Confidence tag thresholds
Every insight carries a confidence tag and the exact posting count behind it:
- **Demand & skills:** `High` (≥ 20 postings), `Medium` (8–19), `Low` (< 8).
- **Compensation (employer-disclosed pay only):** `High` (≥ 12 disclosed postings), `Medium` (5–11), `Low` (< 5). Adzuna-predicted salaries (`salary_is_predicted=1`) are tracked separately and excluded from the disclosed pay rate.

---

## Setup

Requires Python 3.11+, [`uv`](https://docs.astral.sh/uv/), and Node 20+ (only if rebuilding the frontend).

```bash
# 1. Copy the env template and fill in your GCP project + Adzuna keys
cp .env.example .env

# 2. Install Python dependencies
uv sync --extra dev

# 3. Authenticate with GCP locally if using Vertex AI
gcloud auth application-default login
```

Key environment variables (see [.env.example](.env.example)):
- `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`, `VERTEX_MODEL`, `VERTEX_BATCH_MODEL`, `VERTEX_FALLBACK_MODEL`
- `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`
- `ADZUNA_MOCK_MODE` (`true` for offline fixtures, `false` for live Adzuna calls)

---

## Running it

### 1. Web UI + FastAPI server
Build the React frontend once (if not already built), then start the server on port `8080`:

```bash
cd frontend && npm install && npm run build && cd ..
uv run talent-scout serve --reload
```

Open `http://localhost:8080`. The UI supports both the clarifying pause and the optional second pause to edit the search plan before fetching.

### 2. CLI (with interactive HITL prompts)
```bash
# Check active config and API budget settings
uv run talent-scout info

# Run a clear request and save JSON + Markdown outputs
uv run talent-scout run --role "Data Analyst" --location "Bangalore, India" --save-dir samples/clear_request

# Run an ambiguous request (triggers interactive clarifying questions)
uv run talent-scout run --role "Engineer" --location "Texas" --save-dir samples/ambiguous_request
```

### 3. Tests (0 live API calls)
```bash
uv run pytest -v
```

### 4. Docker / Cloud Run
```bash
docker build -t talent-scout .
docker run -p 8080:8080 --env-file .env talent-scout
```

When deploying to Cloud Run, set `--max-instances 1` (since `MemorySaver` stores paused HITL threads in memory) and attach a service account with `roles/aiplatform.user` so Vertex AI uses Application Default Credentials with no key files.

---

## Known limitations
- **Snippets, not full JDs:** Adzuna's search endpoint returns ~300–500 character description snippets, so skill counts reflect what employers put near the top of the posting, not every requirement in the full description.
- **Heuristic pay normalization:** Adzuna does not always tag whether a salary is hourly, monthly, or annual. Low numbers are converted using standard assumptions (2,080 hrs/yr for hourly, 12x for monthly), and cross-currency conversions use static reference FX rates. Both are flagged in Run Notes whenever triggered.
- **In-memory persistence:** `MemorySaver` and `InMemoryStore` reset on container restart. Moving to a Postgres-backed checkpointer/store is straightforward if multi-instance scaling is needed.
