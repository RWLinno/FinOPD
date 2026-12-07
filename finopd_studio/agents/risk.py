"""Risk team (layer "risk").

RiskController: unmodified FinOPD engine agent (volatility, ATR stops, drawdown,
R:R, veto via recommendation="avoid").
RiskReflection: FinCon-style conceptual verbal reinforcement, restricted to what is
knowable at as_of: it reads only *matured* episodes retrieved for this request, finds
past losing proposals in the same regime, and turns them into a verbal lesson plus a
bounded exposure multiplier. It never updates weights (no online training).
"""
from __future__ import annotations

from ..pipeline.context import RequestContext
from ..schemas import AgentMessage
from ..vendor.finvl.agents.risk_controller import RiskControllerAgent
from .base import StudioAgent
from .vendored import run_engine_agent

RISK_MULT = {"low": 1.0, "moderate": 0.8, "high": 0.5, "extreme": 0.2}  # engine DecisionPM


class RiskController(StudioAgent):
    name, role, layer = "RiskController", "volatility, drawdown and sizing limits", "risk"
    inspired_by = "FinOPD RiskController; TradingAgents risk team"

    def run(self, ctx: RequestContext) -> AgentMessage:
        out, _ = run_engine_agent(ctx, RiskControllerAgent({}))
        r = out.result
        ctx.state["risk"] = r
        return self.msg(
            stance=None, confidence=round(out.confidence, 4),
            summary=out.reasoning_trace or "",
            evidence=[f"risk level {r.get('risk_level')}",
                      f"annualised vol {r.get('volatility_ann', 0):.1%}",
                      f"stop {r.get('stop_loss', 0):.2f} / target {r.get('take_profit', 0):.2f}",
                      f"recommendation {r.get('recommendation')}"] +
                     [f"factor: {x}" for x in r.get("risk_factors", [])],
            uncertainty="Single-asset view; no portfolio concentration data.",
            details={k: r.get(k) for k in ("risk_level", "recommendation", "stop_loss",
                                           "take_profit", "risk_reward_ratio",
                                           "volatility_ann", "atr_14")})


class RiskReflection(StudioAgent):
    name, role, layer = "RiskReflection", "verbal risk reflection over matured outcomes", "risk"
    inspired_by = "FinCon conceptual verbal reinforcement (time-safe variant)"

    def run(self, ctx: RequestContext) -> AgentMessage:
        hits = ctx.state.get("memory_hits", [])
        regime = ctx.state["regime"].regime
        losers = [h for h in hits if h.episode.action == "buy" and h.episode.net_return < 0]
        winners = [h for h in hits if h.episode.action == "buy" and h.episode.net_return > 0]
        same = [h for h in losers if h.episode.regime == regime]
        mult = 1.0
        lessons = []
        if len(same) >= 2 and len(same) > len(winners):
            mult = 0.8
            lessons.append(f"{len(same)} matured buy proposals in '{regime}' regimes lost "
                           f"money after costs; trim exposure.")
        elif losers:
            lessons.append(f"{len(losers)} matured losing buy(s) retrieved; no regime-specific "
                           "pattern, exposure unchanged.")
        else:
            lessons.append("No matured losing proposals among retrieved episodes.")
        ctx.state["reflection_mult"] = mult
        return self.msg(
            stance=None, confidence=0.5 if hits else 0.0,
            summary=" ".join(lessons), evidence=[
                f"{h.episode.decision_date} {h.episode.action} {h.episode.net_return:+.2%} "
                f"[{h.episode.regime}]" for h in losers[:4]],
            uncertainty="Reflection only reads outcomes whose horizon closed before as_of.",
            details={"exposure_multiplier": mult, "n_losers": len(losers),
                     "n_winners": len(winners)})
