"""FastAPI server exposing the Talent Market Scout Agent and serving the built frontend."""

from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from talent_scout import __version__
from talent_scout.config import get_settings

app = FastAPI(
    title="Talent Market Scout Agent",
    description="Human-in-the-loop talent market intelligence powered by LangGraph, Vertex AI, and Adzuna.",
    version=__version__,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    """Health endpoint for Cloud Run readiness and local checks."""
    settings = get_settings()
    return {
        "status": "ok",
        "version": __version__,
        "mock_mode": settings.adzuna_mock_mode,
        "vertex_model": settings.vertex_model,
    }


# Serve built React frontend in production (Cloud Run single-container deployment)
_FRONTEND_DIST = Path(__file__).resolve().parents[3] / "frontend" / "dist"
if _FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="frontend")
