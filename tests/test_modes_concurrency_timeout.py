"""Live not-ready handling, cross-request isolation, and diagnosable timeouts."""
from __future__ import annotations

import asyncio
import datetime as dt
import time

from fastapi.testclient import TestClient

from finopd_studio.app import create_app
from finopd_studio.memory import Episode, EpisodeStore
from finopd_studio.schemas import AnalyzeRequest
from finopd_studio.service import StudioService

from .conftest import make_settings


# ------------------------------------------------------------------ live readiness
def test_live_not_ready_without_endpoint_but_replay_works(client):
    h = client.get("/healthz").json()
    assert h["modes"]["live"]["ready"] is False and h["modes"]["live"]["reasons"]
    r = client.post("/v1/analyze", json={"ticker": "SYNTH-TREND", "as_of_date": "2026-06-30",
                                         "mode": "live"})
    assert r.status_code == 503
    e = r.json()["error"]
    assert e["code"] == "mode_not_ready" and e["details"]["reasons"]
    ok = client.post("/v1/analyze", json={"mode": "replay",
                                          "options": {"showcase_id": "appendix-decision-trace"}})
    assert ok.status_code == 200


def test_live_not_ready_when_lora_weights_missing(tmp_path):
    svc = StudioService(make_settings(llm_base_url="http://127.0.0.1:9/v1", llm_model="finopd",
                                      lora_path=str(tmp_path / "missing_adapter")))
    c = TestClient(create_app(svc))
    live = c.get("/healthz").json()["modes"]["live"]
    assert live["ready"] is False
    assert any("adapter weights are missing" in x for x in live["reasons"])
    assert c.post("/v1/analyze", json={"mode": "replay", "options": {
        "showcase_id": "appendix-decision-trace"}}).status_code == 200


def test_live_with_unreachable_endpoint_degrades_with_warnings():
    """Endpoint configured but down: each LLM call fails fast, rule messages are kept."""
    svc = StudioService(make_settings(llm_base_url="http://127.0.0.1:9/v1", llm_model="finopd",
                                      llm_timeout_s=1.0))
    c = TestClient(create_app(svc))
    rep = c.post("/v1/analyze", json={"ticker": "SYNTH-TREND", "as_of_date": "2026-06-30",
                                      "mode": "live", "options": {"debate_rounds": 1}}).json()
    assert rep["mode"] == "live"
    assert any("LLM" in w for w in rep["warnings"])
    assert rep["versions"]["llm_provider"] == "openai_compat"


# ------------------------------------------------------------------ isolation
def test_episode_store_is_time_safe():
    s = EpisodeStore(as_of=dt.date(2026, 3, 31))
    assert not s.admit(Episode("A", dt.date(2026, 3, 25), dt.date(2026, 3, 31), "n", "buy", .1))
    assert not s.admit(Episode("A", dt.date(2026, 3, 25), dt.date(2026, 4, 2), "n", "buy", .1))
    assert s.admit(Episode("A", dt.date(2026, 3, 20), dt.date(2026, 3, 27), "n", "buy", .1))
    assert s.rejected_unmatured == 2
    assert all(h.episode.horizon_end < s.as_of for h in s.retrieve("A", "n", 5))


def test_concurrent_requests_do_not_leak_state(service):
    """Run many different requests concurrently; each must equal its sequential result."""
    reqs = [AnalyzeRequest(ticker=t, as_of_date=d, options={"memory_episodes": [{
                "asset": f"MARK{i}", "decision_date": "2024-01-02",
                "horizon_end": "2024-01-09", "net_return": 0.04}]})
            for i, (t, d) in enumerate([(t, d) for t in ("SYNTH-TREND", "SYNTH-CHOP",
                                                          "SYNTH-VOL", "SYNTH-DOWN")
                                        for d in ("2025-06-30", "2026-06-30")])]

    def key(rep):
        return (rep.ticker, str(rep.as_of_date), rep.decision.action, rep.regime.nu,
                tuple(h.episode_id for h in rep.memory.hits), rep.memory.admitted)

    sequential = [key(asyncio.run(service.analyze(r))) for r in reqs]

    async def all_at_once():
        return await asyncio.gather(*[service.analyze(r) for r in reqs * 2])

    reps = asyncio.run(all_at_once())
    assert [key(r) for r in reps] == sequential * 2
    assert len({r.request_id for r in reps}) == len(reps)
    for i, rep in enumerate(reps):
        own = f"MARK{i % len(reqs)}"
        assets = {h.asset for h in rep.memory.hits}
        assert not any(a.startswith("MARK") and a != own for a in assets), "memory leaked"


# ------------------------------------------------------------------ timeout
def test_timeout_is_diagnosable():
    def slow(ctx, stage):
        if stage == "regime":
            time.sleep(2.0)

    svc = StudioService(make_settings(), stage_hook=slow)
    c = TestClient(create_app(svc))
    t0 = time.monotonic()
    r = c.post("/v1/analyze", json={"ticker": "SYNTH-TREND", "as_of_date": "2026-06-30",
                                    "options": {"timeout_s": 0.8}})
    assert time.monotonic() - t0 < 5
    assert r.status_code == 504
    e = r.json()["error"]
    assert e["code"] == "analysis_timeout"
    assert e["stage"] == "regime"
    assert "data" in e["details"]["completed_stages"]
    assert e["details"]["timeout_s"] == 0.8 and e["request_id"]
