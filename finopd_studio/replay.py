"""Replay a paper showcase as an AnalysisReport, without recomputing anything.

Only `kind == "decision_trace"` showcases are replayable. Values are copied from the
showcase JSON (which is transcribed from the paper). Fields the paper does not report
stay null/empty and are listed in `not_reported`.
"""
from __future__ import annotations

import datetime as dt
from typing import Callable, Dict, Optional

from . import API_VERSION
from .errors import ShowcaseNotFoundError
from .schemas import (AgentMessage, AnalysisReport, Decision, RegimeGate, ShowcaseRef,
                      Versions)


def build_replay_report(sc: Dict, rid: str, versions: Versions,
                        progress: Optional[Callable] = None) -> AnalysisReport:
    if sc.get("kind") != "decision_trace":
        raise ShowcaseNotFoundError(f"showcase '{sc.get('id')}' is aggregate-only and cannot "
                                    "be replayed as a decision", stage="showcase",
                                    details={"kind": sc.get("kind")})
    tr = sc["trace"]
    msgs = []
    for a in tr["agents"]:
        m = AgentMessage(agent=a["agent"], role="paper trace", layer=a["layer"],
                         stance=a.get("stance"), confidence=a.get("confidence") or 0.0,
                         summary=a.get("summary", ""), details=a.get("details", {}),
                         provider="paper", uncertainty="" if a.get("confidence") is not None
                         else "confidence not reported in the paper")
        msgs.append(m)
        if progress is not None:
            progress("agent_message", {"request_id": rid, "stage": "replay",
                                       "message": m.model_dump(mode="json")})
    score = float(tr["score"])
    adj = float(tr["risk_adjusted_score"])
    gate = RegimeGate(regime="not_reported", regime_group="not_reported",
                      kappa_plus=None, kappa_minus=None, nu_raw=score,
                      risk_multiplier=round(adj / score, 4) if score else 0.0, nu=adj,
                      abstained=tr["action"] == "hold",
                      abstention_reason="" if tr["action"] != "hold" else "paper: hold")
    decision = Decision(action=tr["action"], position_pct=float(tr["exposure_pct"]),
                        conviction=None, confidence=None,
                        rationale=msgs[-1].summary if msgs else "")
    return AnalysisReport(
        request_id=rid, api_version=API_VERSION, mode="replay", ticker="ANON",
        as_of_date=None, created_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        agents=msgs, regime=gate, decision=decision,
        risks=list(tr.get("disagreements", [])), versions=versions,
        warnings=list(sc.get("studio_notes", [])) + ([sc["paper_caveat"]]
                                                     if sc.get("paper_caveat") else []),
        showcase=ShowcaseRef(id=sc["id"], sources=sc["sources"]),
        not_reported=list(sc.get("not_reported", [])))
