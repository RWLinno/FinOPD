"""Optional LLM refinement of a rule-built agent message (live mode only).

The LLM sees only the agent's point-in-time evidence payload (never raw future data)
and must return the typed message fields. Anything malformed falls back to the rule
message, with a warning in the report. Numbers that drive the decision gate are clipped
to their valid ranges.
"""
from __future__ import annotations

import json
from typing import Any, Dict

from ..errors import ProviderError
from ..pipeline.context import RequestContext
from ..schemas import AgentMessage

SYSTEM = (
    "You are the {agent} in a research-only multi-agent financial analysis system "
    "({role}). Use ONLY the evidence given; it is point-in-time as of {as_of}. Do not use "
    "outside knowledge of prices after that date. Reply with one JSON object: "
    '{{"stance": "bullish|bearish|neutral", "confidence": 0..1, "summary": str, '
    '"evidence": [str], "uncertainty": str}}. This is not investment advice.'
)
STANCES = {"bullish", "bearish", "neutral"}


def refine(ctx: RequestContext, msg: AgentMessage, payload: Dict[str, Any]) -> AgentMessage:
    if ctx.mode != "live":
        return msg
    system = SYSTEM.format(agent=msg.agent, role=msg.role, as_of=ctx.as_of)
    user = json.dumps({"ticker": ctx.ticker, "as_of": str(ctx.as_of),
                       "rule_message": {"stance": msg.stance, "confidence": msg.confidence,
                                        "summary": msg.summary},
                       "evidence": payload}, default=str)[:6000]
    try:
        res = ctx.provider.complete_json(system, user,
                                         timeout_s=min(ctx.llm_timeout_s, ctx.remaining_s()))
    except ProviderError as e:
        ctx.warnings.append(f"{msg.agent}: LLM refinement failed ({e.message}); "
                            "rule message kept")
        return msg
    d = res.data
    stance = str(d.get("stance", "")).lower()
    try:
        conf = float(d.get("confidence"))
    except (TypeError, ValueError):
        conf = None
    if stance not in STANCES or conf is None:
        ctx.warnings.append(f"{msg.agent}: LLM reply failed schema check; rule message kept")
        return msg
    out = msg.model_copy(deep=True)
    out.stance = stance
    out.confidence = max(0.0, min(1.0, conf))
    out.summary = str(d.get("summary", out.summary))[:1000]
    ev = d.get("evidence")
    if isinstance(ev, list) and ev:
        out.evidence = [str(x)[:300] for x in ev[:8]]
    out.uncertainty = str(d.get("uncertainty", out.uncertainty))[:500]
    out.provider = f"{ctx.provider.name}:{res.model}"
    out.details = {**out.details, "rule_stance": msg.stance,
                   "rule_confidence": msg.confidence,
                   "adapter_sha256": res.adapter_sha256,
                   "llm_latency_ms": round(res.latency_ms, 2), "llm_usage": res.usage}
    return out
