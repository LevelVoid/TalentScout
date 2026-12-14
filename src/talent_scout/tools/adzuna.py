"""Adzuna Jobs API v1 client with TTL caching, call-budget guards, and LangChain @tool."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path
from typing import Any

import httpx
from langchain_core.tools import tool
from pydantic import BaseModel, Field
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from talent_scout.config import get_settings
from talent_scout.models.schemas import JobPosting
from talent_scout.tools.fixtures import generate_mock_adzuna_response

logger = logging.getLogger(__name__)

ADZUNA_BASE_URL = "https://api.adzuna.com/v1/api/jobs"

SUPPORTED_COUNTRIES: dict[str, str] = {
    "us": "USD",
    "in": "INR",
    "gb": "GBP",
    "ca": "CAD",
    "au": "AUD",
    "de": "EUR",
    "fr": "EUR",
    "nl": "EUR",
    "it": "EUR",
    "at": "EUR",
    "es": "EUR",
    "be": "EUR",
    "ch": "CHF",
    "sg": "SGD",
    "nz": "NZD",
    "br": "BRL",
    "za": "ZAR",
    "pl": "PLN",
    "mx": "MXN",
    "ru": "RUB",
}

# In-memory cache layer (complements on-disk JSON cache for Cloud Run warm instances)
_MEMORY_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


class AdzunaRateLimitError(RuntimeError):
    """Raised when Adzuna returns HTTP 429 or transient 5xx errors."""


class AdzunaClientError(RuntimeError):
    """Raised on non-retryable Adzuna client/auth errors."""


class AdzunaSearchInput(BaseModel):
    """Input schema for the LangChain Adzuna jobs search tool."""

    country: str = Field(
        default="us",
        description="Adzuna lowercase 2-letter country code (e.g., us, in, gb, ca, au, de, sg).",
    )
    what: str = Field(
        ...,
        description="Primary job title or keywords (AND match). Keep concise, e.g. 'Data Analyst'.",
    )
    what_or: str | None = Field(
        default=None,
        description="Space-separated optional keywords (OR match) to pack title variants into 1 call.",
    )
    what_exclude: str | None = Field(
        default=None,
        description="Space-separated keywords to exclude (e.g., 'intern').",
    )
    title_only: str | None = Field(
        default=None,
        description="Optional keyword that must appear in the job title.",
    )
    where: str | None = Field(
        default=None,
        description="City, state, or region (e.g., 'Bangalore', 'Austin, Texas').",
    )
    distance: int | None = Field(
        default=None,
        ge=1,
        le=200,
        description="Search radius in kilometers around `where`.",
    )
    max_days_old: int | None = Field(
        default=30,
        ge=1,
        le=365,
        description="Maximum age of job postings in days.",
    )
    sort_by: str = Field(
        default="relevance",
        description="Sort order: 'relevance', 'date', or 'salary'.",
    )
    page: int = Field(default=1, ge=1, le=10, description="1-indexed results page.")
    full_time: bool = Field(default=False, description="Set True to restrict to full-time roles.")
    permanent: bool = Field(default=False, description="Set True to restrict to permanent roles.")


def normalize_country_code(country: str) -> str:
    """Normalize country code to a supported Adzuna lowercase 2-letter code."""
    code = country.strip().lower()
    aliases = {
        "uk": "gb",
        "usa": "us",
        "united states": "us",
        "india": "in",
        "united kingdom": "gb",
        "canada": "ca",
        "australia": "au",
        "germany": "de",
        "france": "fr",
        "singapore": "sg",
    }
    code = aliases.get(code, code)
    return code if code in SUPPORTED_COUNTRIES else "us"


def _cache_key(country: str, page: int, params: dict[str, Any]) -> str:
    stable = json.dumps({"country": country, "page": page, "params": params}, sort_keys=True)
    return hashlib.sha256(stable.encode("utf-8")).hexdigest()


def _read_cache(
    key: str,
    cache_dir: Path,
    ttl_seconds: int,
    *,
    allow_stale: bool = False,
) -> dict[str, Any] | None:
    now = time.time()
    mem = _MEMORY_CACHE.get(key)
    if mem and (allow_stale or (now - mem[0]) < ttl_seconds):
        return mem[1]

    path = cache_dir / f"{key}.json"
    if path.is_file():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            cached_at = float(payload.get("_cached_at", 0))
            if (allow_stale or (now - cached_at) < ttl_seconds) and "data" in payload:
                _MEMORY_CACHE[key] = (cached_at, payload["data"])
                return payload["data"]
        except (OSError, ValueError, TypeError):
            return None
    return None


def _write_cache(key: str, cache_dir: Path, data: dict[str, Any]) -> None:
    now = time.time()
    _MEMORY_CACHE[key] = (now, data)
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        path = cache_dir / f"{key}.json"
        path.write_text(
            json.dumps({"_cached_at": now, "data": data}, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        # Non-fatal on read-only filesystems; in-memory cache still works
        pass


def parse_adzuna_postings(raw_data: dict[str, Any], country: str) -> list[JobPosting]:
    """Convert raw Adzuna v1 `results` array into typed `JobPosting` objects."""
    currency = SUPPORTED_COUNTRIES.get(country, "USD")
    postings: list[JobPosting] = []
    for item in raw_data.get("results", []):
        if not isinstance(item, dict):
            continue
        raw_id = str(item.get("id", "")).strip()
        title = str(item.get("title", "")).strip()
        if not raw_id or not title:
            continue

        company_obj = item.get("company") or {}
        location_obj = item.get("location") or {}
        category_obj = item.get("category") or {}

        predicted_raw = item.get("salary_is_predicted", "0")
        is_predicted = str(predicted_raw).strip().lower() in {"1", "true", "yes"}

        postings.append(
            JobPosting(
                id=raw_id,
                title=title,
                company=str(company_obj.get("display_name") or "Unknown").strip(),
                location=str(location_obj.get("display_name") or "").strip(),
                location_area=list(location_obj.get("area") or []),
                description=str(item.get("description") or "").strip(),
                created=item.get("created"),
                salary_min=_to_float(item.get("salary_min")),
                salary_max=_to_float(item.get("salary_max")),
                salary_is_predicted=is_predicted,
                contract_time=item.get("contract_time"),
                contract_type=item.get("contract_type"),
                category=category_obj.get("label") or category_obj.get("tag"),
                redirect_url=item.get("redirect_url"),
                currency=currency,
            )
        )
    return postings


def _to_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        num = float(value)
        return num if num > 0 else None
    except (TypeError, ValueError):
        return None


@retry(
    retry=retry_if_exception_type((AdzunaRateLimitError, httpx.TimeoutException, httpx.TransportError)),
    wait=wait_exponential(multiplier=1, min=1, max=8),
    stop=stop_after_attempt(3),
    reraise=True,
)
def _http_get_adzuna(url: str, params: dict[str, Any]) -> dict[str, Any]:
    with httpx.Client(timeout=15.0) as client:
        resp = client.get(url, params=params, headers={"Accept": "application/json"})

    if resp.status_code == 429 or resp.status_code >= 500:
        raise AdzunaRateLimitError(f"Adzuna transient HTTP {resp.status_code}: {resp.text[:200]}")
    if resp.status_code >= 400:
        raise AdzunaClientError(f"Adzuna HTTP {resp.status_code}: {resp.text[:200]}")

    data = resp.json()
    if not isinstance(data, dict):
        raise AdzunaClientError("Unexpected non-object JSON returned by Adzuna API")
    return data


def fetch_adzuna_jobs(
    *,
    country: str,
    what: str,
    what_or: str | None = None,
    what_exclude: str | None = None,
    title_only: str | None = None,
    where: str | None = None,
    distance: int | None = None,
    max_days_old: int | None = 30,
    sort_by: str = "relevance",
    page: int = 1,
    full_time: bool = False,
    permanent: bool = False,
) -> dict[str, Any]:
    """Fetch postings from Adzuna v1 API (with mock mode, TTL cache, and retry handling).

    Returns a dictionary containing:
      - `postings`: list[JobPosting]
      - `total_count`: int | None
      - `source`: "mock" | "cache" | "live" | "error"
      - `live_call_made`: bool
      - `warning`: str | None
    """
    settings = get_settings()
    country_code = normalize_country_code(country)
    results_per_page = min(50, max(1, settings.adzuna_results_per_page))

    query_params: dict[str, Any] = {
        "results_per_page": results_per_page,
        "what": what,
        "sort_by": sort_by if sort_by in {"relevance", "date", "salary"} else "relevance",
    }
    if what_or:
        query_params["what_or"] = what_or
    if what_exclude:
        query_params["what_exclude"] = what_exclude
    if title_only:
        query_params["title_only"] = title_only
    if where:
        query_params["where"] = where
    if distance is not None:
        query_params["distance"] = distance
    if max_days_old is not None:
        query_params["max_days_old"] = max_days_old
    if full_time:
        query_params["full_time"] = 1
    if permanent:
        query_params["permanent"] = 1

    # 1. Mock mode (0 live API calls during dev & tests)
    if settings.adzuna_mock_mode:
        raw = generate_mock_adzuna_response(
            country=country_code,
            what=what,
            what_or=what_or,
            where=where,
            page=page,
            results_per_page=results_per_page,
            max_days_old=max_days_old,
            distance=distance,
        )
        return {
            "postings": parse_adzuna_postings(raw, country_code),
            "total_count": raw.get("count"),
            "source": "mock",
            "live_call_made": False,
            "warning": None,
        }

    # 2. Check TTL cache before spending a live Adzuna request
    ttl_seconds = settings.adzuna_cache_ttl_hours * 3600
    key = _cache_key(country_code, page, query_params)
    cached = _read_cache(key, settings.adzuna_cache_dir, ttl_seconds)
    if cached is not None:
        return {
            "postings": parse_adzuna_postings(cached, country_code),
            "total_count": cached.get("count"),
            "source": "cache",
            "live_call_made": False,
            "warning": None,
        }

    # 3. Validate credentials before making live HTTP call
    if not settings.adzuna_app_id or not settings.adzuna_app_key:
        logger.warning("Adzuna credentials missing while ADZUNA_MOCK_MODE=false; falling back to sample dataset.")
        raw = generate_mock_adzuna_response(
            country=country_code,
            what=what,
            what_or=what_or,
            where=where,
            page=page,
            results_per_page=results_per_page,
            max_days_old=max_days_old,
            distance=distance,
        )
        return {
            "postings": parse_adzuna_postings(raw, country_code),
            "total_count": raw.get("count"),
            "source": "fallback",
            "live_call_made": False,
            "warning": "Used reference market dataset because live job feed credentials are not active.",
        }

    url = f"{ADZUNA_BASE_URL}/{country_code}/search/{page}"
    http_params = {
        **query_params,
        "app_id": settings.adzuna_app_id,
        "app_key": settings.adzuna_app_key,
        "content-type": "application/json",
    }

    try:
        raw = _http_get_adzuna(url, http_params)
    except (AdzunaRateLimitError, AdzunaClientError, httpx.TimeoutException, httpx.TransportError, Exception) as exc:
        logger.warning("Adzuna live fetch failed (%s); attempting stale cache fallback.", exc)
        stale = _read_cache(key, settings.adzuna_cache_dir, ttl_seconds, allow_stale=True)
        if stale is not None:
            return {
                "postings": parse_adzuna_postings(stale, country_code),
                "total_count": stale.get("count"),
                "source": "stale_cache",
                "live_call_made": True,
                "warning": "Served recent cached job listings while the live job feed was temporarily busy.",
            }
        return {
            "postings": [],
            "total_count": None,
            "source": "fallback",
            "live_call_made": True,
            "warning": "Live job feed was temporarily unavailable for this query; brief reflects available coverage.",
        }

    _write_cache(key, settings.adzuna_cache_dir, raw)
    return {
        "postings": parse_adzuna_postings(raw, country_code),
        "total_count": raw.get("count"),
        "source": "live",
        "live_call_made": True,
        "warning": None,
    }


@tool("search_adzuna_jobs", args_schema=AdzunaSearchInput)
def search_adzuna_jobs(
    what: str,
    country: str = "us",
    what_or: str | None = None,
    what_exclude: str | None = None,
    title_only: str | None = None,
    where: str | None = None,
    distance: int | None = None,
    max_days_old: int | None = 30,
    sort_by: str = "relevance",
    page: int = 1,
    full_time: bool = False,
    permanent: bool = False,
) -> str:
    """Search real job postings from the Adzuna Jobs API v1.

    Packs up to 50 postings per call. Prefer combining title variants with `what_or`
    in a single call rather than making multiple separate calls.
    """
    result = fetch_adzuna_jobs(
        country=country,
        what=what,
        what_or=what_or,
        what_exclude=what_exclude,
        title_only=title_only,
        where=where,
        distance=distance,
        max_days_old=max_days_old,
        sort_by=sort_by,
        page=page,
        full_time=full_time,
        permanent=permanent,
    )
    payload = {
        "source": result["source"],
        "live_call_made": result["live_call_made"],
        "total_count": result["total_count"],
        "returned_count": len(result["postings"]),
        "warning": result["warning"],
        "postings": [p.model_dump() for p in result["postings"]],
    }
    return json.dumps(payload, ensure_ascii=False)
