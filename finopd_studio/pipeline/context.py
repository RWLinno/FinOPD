"""Per-request context: everything an agent may read, and nothing else.

`RequestContext` is created fresh for every request. It holds the point-in-time frame,
the request's own episodic memory, the decision-local shared memory, the provider, a
deadline, and a progress callback. There is no module-level mutable state in the
pipeline, so concurrent requests cannot observe each other.
"""
from __future__ import annotations

import datetime as dt
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from ..data.guard import PointInTimeFrame
from ..errors import AnalysisTimeoutError
from ..llm.base import LLMProvider
from ..memory.store import EpisodeStore
from ..schemas import AgentMessage, AnalyzeOptions, EventIn
from ..vendor.finvl.core.memory import SharedMemory

ProgressFn = Callable[[str, Dict[str, Any]], None]


@dataclass
class RequestContext:
    request_id: str
    ticker: str
    as_of: dt.date
    mode: str
    options: AnalyzeOptions
    frame: PointInTimeFrame
    episodes: EpisodeStore
    provider: LLMProvider
    events: List[EventIn] = field(default_factory=list)
    deadline: float = float("inf")
    progress: Optional[ProgressFn] = None
    llm_timeout_s: float = 30.0
    shared: SharedMemory = field(default_factory=SharedMemory)
    stage: str = "init"
    warnings: List[str] = field(default_factory=list)
    timings_ms: Dict[str, float] = field(default_factory=dict)
    messages: List[AgentMessage] = field(default_factory=list)
    state: Dict[str, Any] = field(default_factory=dict)

    @property
    def df(self):
        return self.frame.df

    def enter(self, stage: str) -> None:
        self.stage = stage
        self.check_deadline()
        self.emit("stage_started", {"stage": stage})

    def check_deadline(self) -> None:
        if time.monotonic() > self.deadline:
            raise AnalysisTimeoutError(
                f"analysis exceeded its time budget during stage '{self.stage}'",
                stage=self.stage, details={"completed_stages": list(self.timings_ms)})

    def remaining_s(self) -> float:
        return max(0.05, self.deadline - time.monotonic())

    def emit(self, event: str, payload: Dict[str, Any]) -> None:
        if self.progress is not None:
            self.progress(event, {"request_id": self.request_id, **payload})

    def add(self, msg: AgentMessage) -> None:
        self.messages.append(msg)
        self.emit("agent_message", {"stage": self.stage,
                                    "message": msg.model_dump(mode="json")})
