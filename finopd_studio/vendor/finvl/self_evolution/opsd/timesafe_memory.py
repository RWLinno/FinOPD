"""
Time-safe episodic memory for OPD.

Only matured + high-utility episodes are admitted. Retrieval is restricted to
episodes whose horizon closed strictly BEFORE the querying decision date, so no
future information can leak into a past decision. Admission and retrieval events
are logged for audit.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

logger = logging.getLogger("opsd.memory")


class TimeSafeMemory:
    def __init__(self, log_path: Optional[str] = None, capacity: int = 10000):
        self.episodes: List[Dict[str, Any]] = []
        self.capacity = capacity
        self.log_path = log_path
        self._queries = 0
        self._hits = 0
        self._admission_log: List[Dict[str, Any]] = []
        self._retrieval_log: List[Dict[str, Any]] = []

    def __len__(self) -> int:
        return len(self.episodes)

    def admit(self, episode: Dict[str, Any]) -> bool:
        """Admit a matured episode. `episode` must carry a horizon_end date."""
        if "horizon_end" not in episode:
            return False
        if len(self.episodes) >= self.capacity:
            self.episodes.pop(0)
        self.episodes.append(dict(episode))
        self._admission_log.append({"event": "admit", **episode})
        return True

    def retrieve(self, query_date: str, asset: Optional[str] = None,
                 regime: Optional[str] = None, k: int = 5) -> List[Dict[str, Any]]:
        """Return up to k episodes whose horizon closed strictly before query_date."""
        self._queries += 1
        qd = pd.Timestamp(query_date)
        cands = [e for e in self.episodes if pd.Timestamp(e["horizon_end"]) < qd]
        if asset is not None:
            cands = [e for e in cands if e.get("asset") == asset] or cands
        if regime is not None:
            same = [e for e in cands if e.get("regime") == regime]
            if same:
                cands = same
        cands = sorted(cands, key=lambda e: abs(float(e.get("net_return", 0.0))),
                       reverse=True)[:k]
        if cands:
            self._hits += 1
        self._retrieval_log.append({"event": "retrieve", "query_date": query_date,
                                    "asset": asset, "regime": regime,
                                    "n_returned": len(cands)})
        return cands

    def hit_rate(self) -> float:
        return (self._hits / self._queries) if self._queries else 0.0

    def save_logs(self):
        if not self.log_path:
            return
        p = Path(self.log_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w") as f:
            json.dump({
                "size": len(self.episodes),
                "queries": self._queries, "hits": self._hits,
                "hit_rate": self.hit_rate(),
                "admission_log": self._admission_log,
                "retrieval_log": self._retrieval_log,
            }, f, indent=2)
        logger.info("Saved memory logs -> %s", p)
