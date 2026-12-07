"""Deterministic provider used by `offline` mode: never calls a network."""
from __future__ import annotations

from typing import List, Tuple

from .base import LLMResult


class RuleProvider:
    name = "rule"
    model = "deterministic-rules-v1"

    def readiness(self) -> Tuple[bool, List[str]]:
        return True, []

    def complete_json(self, system: str, user: str, *, timeout_s: float) -> LLMResult:
        # Rule mode never asks the provider for text; agents build messages directly.
        return LLMResult(data={}, model=self.model, latency_ms=0.0)
