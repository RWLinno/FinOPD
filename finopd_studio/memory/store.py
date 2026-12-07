"""Per-request, time-safe, layered episodic memory.

Combines two ideas:
* FinOPD time-safe admission (paper Sec. "Time-Safe Episodic Memory"): an episode is
  admitted only after its outcome horizon has closed, and retrieval at decision date t
  only sees episodes whose `horizon_end < t` (strict). Admission is checked again at
  retrieval time, so a bad caller cannot leak a future outcome.
* FinMem-style layering: episodes are bucketed by age into short / mid / long layers,
  each with its own recency half-life; retrieval score = recency x importance x relevance.

A new `EpisodeStore` is created for every request. Nothing is shared across requests and
nothing is written back after the request ends (no online learning).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import math
from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional

Layer = Literal["short", "mid", "long"]

# Layer boundaries in calendar days since horizon close, and recency half-lives.
LAYERS = (("short", 30, 10.0), ("mid", 180, 60.0), ("long", 10**6, 365.0))


@dataclass(frozen=True)
class Episode:
    asset: str
    decision_date: dt.date
    horizon_end: dt.date
    regime: str
    action: str
    net_return: float
    origin: str = "bootstrap"
    note: str = ""

    @property
    def episode_id(self) -> str:
        key = f"{self.asset}|{self.decision_date}|{self.horizon_end}|{self.origin}"
        return hashlib.sha1(key.encode()).hexdigest()[:12]


@dataclass
class Retrieved:
    episode: Episode
    layer: Layer
    score: float


@dataclass
class EpisodeStore:
    as_of: dt.date
    capacity: int = 10_000  # paper Table: belief-store capacity 10,000
    episodes: List[Episode] = field(default_factory=list)
    rejected_unmatured: int = 0
    _log: List[Dict] = field(default_factory=list)

    POLICY = ("admit iff horizon_end < as_of; retrieve iff horizon_end < as_of; "
              "layers short<=30d, mid<=180d, long>180d since horizon close")

    def admit(self, ep: Episode) -> bool:
        if ep.horizon_end >= self.as_of or ep.decision_date >= ep.horizon_end:
            self.rejected_unmatured += 1
            self._log.append({"event": "reject", "id": ep.episode_id,
                              "horizon_end": str(ep.horizon_end)})
            return False
        if len(self.episodes) >= self.capacity:
            self.episodes.pop(0)
        self.episodes.append(ep)
        self._log.append({"event": "admit", "id": ep.episode_id})
        return True

    @staticmethod
    def layer_of(age_days: int) -> tuple:
        for name, bound, half_life in LAYERS:
            if age_days <= bound:
                return name, half_life
        return LAYERS[-1][0], LAYERS[-1][2]  # pragma: no cover

    def retrieve(self, asset: str, regime: Optional[str], k: int) -> List[Retrieved]:
        out: List[Retrieved] = []
        if k <= 0:
            return out
        for ep in self.episodes:
            if ep.horizon_end >= self.as_of:  # defence in depth
                continue
            age = (self.as_of - ep.horizon_end).days
            layer, half_life = self.layer_of(age)
            recency = math.exp(-math.log(2) * age / half_life)
            importance = min(abs(ep.net_return) / 0.05, 1.0) + 0.1
            relevance = (1.0 + (ep.asset == asset)) * (1.0 + (regime is not None
                                                             and ep.regime == regime))
            out.append(Retrieved(ep, layer, recency * importance * relevance))
        out.sort(key=lambda r: (-r.score, str(r.episode.horizon_end), r.episode.episode_id))
        return out[:k]

    def prior(self, hits: List[Retrieved]) -> float:
        """Score-weighted realised direction of similar matured episodes, in [-1, 1]."""
        num = sum(r.score * max(-1.0, min(1.0, r.episode.net_return / 0.05)) for r in hits)
        den = sum(r.score for r in hits)
        return float(num / den) if den > 0 else 0.0
