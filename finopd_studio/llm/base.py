"""Provider interface. Agents ask for a typed JSON message; the provider returns text.

Contract for `complete_json`: return a dict (parsed JSON object) or raise ProviderError.
Callers always validate the dict and fall back to the deterministic rule message on any
schema problem, recording a warning in the report.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Protocol, Tuple


@dataclass
class LLMResult:
    data: Dict[str, Any]
    model: str
    latency_ms: float
    raw: str = ""
    usage: Dict[str, Any] = field(default_factory=dict)
    adapter_sha256: str = ""


class LLMProvider(Protocol):
    name: str
    model: str

    def readiness(self) -> Tuple[bool, List[str]]: ...

    def complete_json(self, system: str, user: str, *, timeout_s: float) -> LLMResult: ...
