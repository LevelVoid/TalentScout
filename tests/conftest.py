"""Ensure automated tests always run offline with 0 live Vertex AI or Adzuna calls."""

import pytest

from talent_scout.config import get_settings


@pytest.fixture(autouse=True)
def _force_offline_test_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADZUNA_MOCK_MODE", "true")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
