# Talent Market Scout Agent

A human-in-the-loop AI agent built with **LangGraph**, **LangChain**, **Vertex AI (Gemini)**, and the **Adzuna Jobs API** that turns a hiring request into an evidence-backed talent market brief (JSON + Markdown).

## Quick Start

```bash
# 1. Copy environment template and fill in your GCP / Adzuna settings
cp .env.example .env

# 2. Install Python dependencies with uv
uv sync --extra dev

# 3. Inspect active configuration
uv run talent-scout info

# 4. Run the FastAPI backend
uv run talent-scout serve --reload
```

## Frontend Development

```bash
cd frontend
npm install
npm run dev
```

## API Budget Protection

By default, `.env.example` sets `ADZUNA_MOCK_MODE=true` so local development and automated tests spend **0 live Adzuna API calls**. When running against the live Adzuna API, the agent fetches `results_per_page=50`, packs title variants via `what_or`, enforces a per-run call cap, and caches responses on disk with a configurable TTL.
