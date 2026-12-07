"""Future-data requests are rejected; post-cutoff rows / events / episodes never reach agents."""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from finopd_studio.app import create_app
from finopd_studio.data import CutoffGuard
from finopd_studio.data.providers import CompositeProvider, ProviderInfo
from finopd_studio.errors import FutureCutoffError, LookAheadViolation
from finopd_studio.data.guard import PointInTimeFrame
from finopd_studio.service import StudioService
from finopd_studio.vendor.finvl.agents.base import BaseFinAgent

from .conftest import make_settings

CUTOFF = dt.date(2026, 3, 31)


def test_future_as_of_rejected(client):
    r = client.post("/v1/analyze", json={"ticker": "SYNTH-TREND", "as_of_date": "2026-12-02"})
    assert r.status_code == 422
    e = r.json()["error"]
    assert e["code"] == "future_cutoff" and e["stage"] == "cutoff_guard"


def test_future_rejected_in_stream(client):
    with client.stream("POST", "/v1/analyze/stream",
                       json={"ticker": "SYNTH-TREND", "as_of_date": "2027-01-04"}) as r:
        body = "".join(r.iter_text())
    assert "event: error" in body and "future_cutoff" in body


def test_guard_truncates_and_detects():
    idx = pd.bdate_range("2025-01-01", "2026-06-30")
    df = pd.DataFrame({c: np.linspace(100, 120, len(idx)) for c in
                       ("open", "high", "low", "close", "volume")}, index=idx)
    g = CutoffGuard(today=dt.date(2026, 12, 1))
    f = g.apply(df, CUTOFF, lookback=250)
    assert f.df.index.max().date() <= CUTOFF
    assert f.rows_dropped_after_cutoff == int((idx > pd.Timestamp(CUTOFF)).sum())
    with pytest.raises(FutureCutoffError):
        g.apply(df, dt.date(2027, 1, 1), lookback=250)
    bad = PointInTimeFrame(df=df, cutoff=CUTOFF, rows_dropped_after_cutoff=0)
    with pytest.raises(LookAheadViolation):
        bad.assert_safe()


class LeakyProvider:
    """Returns rows up to 2026-11-30 regardless of the requested end date, and marks them."""
    name = "leaky"

    def available(self):
        return True, "test"

    def load(self, ticker, end):
        idx = pd.bdate_range("2024-01-01", "2026-11-30")
        rng = np.random.default_rng(1)
        close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(idx))))
        df = pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99,
                           "close": close, "volume": 1e6}, index=idx)
        df.loc[df.index > pd.Timestamp(CUTOFF), "close"] = 1e9  # poison
        return df, ProviderInfo("leaky", "test", True, "test")

    def universe(self):
        return []


def test_post_cutoff_rows_never_reach_agents(monkeypatch):
    seen = []
    orig = BaseFinAgent.write_to_memory

    import finopd_studio.agents.vendored as vend
    real = vend.run_engine_agent

    def spy(ctx, agent, extra=None):
        seen.append((agent.name, ctx.df.index.max().date(), float(ctx.df["close"].max())))
        return real(ctx, agent, extra)

    monkeypatch.setattr(vend, "run_engine_agent", spy)
    import finopd_studio.agents.analysts as an
    import finopd_studio.agents.risk as rk
    monkeypatch.setattr(an, "run_engine_agent", spy)
    monkeypatch.setattr(rk, "run_engine_agent", spy)
    import finopd_studio.pipeline.factors as fx
    real_eval = fx.FactorEngine.evaluate

    def eval_spy(self, df):
        seen.append(("FactorEngine", df.index.max().date(), float(df["close"].max())))
        return real_eval(self, df)

    monkeypatch.setattr(fx.FactorEngine, "evaluate", eval_spy)

    svc = StudioService(make_settings(), provider=CompositeProvider([LeakyProvider()]))
    c = TestClient(create_app(svc))
    rep = c.post("/v1/analyze", json={"ticker": "ANY", "as_of_date": str(CUTOFF),
                                      "options": {
                                          "events": [{"date": "2026-04-15", "headline": "future",
                                                      "sentiment": 1.0}],
                                          "memory_episodes": [{
                                              "asset": "ANY", "decision_date": "2026-03-20",
                                              "horizon_end": "2026-04-10", "net_return": 0.5}]}}
                 ).json()
    assert {s[0] for s in seen} >= {"ChartAnalyst", "PatternReasoner", "RiskController",
                                    "FactorEngine"}
    for name, maxd, maxc in seen:
        assert maxd <= CUTOFF, name
        assert maxc < 1e8, f"{name} saw a poisoned post-cutoff row"
    assert rep["data"]["rows_dropped_after_cutoff"] > 0
    assert rep["data"]["last_date"] <= str(CUTOFF)
    # Future event dropped, unmatured client episode rejected, hits all matured.
    ev = next(m for m in rep["agents"] if m["agent"] == "EventAnalyst")
    assert ev["details"]["events_dropped_after_cutoff"] == 1
    assert rep["memory"]["rejected_unmatured"] >= 1
    assert all(h["horizon_end"] < str(CUTOFF) for h in rep["memory"]["hits"])
    assert rep["memory"]["all_hits_matured_before_as_of"]
    del orig
