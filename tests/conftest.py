from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from finopd_studio.app import create_app  # noqa: E402
from finopd_studio.config import Settings  # noqa: E402
from finopd_studio.service import StudioService  # noqa: E402

TODAY = "2026-12-01"  # fixed clock so "future" is reproducible


def make_settings(**kw) -> Settings:
    base = dict(today_override=TODAY, llm_base_url="", llm_api_key="", llm_model="")
    base.update(kw)
    return Settings(**base)


@pytest.fixture(scope="session")
def service() -> StudioService:
    return StudioService(make_settings())


@pytest.fixture(scope="session")
def client(service) -> TestClient:
    return TestClient(create_app(service))
