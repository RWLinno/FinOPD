"""Studio agent interface.

An agent reads the `RequestContext` (point-in-time data, decision-local shared memory,
prior messages) and returns one typed `AgentMessage` (paper Eq. 1: evidence,
confidence, proposal/constraint, uncertainty). Agents may stage writes into the
decision-local `SharedMemory`; they must not keep state across calls.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any, Coroutine

from ..pipeline.context import RequestContext
from ..schemas import AgentMessage


def run_coro(coro: Coroutine) -> Any:
    """Drive a vendored `async def process()` that never awaits I/O, without an event loop."""
    try:
        coro.send(None)
    except StopIteration as stop:
        return stop.value
    coro.close()
    raise RuntimeError("vendored agent awaited real I/O; run it on an event loop instead")


class StudioAgent(ABC):
    name: str = "Agent"
    role: str = ""
    layer: str = "analyst"
    inspired_by: str = ""

    def __call__(self, ctx: RequestContext) -> AgentMessage:
        t0 = time.perf_counter()
        try:
            msg = self.run(ctx)
        except Exception as e:  # an agent failure must not kill the whole decision
            msg = AgentMessage(agent=self.name, role=self.role, layer=self.layer,
                               status="failed", confidence=0.0,
                               summary=f"{type(e).__name__}: {e}")
            ctx.warnings.append(f"{self.name} failed: {type(e).__name__}")
        msg.latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return msg

    def msg(self, **kw) -> AgentMessage:
        return AgentMessage(agent=self.name, role=self.role, layer=self.layer, **kw)

    @abstractmethod
    def run(self, ctx: RequestContext) -> AgentMessage: ...
