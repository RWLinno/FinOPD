"""Adapter that runs an unmodified FinOPD engine agent inside a RequestContext.

Mirrors `AgentOrchestrator.run` from the public repo: read the decision-local shared
memory, call `process`, then apply the staged confidence-gated writes. A fresh engine
agent is constructed per call because engine agents keep staged writes on the instance.
"""
from __future__ import annotations

from typing import Any, Dict, Tuple

from ..pipeline.context import RequestContext
from ..vendor.finvl.agents.base import AgentOutput, BaseFinAgent
from .base import run_coro


def run_engine_agent(ctx: RequestContext, agent: BaseFinAgent,
                     extra_inputs: Dict[str, Any] | None = None) -> Tuple[AgentOutput, Dict]:
    df = ctx.df
    inputs = {"ohlcv_df": df, "asset": ctx.ticker, "timeframe": "daily",
              "current_price": float(df["close"].iloc[-1]),
              "start_date": str(df.index[0].date()), "end_date": str(df.index[-1].date())}
    inputs.update(extra_inputs or {})
    ctx.frame.assert_safe()  # last check before data reaches an agent
    out: AgentOutput = run_coro(agent.process(inputs, ctx.shared.as_dict()))
    writes = {}
    for entry in agent.flush_memory_writes():
        ctx.shared.write(key=entry.key, value=entry.value, confidence=entry.confidence,
                         source=agent.name)
        writes[entry.key] = entry.confidence
    ctx.shared.advance_step()
    return out, writes
