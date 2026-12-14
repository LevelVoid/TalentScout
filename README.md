# Talent Market Scout

Talent Market Scout is a LangGraph agent that takes a hiring request (role, location, and optional seniority, work mode, or currency), asks clarifying questions when the request is vague, fetches job postings from the Adzuna API, and returns a market brief in JSON and Markdown.

## What it does

![Talent Market Scout LangGraph](docs/graph.png)

Each run walks through the compiled `StateGraph` in `src/talent_scout/graph/builder.py`:

1. **Intake (`intake`)** — Stores the hiring request in typed graph state and checks `InMemoryStore` for the user's preferred currency (or saves the one they passed in).
2. **Clarity check (`assess_clarity` → `clarify_with_user`)** — If the role or location is too broad (for example, bare `Engineer` in `Texas`), the graph pauses via LangGraph `interrupt()` and returns 1–3 targeted questions. Once answered, it resumes on the same `thread_id` with `Command(resume=...)`. Clear requests (like `Data Analyst, Bangalore`) skip this pause.
3. **Search plan (`plan_search` → optional `approve_search_plan`)** — Drafts a search plan with the Adzuna country code, location filter, recency window, and title variants packed into `what_or`. If plan approval is toggled on, the graph pauses a second time so you can edit the plan before any API call is made.
4. **Fetch & retry (`fetch_postings` ↔ `broaden_search`)** — Calls the Adzuna Jobs API through a LangChain `@tool` bound to the model, then deduplicates postings by ID and `(title, company, location)`. If too few postings come back, it broadens the search (wider date range, radius, then country-wide) up to 2 times before moving on with what it found.
5. **Batched analysis (`analyze_batch` → `merge_and_compute`)** — Splits postings into batches of 40 and fans them out in parallel with LangGraph's `Send` API so large sets (>200 postings) stay within the context window. Each batch checks relevance and extracts normalized skills (`Postgres` → `PostgreSQL`, counted once per posting). Python then computes exact counts, recency buckets, top employers, annual median and middle-50% (P25–P75) pay, disclosure rate, and confidence tags.
6. **Brief generation (`write_brief`)** — Produces a structured Pydantic `MarketBrief` (summary, confidence-tagged insights, recommendations, hiring outlook, and run notes) and renders the matching Markdown version.

### Confidence tag thresholds
- **Demand & skills:** `High` (20+ postings), `Medium` (8–19), `Low` (< 8).
- **Compensation (employer-disclosed pay only):** `High` (12+ disclosed postings), `Medium` (5–11), `Low` (< 5). Adzuna-predicted salaries (`salary_is_predicted=1`) are excluded from the disclosed pay rate.

---

## Setup

Requires Python 3.11+, [`uv`](https://docs.astral.sh/uv/), and Node 20+ (only needed if you rebuild the frontend).

```bash
# 1. Copy the environment template and fill in your GCP project and Adzuna credentials
cp .env.example .env

# 2. Install Python dependencies
uv sync --extra dev

# 3. Authenticate with Google Cloud locally (for Vertex AI)
gcloud auth application-default login
```

See [`.env.example`](.env.example) for all configuration options. Keep `.env` local — it is gitignored and no keys or credentials belong in the repository.

---

## How to run it

### Web UI + FastAPI server
```bash
# Build the React frontend (served directly by FastAPI on port 8080)
cd frontend && npm install && npm run build && cd ..

# Start the server
uv run talent-scout serve --reload
```

Open `http://localhost:8080`. Both the clarifying pause and the optional search-plan approval/edit pause work inline in the UI.

### CLI
```bash
# Show current model, mock mode, and API call budget settings
uv run talent-scout info

# Clear request (skips pause, saves brief.json and brief.md)
uv run talent-scout run --role "Data Analyst" --location "Bangalore, India" --save-dir samples/clear_request

# Ambiguous request (prompts interactively on the HITL pause)
uv run talent-scout run --role "Engineer" --location "Texas" --save-dir samples/ambiguous_request
```

### Tests
All tests run with `ADZUNA_MOCK_MODE=true` and spend 0 live API calls:
```bash
uv run pytest -v
```

### Docker / Cloud Run
```bash
docker build -t talent-scout .
docker run -p 8080:8080 --env-file .env talent-scout
```

On Cloud Run, deploy with `--max-instances 1` so in-memory paused HITL threads stay on the same instance, and grant the Cloud Run service account `roles/aiplatform.user` for Vertex AI access.

---

## Known limitations

- **Adzuna description snippets:** The search API returns ~300–500 character snippets rather than full job descriptions, so skill counts reflect what employers mention near the top of each posting.
- **Pay normalization & FX:** Adzuna does not always tag pay periods, so low figures are normalized to annual using standard heuristics (2,080 hrs/yr for hourly, 12x for monthly). Cross-currency conversion uses static reference FX rates. Both are noted in Run Notes whenever applied.
- **In-memory state:** `MemorySaver` and `InMemoryStore` reset on server restart. Multi-instance deployments would need a Postgres-backed checkpointer and store.
- **Adzuna quota:** Free Adzuna keys have tight request caps. By default `.env.example` enables `ADZUNA_MOCK_MODE=true`; in live mode the agent fetches 50 postings per page, caches responses for 24 hours, and caps live calls per run (`ADZUNA_MAX_CALLS_PER_RUN=3`).
