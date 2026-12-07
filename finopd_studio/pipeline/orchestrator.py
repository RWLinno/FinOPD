"""Synchronous decision pipeline for one request.

Stage order (each stage is a checkpoint for the deadline and a progress event):

  data       CutoffGuard result (already applied before the context was built)
  regime     regime classification + EGA thresholds
  analysts   ChartAnalyst, PatternReasoner, EventAnalyst, FactorAnalyst, MemoryAnalyst
  debate     Bull/Bear researchers + judge
  risk       RiskController, RiskReflection
  manager    PortfolioManager (RASW + EGA + overrides)

The function is pure with respect to module state: all mutable state lives in `ctx`.
"""
from __future__ import annotations

import time
from typing import Callable

from ..agents import (ChartAnalyst, EventAnalyst, FactorAnalyst, MemoryAnalyst,
                      PatternReasoner, PortfolioManager, RiskController, RiskReflection,
                      run_debate)
from ..schemas import AgentMessage
from .context import RequestContext
from .factors import FactorEngine, Manifest
from .regime import classify

STAGES = ("data", "regime", "analysts", "debate", "risk", "manager")


def run_pipeline(ctx: RequestContext, manifest: Manifest,
                 stage_hook: Callable[[RequestContext, str], None] | None = None):
    def stage(name: str):
        ctx.enter(name)
        if stage_hook is not None:  # test seam (e.g. inject latency)
            stage_hook(ctx, name)
        return time.perf_counter()

    def done(name: str, t0: float):
        ctx.timings_ms[name] = round((time.perf_counter() - t0) * 1000, 2)
        ctx.emit("stage_done", {"stage": name, "ms": ctx.timings_ms[name]})

    t = stage("data")
    f = ctx.frame
    f.assert_safe()
    ctx.add(AgentMessage(
        agent="DataGuard", role="point-in-time cutoff guard", layer="data", stance=None,
        confidence=1.0,
        summary=f"{len(f.df)} rows from {f.df.index[0].date()} to {f.df.index[-1].date()}; "
                f"{f.rows_dropped_after_cutoff} row(s) after cutoff {f.cutoff} removed",
        evidence=[f"max row date {f.df.index.max().date()} <= cutoff {f.cutoff}"],
        details={"rows": len(f.df), "dropped_after_cutoff": f.rows_dropped_after_cutoff}))
    done("data", t)

    t = stage("regime")
    ctx.state["regime"] = classify(ctx.df["close"].to_numpy(float))
    done("regime", t)

    t = stage("analysts")
    for agent in (ChartAnalyst(), PatternReasoner(), EventAnalyst(),
                  FactorAnalyst(FactorEngine(manifest)), MemoryAnalyst()):
        ctx.check_deadline()
        ctx.add(agent(ctx))
    done("analysts", t)

    t = stage("debate")
    ctx.state["debate"] = run_debate(ctx, ctx.options.debate_rounds)
    ctx.emit("debate", {"debate": ctx.state["debate"].model_dump(mode="json")})
    done("debate", t)

    t = stage("risk")
    for agent in (RiskController(), RiskReflection()):
        ctx.check_deadline()
        ctx.add(agent(ctx))
    done("risk", t)

    t = stage("manager")
    pm = PortfolioManager()(ctx)
    ctx.add(pm)
    if "decision" not in ctx.state:
        raise RuntimeError(f"PortfolioManager failed: {pm.summary}")
    done("manager", t)
    return ctx
