"""Bull/Bear research debate (TradingAgents-style), deterministic by default.

Each side collects the analyst messages that support it, weighted by confidence. Per
round, a side states its strongest unused point and rebuts the opponent's strongest
point. The judge reports a strength score. The debate is a transparent *view* of the
analyst evidence: the Portfolio Manager does not add it as an extra channel (that would
double-count the same evidence), but a strong verdict against the proposed action is
surfaced as a risk.

In `live` mode each turn's wording can be produced by the LLM; numbers stay rule-based.
"""
from __future__ import annotations

from typing import List, Tuple

from ..errors import ProviderError
from ..pipeline.context import RequestContext
from ..schemas import AgentMessage, Debate, DebateTurn

SIGN = {"bullish": 1.0, "bearish": -1.0, "neutral": 0.0}


def _points(msgs: List[AgentMessage], side: float) -> List[Tuple[float, AgentMessage]]:
    pts = [(m.confidence, m) for m in msgs
           if m.status == "ok" and m.stance and SIGN[m.stance] == side and m.confidence > 0]
    return sorted(pts, key=lambda x: (-x[0], x[1].agent))


def _say(m: AgentMessage) -> str:
    ev = f" ({m.evidence[0]})" if m.evidence else ""
    return f"{m.agent} is {m.stance} at confidence {m.confidence:.2f}{ev}"


def _live_text(ctx: RequestContext, speaker: str, draft: str) -> str:
    if ctx.mode != "live":
        return draft
    try:
        res = ctx.provider.complete_json(
            f"You are the {speaker} researcher in a research-only stock debate as of "
            f"{ctx.as_of}. Rephrase the draft argument in <=60 words using only its facts. "
            'Reply as JSON {"text": str}.', draft,
            timeout_s=min(ctx.llm_timeout_s, ctx.remaining_s()))
        text = str(res.data.get("text", "")).strip()
        return text[:600] or draft
    except ProviderError as e:
        ctx.warnings.append(f"debate/{speaker}: LLM failed ({e.message}); rule text kept")
        return draft


def run_debate(ctx: RequestContext, rounds: int) -> Debate:
    msgs = [m for m in ctx.messages if m.layer == "analyst"]
    bull, bear = _points(msgs, 1.0), _points(msgs, -1.0)
    bs = sum(c for c, _ in bull)
    rs = sum(c for c, _ in bear)
    turns: List[DebateTurn] = []
    for r in range(1, rounds + 1):
        for speaker, mine, theirs in (("bull", bull, bear), ("bear", bear, bull)):
            if len(mine) >= r:
                point = mine[r - 1][1]
                text = f"Round {r}: {_say(point)}."
                cites = [point.agent]
            elif mine:
                point = mine[0][1]
                text = f"Round {r}: no new evidence; maintains that {_say(point)}."
                cites = [point.agent]
            else:
                text = f"Round {r}: no analyst supports the {speaker} case."
                cites = []
            if theirs:
                opp = theirs[0][1]
                text += (f" Rebuttal: {opp.agent}'s {opp.stance} view carries confidence "
                         f"{opp.confidence:.2f}" +
                         (f" and notes '{opp.uncertainty[:90]}'" if opp.uncertainty else "")
                         + ".")
            turns.append(DebateTurn(round=r, speaker=speaker,
                                    text=_live_text(ctx, speaker, text), cites=cites))
    score = (bs - rs) / (bs + rs) if (bs + rs) > 0 else 0.0
    verdict = "bullish" if score > 0.2 else ("bearish" if score < -0.2 else "neutral")
    neutral = [m.agent for m in msgs if m.stance == "neutral"]
    judge = (f"Bull strength {bs:.2f} vs bear strength {rs:.2f} -> score {score:+.2f} "
             f"({verdict}). Neutral analysts: {', '.join(neutral) or 'none'}. The debate "
             "summarises evidence for the Portfolio Manager; it is not an extra signal.")
    turns.append(DebateTurn(round=rounds, speaker="judge", text=judge,
                            cites=[m.agent for _, m in bull + bear]))
    return Debate(rounds=rounds, turns=turns, bull_strength=round(bs, 4),
                  bear_strength=round(rs, 4), score=round(score, 4), verdict=verdict)
