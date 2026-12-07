"""Analyst team (layer "analyst"/"research").

| Agent            | Source of logic                          | Mainstream analogue          |
|------------------|------------------------------------------|------------------------------|
| ChartAnalyst     | FinOPD engine (rule geometry; VLM hook)  | FinAgent market intelligence |
| PatternReasoner  | FinOPD engine (pattern base rates)       | FinAgent / TradingAgents     |
| EventAnalyst     | FinOPD engine, point-in-time events only | TradingAgents news analyst   |
| FactorAnalyst    | Frozen server-side factor provider        | AlphaAgent / R&D-Agent(Q)    |
| MemoryAnalyst    | Time-safe layered episodic memory        | FinMem layered memory        |
"""
from __future__ import annotations

import numpy as np

from ..memory import Episode, bootstrap_episodes
from ..pipeline.context import RequestContext
from ..pipeline.factors import FactorEngine, stance
from ..schemas import AgentMessage
from ..vendor.finvl.agents.chart_analyst import ChartAnalystAgent
from ..vendor.finvl.agents.event_analyst import EventAnalystAgent
from ..vendor.finvl.agents.pattern_reasoner import PatternReasonerAgent
from .base import StudioAgent
from .llm_refine import refine
from .vendored import run_engine_agent


class ChartAnalyst(StudioAgent):
    name, role, layer = "ChartAnalyst", "chart geometry and regime perception", "analyst"
    inspired_by = "FinOPD visual-geometric encoder; FinAgent multimodal intelligence"

    def run(self, ctx: RequestContext) -> AgentMessage:
        out, _ = run_engine_agent(ctx, ChartAnalystAgent({"use_vlm": False}))
        r = out.result
        geo = ctx.shared.read("chart_geometry")
        sr = []
        if geo is not None:
            for lvl in sorted(geo.support_resistance, key=lambda x: -x.strength)[:4]:
                sr.append(f"{lvl.level_type} {lvl.price:.2f} (touches={lvl.touch_count})")
        msg = self.msg(
            stance=r.get("bias", "neutral"), confidence=round(out.confidence, 4),
            summary=out.reasoning_trace or "",
            evidence=[f"geometry: {r.get('geometry_summary', '')}"] + sr,
            uncertainty="Rule-based geometry extraction; the trained Qwen2.5-VL encoder is "
                        "not bundled (VLM hook available).",
            details={k: r[k] for k in ("trendlines", "sr_levels", "patterns",
                                        "formations", "regime") if k in r})
        return refine(ctx, msg, {"geometry": r, "levels": sr})


class PatternReasoner(StudioAgent):
    name, role, layer = "PatternReasoner", "pattern base-rate reasoning", "analyst"
    inspired_by = "FinOPD PatternReasoner"

    def run(self, ctx: RequestContext) -> AgentMessage:
        out, _ = run_engine_agent(ctx, PatternReasonerAgent({}))
        r = out.result
        conf_ = r.get("confirming_signals", [])
        contra = r.get("contradicting_signals", [])
        msg = self.msg(
            stance=r.get("overall_pattern_bias", "neutral"),
            confidence=round(out.confidence, 4),
            summary=f"{len(r.get('pattern_assessments', []))} patterns, bias score "
                    f"{r.get('bias_score', 0.0):+.2f}",
            evidence=[f"confirming: {sorted(set(conf_))[:6]}",
                      f"contradicting: {sorted(set(contra))[:6]}"],
            uncertainty="Base rates are textbook priors, not fitted to this asset.",
            details={"bias_score": r.get("bias_score", 0.0),
                     "n_patterns": len(r.get("pattern_assessments", []))})
        return refine(ctx, msg, {"bias_score": r.get("bias_score"),
                                 "confirming": conf_[:10], "contradicting": contra[:10]})


class EventAnalyst(StudioAgent):
    name, role, layer = "EventAnalyst", "point-in-time news / filings context", "analyst"
    inspired_by = "TradingAgents news & sentiment analysts"

    def run(self, ctx: RequestContext) -> AgentMessage:
        known = [e for e in ctx.events if e.date <= ctx.as_of]
        dropped = len(ctx.events) - len(known)
        if dropped:
            ctx.warnings.append(f"EventAnalyst: dropped {dropped} event(s) dated after as_of")
        events = [{"event_type": e.event_type, "headline": e.headline,
                   "sentiment": e.sentiment, "relevance": e.relevance} for e in known]
        agent = EventAnalystAgent({"stub": not events})
        out, _ = run_engine_agent(ctx, agent, {"events": events})
        r = out.result
        msg = self.msg(
            stance=r.get("event_bias", "neutral"), confidence=round(out.confidence, 4),
            summary=out.reasoning_trace or "",
            evidence=r.get("event_summaries", [])[:8],
            uncertainty="No news feed is bundled; only client-supplied events dated on or "
                        "before as_of are used." if not events else "",
            details={"events_used": len(events), "events_dropped_after_cutoff": dropped})
        return refine(ctx, msg, {"events": events[:20]}) if events else msg


