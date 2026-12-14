"""Vertex AI ChatVertexAI factory with structured-output fallbacks."""

from __future__ import annotations

from typing import TypeVar

from langchain_core.runnables import Runnable
from langchain_google_vertexai import ChatVertexAI
from pydantic import BaseModel

from talent_scout.config import get_settings

T = TypeVar("T", bound=BaseModel)


def is_vertex_configured() -> bool:
    """Return True when a GCP project is configured for live Vertex AI calls."""
    settings = get_settings()
    project = settings.google_cloud_project.strip()
    return bool(project and project != "your-gcp-project-id")


def get_primary_llm(temperature: float = 0.1) -> ChatVertexAI:
    """Primary Vertex AI Gemini model for clarity checks, planning, tool calls, and briefs."""
    settings = get_settings()
    return ChatVertexAI(
        model=settings.vertex_model,
        project=settings.google_cloud_project,
        location=settings.google_cloud_location,
        temperature=temperature,
        max_retries=2,
    )


def get_batch_llm(temperature: float = 0.0) -> ChatVertexAI:
    """Fast, low-cost Vertex AI Gemini model for parallel batch posting analysis."""
    settings = get_settings()
    return ChatVertexAI(
        model=settings.vertex_batch_model,
        project=settings.google_cloud_project,
        location=settings.google_cloud_location,
        temperature=temperature,
        max_retries=2,
    )


def get_fallback_llm(temperature: float = 0.0) -> ChatVertexAI:
    """Fallback Vertex AI model used when primary returns malformed structured output."""
    settings = get_settings()
    return ChatVertexAI(
        model=settings.vertex_fallback_model,
        project=settings.google_cloud_project,
        location=settings.google_cloud_location,
        temperature=temperature,
        max_retries=2,
    )


def get_structured_llm(
    schema: type[T],
    *,
    use_batch_model: bool = False,
    temperature: float = 0.1,
) -> Runnable:
    """Return a Vertex AI runnable enforcing Pydantic structured output with fallback."""
    primary = get_batch_llm(temperature) if use_batch_model else get_primary_llm(temperature)
    fallback = get_fallback_llm(temperature=0.0)
    return primary.with_structured_output(schema).with_fallbacks(
        [fallback.with_structured_output(schema)]
    )
