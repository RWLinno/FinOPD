"""Portfolio Manager (layer "manager"): Regime-Aware Selective Execution.

Implements the paper's aggregation and abstention (Sec. "Regime-Aware Selective
Execution"):

    nu_t = chi_t * sum_l a[rho, l] c_l s_l / sum_l a[rho, l] c_l        (RASW)
    action = BUY if nu > kappa+(rho); SELL if nu < kappa-(rho); else HOLD (EGA)

with (kappa+, kappa-) = (0.15, -0.25) in trending/volatile regimes and (0.60, -0.70)
otherwise. chi_t is the RiskController multiplier. The regime weights a[rho, l] are not
published in the paper; the values below are Studio defaults, versioned in POLICY_ID.

Post-gate overrides (both described in the paper, both reported in `overrides`):
* risk veto: RiskController recommendation == "avoid" -> HOLD
* trend-break exit: close < SMA50 and 20d return < -3% -> SELL (flat, long-only)
"""
from __future__ import annotations

from typing import Dict, List, Tuple

from ..pipeline.context import RequestContext
from ..schemas import AgentMessage, Channel, Decision, RegimeGate
from .analysts import trend_channel
from .base import StudioAgent
from .risk import RISK_MULT

POLICY_ID = "finopd-studio-rasw-ega-v1"
SIGN = {"bullish": 1.0, "bearish": -1.0, "neutral": 0.0}

# a[rho, l]: regime-adaptive channel weights.
WEIGHTS: Dict[str, Dict[str, float]] = {
    "volatile": {"chart": 0.3, "pattern": 0.2, "event": 0.5, "factors": 0.7, "trend": 0.3,
                 "memory": 0.4},
    "trending": {"chart": 0.3, "pattern": 0.2, "event": 0.5, "factors": 0.3, "trend": 0.7,
                 "memory": 0.4},
    "default": {"chart": 0.3, "pattern": 0.2, "event": 0.5, "factors": 0.5, "trend": 0.5,
                "memory": 0.4},
}
CONVICTION_W = {"high": 1.0, "moderate": 0.85, "low": 0.6}
RISK_SIZE = {"low": 1.0, "moderate": 1.0, "high": 0.7, "extreme": 0.4}


class PortfolioManager(StudioAgent):
    name, role, layer = "PortfolioManager", "regime-gated fusion and abstention", "manager"
    inspired_by = "FinOPD DecisionPM + RASW/EGA; FinCon manager; TradingAgents trader"

    def channels(self, ctx: RequestContext) -> List[Tuple[str, float, float]]:
        by = {m.agent: m for m in ctx.messages}
        out = []
        for ch, agent in (("chart", "ChartAnalyst"), ("pattern", "PatternReasoner"),
                          ("event", "EventAnalyst"), ("factors", "FactorAnalyst"),
                          ("memory", "MemoryAnalyst")):
            m = by.get(agent)
            if m is None or m.status != "ok":
                continue
            if ch == "factors":
                s = float(ctx.state.get("factor_consensus", 0.0))
            elif ch == "memory":
                s = float(ctx.state.get("memory_prior", 0.0))
            else:
                s = SIGN.get(m.stance or "neutral", 0.0)
            out.append((ch, max(-1.0, min(1.0, s)), float(m.confidence)))
        out.append(("trend", trend_channel(ctx.df["close"].to_numpy(float)), 1.0))
        return out

    def run(self, ctx: RequestContext) -> AgentMessage:
        rv = ctx.state["regime"]
        risk = ctx.state.get("risk", {})
        level = risk.get("risk_level", "moderate")
        chi = RISK_MULT.get(level, 0.5)
        w = WEIGHTS.get(rv.regime, WEIGHTS["default"])
        chans = self.channels(ctx)
        num = sum(w[n] * c * s for n, s, c in chans)
        den = sum(w[n] * c for n, s, c in chans)
        nu_raw = num / den if den > 0 else 0.0
        nu = chi * nu_raw
        if nu > rv.kappa_plus:
            action = "buy"
        elif nu < rv.kappa_minus:
            action = "sell"
        else:
            action = "hold"
        abstained = action == "hold"
        reason = (f"nu={nu:+.3f} inside dead zone [{rv.kappa_minus:+.2f}, {rv.kappa_plus:+.2f}] "
                  f"for {rv.group}" if abstained else "")
        overrides: List[str] = []
        close = ctx.df["close"].to_numpy(float)
        if risk.get("recommendation") == "avoid" and action != "hold":
            overrides.append(f"risk veto: {action} -> hold (RiskController recommends avoid)")
            action, abstained = "hold", True
            reason = "risk veto"
        if len(close) >= 50:
            sma50 = close[-50:].mean()
            r20 = close[-1] / close[-20] - 1
            if close[-1] < sma50 and r20 < -0.03 and action != "sell":
                overrides.append(f"trend-break exit: {action} -> sell (close<SMA50, "
                                 f"20d return {r20:+.1%})")
                action, abstained, reason = "sell", False, ""
        a = abs(nu)
        conviction = "high" if a > 0.6 else ("moderate" if a > 0.3 else "low")
        conf = round(min(a * 0.8 + 0.1, 0.95) if a > 0.05 else 0.1, 4)
        pos = 0.0
        if action == "buy":
            pos = CONVICTION_W[conviction] * RISK_SIZE.get(level, 0.7)
            pos *= float(ctx.state.get("reflection_mult", 1.0))
        gate = RegimeGate(
            regime=rv.regime, regime_group=rv.group, trend_strength=rv.ret20,
            volatility_percentile=None, kappa_plus=rv.kappa_plus, kappa_minus=rv.kappa_minus,
            nu_raw=round(nu_raw, 6), risk_multiplier=chi, nu=round(nu, 6),
            abstained=abstained, abstention_reason=reason, overrides=overrides,
            channels=[Channel(name=n, direction=round(s, 6), confidence=round(c, 6),
                              weight=w[n]) for n, s, c in chans])
        rationale = (f"Regime {rv.regime} ({rv.group}); RASW score {nu_raw:+.3f} x risk "
                     f"multiplier {chi:.2f} ({level}) = {nu:+.3f}; EGA thresholds "
                     f"[{rv.kappa_minus:+.2f}, {rv.kappa_plus:+.2f}] -> {action.upper()}" +
                     (f"; overrides: {'; '.join(overrides)}" if overrides else ""))
        decision = Decision(action=action, position_pct=round(min(max(pos, 0.0), 1.0), 4),
                            conviction=conviction, confidence=conf,
                            stop_loss=risk.get("stop_loss"), take_profit=risk.get("take_profit"),
                            rationale=rationale)
        ctx.state["gate"] = gate
        ctx.state["decision"] = decision
        stance = "bullish" if nu > 0.15 else ("bearish" if nu < -0.15 else "neutral")
        return self.msg(stance=stance, confidence=conf, summary=rationale,
                        evidence=[f"{c.name}: dir {c.direction:+.2f} x conf {c.confidence:.2f}"
                                  f" x w {c.weight:.2f}" for c in gate.channels],
                        uncertainty="Regime weights a[rho,l] and regime cut points are Studio "
                                    "defaults; the paper fixes only the EGA thresholds.",
                        details={"policy": POLICY_ID, "action": action,
                                 "position_pct": decision.position_pct})
