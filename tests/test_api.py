"""API contract: health, showcases, replay, report schema, SSE stream."""
from __future__ import annotations

import json

from finopd_studio.schemas import AnalysisReport

REQ = {"ticker": "SYNTH-TREND", "as_of_date": "2026-06-30", "mode": "offline"}


def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    h = r.json()
    assert h["status"] == "ok" and h["api_version"] == "v1"
    assert h["modes"]["replay"]["ready"] and h["modes"]["offline"]["ready"]
    assert h["factor_manifest"]["records"] == 6
    assert h["factor_manifest"]["n_abs_ir_ge_1"] == 6  # equal basic weights; not measured IR
    assert "X-Request-ID" in r.headers


def test_showcases_list_and_get(client):
    items = client.get("/v1/showcases").json()
    ids = {i["id"] for i in items}
    assert "appendix-decision-trace" in ids
    for i in items:
        assert i["sources"], f"{i['id']} has no paper source reference"
        full = client.get(f"/v1/showcases/{i['id']}").json()
        assert full["id"] == i["id"]
    assert client.get("/v1/showcases/nope").json()["error"]["code"] == "showcase_not_found"


def test_replay_matches_paper_appendix(client):
    r = client.post("/v1/analyze", json={"mode": "replay",
                                         "options": {"showcase_id": "appendix-decision-trace"}})
    assert r.status_code == 200
    rep = r.json()
    assert rep["decision"]["action"] == "sell"
    assert rep["decision"]["position_pct"] == 0.126
    assert rep["regime"]["nu_raw"] == -0.384 and rep["regime"]["nu"] == -0.307
    assert rep["regime"]["regime_group"] == "not_reported"
    assert "regime" in rep["not_reported"]
    assert rep["disclaimers"]


def test_aggregate_showcase_not_replayable(client):
    r = client.post("/v1/analyze", json={"mode": "replay",
                                         "options": {"showcase_id": "agent-trace-1000-days"}})
    assert r.status_code == 404


def test_offline_report_has_full_contract(client):
    r = client.post("/v1/analyze", json=REQ)
    assert r.status_code == 200, r.text
    rep = AnalysisReport.model_validate(r.json())
    agents = [m.agent for m in rep.agents]
    for a in ("DataGuard", "ChartAnalyst", "PatternReasoner", "EventAnalyst", "FactorAnalyst",
              "MemoryAnalyst", "RiskController", "RiskReflection", "PortfolioManager"):
        assert a in agents
    assert rep.debate and any(t.speaker == "judge" for t in rep.debate.turns)
    assert rep.factor_evidence.manifest_records == 6 and rep.factor_evidence.frozen
    assert rep.memory.isolated_per_request
    assert rep.regime.kappa_plus is not None
    assert rep.versions.llm_provider == "rule"
    assert rep.request_id == r.headers["X-Request-ID"]
    assert any("not investment advice" in d for d in rep.disclaimers)


def test_ega_gate_is_consistent_with_reported_channels(client):
    """Recompute RASW + EGA from the reported channels (paper Eqs. rasw/selective_execution)."""
    rep = client.post("/v1/analyze", json=REQ).json()
    g = rep["regime"]
    num = sum(c["weight"] * c["confidence"] * c["direction"] for c in g["channels"])
    den = sum(c["weight"] * c["confidence"] for c in g["channels"])
    nu = g["risk_multiplier"] * num / den
    assert abs(nu - g["nu"]) < 1e-5
    gated = "buy" if nu > g["kappa_plus"] else ("sell" if nu < g["kappa_minus"] else "hold")
    if not g["overrides"]:
        assert rep["decision"]["action"] == gated
    assert g["abstained"] == (rep["decision"]["action"] == "hold")


def test_validation_errors(client):
    assert client.post("/v1/analyze", json={"ticker": "bad ticker!", "as_of_date": "2026-01-02"}
                       ).json()["error"]["code"] == "invalid_request"
    assert client.post("/v1/analyze", json={"ticker": "X", "mode": "offline"}).status_code == 422
    r = client.post("/v1/analyze", json={"ticker": "NOPE", "as_of_date": "2026-01-02"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "data_not_found"


def test_sse_stream_emits_agent_progress_then_report(client):
    with client.stream("POST", "/v1/analyze/stream", json=REQ) as r:
        assert r.status_code == 200
        body = "".join(r.iter_text())
    events = [blk.split("\n")[0].removeprefix("event: ")
              for blk in body.strip().split("\n\n")]
    assert events[0] == "accepted" and events[-1] == "report"
    assert events.count("agent_message") >= 9
    assert "debate" in events and "stage_done" in events
    last = body.strip().split("\n\n")[-1]
    rep = json.loads(last.split("data: ", 1)[1])
    assert rep["decision"]["action"] in ("buy", "sell", "hold")
