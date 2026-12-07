"""Showcase registry: read-only JSON transcribed from the camera-ready paper.

Each file in `studio/showcases/` has `id`, `title`, `kind`, `summary`, `sources`, and
either `trace` (kind == "decision_trace", replayable through POST /v1/analyze with
mode=replay) or `tables` (aggregate figures/tables, displayed as-is). Values are copied
from the paper; nothing is recomputed or invented. Fields the paper does not report are
`null` and listed in `not_reported`.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Dict, List

from .errors import ShowcaseNotFoundError

_LOCK = threading.Lock()


class ShowcaseStore:
    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self._items: Dict[str, Dict] = {}
        self._loaded = False

    def _load(self) -> None:
        with _LOCK:
            if self._loaded:
                return
            items = {}
            if self.directory.is_dir():
                for p in sorted(self.directory.glob("*.json")):
                    d = json.loads(p.read_text(encoding="utf-8"))
                    items[d["id"]] = d
            self._items = items
            self._loaded = True

    def list(self) -> List[Dict]:
        self._load()
        return [{"id": d["id"], "title": d["title"], "kind": d["kind"],
                 "summary": d["summary"], "replayable": d["kind"] == "decision_trace",
                 "sources": d["sources"]} for d in self._items.values()]

    def get(self, sid: str) -> Dict:
        self._load()
        if sid not in self._items:
            raise ShowcaseNotFoundError(f"unknown showcase '{sid}'", stage="showcase",
                                        details={"available": sorted(self._items)})
        return json.loads(json.dumps(self._items[sid]))  # defensive deep copy
