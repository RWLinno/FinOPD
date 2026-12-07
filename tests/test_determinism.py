"""Deterministic public-basic policy, independent of private research fixtures."""
def test_repeated_runs_identical(client):
    req = {"ticker": "SYNTH-VOL", "as_of_date": "2025-06-30"}
    a = client.post("/v1/analyze", json=req).json()
    b = client.post("/v1/analyze", json=req).json()
    for k in ("request_id", "created_at", "timings_ms"):
        a.pop(k), b.pop(k)
    for m in a["agents"] + b["agents"]:
        m.pop("latency_ms")
    assert a == b