class FactorAnalyst(StudioAgent):
    name, role, layer = "FactorAnalyst", "frozen alpha-factor library evidence", "analyst"
    inspired_by = "AlphaAgent / R&D-Agent(Q) factor research; FinOPD frozen manifest"

    def __init__(self, engine: FactorEngine):
        self.engine = engine

    def run(self, ctx: RequestContext) -> AgentMessage:
        ctx.frame.assert_safe()
        hits = self.engine.evaluate(ctx.df)
        routed = FactorEngine.route(hits, ctx.options.factor_top_k)
        cons = FactorEngine.consensus(routed)
        ctx.state["factor_hits"] = hits
        ctx.state["factor_routed"] = routed
        ctx.state["factor_consensus"] = cons
        conf = round(min(0.9, 0.3 + 0.6 * abs(cons)), 4) if routed else 0.0
        m = self.engine.manifest
        msg = self.msg(
            stance=stance(cons), confidence=conf,
            summary=f"{len(hits)}/{len(m.records)} frozen factors evaluable; top-"
                    f"{len(routed)} routed; weighted consensus {cons:+.3f}",
            evidence=[f"{m.public_name(h.record)} z={h.z:+.2f} (weight {h.record.ir:.2f})"
                      for h in routed[:6]],
            uncertainty="Routing uses fixed weights times |z|. Public basic factors have equal "
                        "weights, not measured information ratios. This is an engineering baseline.",
            details={"manifest_sha256": m.sha256, "routed": len(routed)})
        return msg


class MemoryAnalyst(StudioAgent):
    name, role, layer = "MemoryAnalyst", "time-safe episodic memory retrieval", "analyst"
    inspired_by = "FinMem layered memory + FinOPD time-safe admission"

    def run(self, ctx: RequestContext) -> AgentMessage:
        o = ctx.options
        store = ctx.episodes
        if o.bootstrap_memory:
            for ep in bootstrap_episodes(ctx.df, ctx.ticker, horizon=o.memory_horizon_days):
                store.admit(ep)
        for e in o.memory_episodes:
            store.admit(Episode(asset=e.asset.upper(), decision_date=e.decision_date,
                                horizon_end=e.horizon_end, regime=e.regime, action=e.action,
                                net_return=e.net_return, origin="client", note=e.note))
        regime = ctx.state["regime"].regime
        hits = store.retrieve(ctx.ticker, regime, o.memory_top_k)
        prior = store.prior(hits)
        ctx.state["memory_hits"] = hits
        ctx.state["memory_prior"] = prior
        assert all(h.episode.horizon_end < ctx.as_of for h in hits)
        layers = {k: sum(1 for h in hits if h.layer == k) for k in ("short", "mid", "long")}
        conf = round(min(0.6, 0.1 * len(hits)) * min(1.0, abs(prior) + 0.3), 4) if hits else 0.0
        return self.msg(
            stance=stance(prior, 0.1), confidence=conf,
            summary=f"{len(store.episodes)} matured episodes admitted, "
                    f"{store.rejected_unmatured} rejected as unmatured; {len(hits)} retrieved "
                    f"(regime={regime}); outcome prior {prior:+.3f}",
            evidence=[f"{h.episode.decision_date}->{h.episode.horizon_end} {h.episode.action} "
                      f"net {h.episode.net_return:+.3%} [{h.layer}]" for h in hits],
            uncertainty="Bootstrap episodes come from a momentum proxy on this request's own "
                        "history, not from the trained policy's OPD rounds.",
            details={"layers": layers, "prior": prior})


def trend_channel(close: np.ndarray) -> float:
    """Medium-term trend evidence, same formula as the FinOPD engine DecisionPM."""
    if len(close) < 20:
        return 0.0
    cur, sma20 = close[-1], close[-20:].mean()
    r20 = (cur - close[-20]) / (close[-20] + 1e-8)
    r5 = (cur - close[-5]) / (close[-5] + 1e-8)
    pv = (cur - sma20) / (sma20 + 1e-8)
    v = (0.4 * np.sign(pv) * min(abs(pv) * 5, 1) + 0.4 * np.sign(r20) * min(abs(r20) * 5, 1)
         + 0.2 * np.sign(r5) * min(abs(r5) * 10, 1))
    return float(np.clip(v, -1, 1))
