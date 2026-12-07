"""Frozen, fingerprinted factor provider. Public weights are equal baseline weights.
Private records remain on the server; only opaque IDs and values leave the provider.
The router is a deterministic salience baseline, not a verified trained paper router.
"""
from __future__ import annotations

import hashlib
import json
import threading
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from ..vendor.finvl.factors.dsl_engine import FactorDSL


@dataclass(frozen=True)
class FactorRecord:
    index: int
    name: str
    expr: str
    ir: float


@dataclass(frozen=True)
class Manifest:
    path: Path
    sha256: str
    records: tuple

    @property
    def private(self) -> bool:
        return self.path.resolve() != (Path(__file__).resolve().parents[1] / "assets" / "basic_us.jsonl").resolve()

    def public_name(self, record: FactorRecord) -> str:
        return f"private-{record.index:03d}" if self.private else record.name

    @property
    def stats(self) -> Dict:
        ir = np.abs(np.array([r.ir for r in self.records]))
        return {"records": len(self.records), "sha256": self.sha256,
                "mean_abs_ir": round(float(ir.mean()), 4) if len(ir) else 0.0,
                "median_abs_ir": round(float(np.median(ir)), 4) if len(ir) else 0.0,
                "max_abs_ir": round(float(ir.max()), 4) if len(ir) else 0.0,
                "n_abs_ir_ge_1": int((ir >= 1).sum()), "frozen": True}


_LOCK = threading.Lock()
_CACHE: Dict[str, Manifest] = {}


def load_manifest(path: Path) -> Manifest:
    key = str(path)
    with _LOCK:
        if key in _CACHE:
            return _CACHE[key]
        raw = Path(path).read_bytes()
        recs = []
        for line in raw.decode("utf-8").splitlines():
            line = line.strip()
            if not line or line == "null":
                continue
            item = json.loads(line)
            if not item or not item.get("name") or not item.get("expr"):
                continue
            recs.append(FactorRecord(len(recs), item["name"], item["expr"],
                                     float(item.get("Information_Ratio_with_cost", 0.0))))
        m = Manifest(Path(path), hashlib.sha256(raw).hexdigest(), tuple(recs))
        _CACHE[key] = m
        return m


@dataclass
class FactorHitRaw:
    record: FactorRecord
    value: float
    z: float


class FactorEngine:
    def __init__(self, manifest: Manifest, z_window: int = 60):
        self.manifest = manifest
        self.z_window = z_window
        self._dsl = FactorDSL()  # one per engine; engines are created per request

    def evaluate(self, df: pd.DataFrame) -> List[FactorHitRaw]:
        out: List[FactorHitRaw] = []
        with warnings.catch_warnings(), np.errstate(all="ignore"):
            warnings.simplefilter("ignore")
            for rec in self.manifest.records:
                s = self._dsl.evaluate(rec.expr, df)
                v = s.to_numpy(dtype=float)[-self.z_window:]
                v = v[np.isfinite(v)]
                if len(v) < 10:
                    continue
                sd = float(np.std(v[:-1]))
                if sd < 1e-12:
                    continue
                z = float((v[-1] - np.mean(v[:-1])) / sd)
                if not np.isfinite(z):
                    continue
                out.append(FactorHitRaw(rec, float(v[-1]), float(np.clip(z, -10, 10))))
        return out

    @staticmethod
    def route(hits: List[FactorHitRaw], top_k: int) -> List[FactorHitRaw]:
        ranked = sorted(hits, key=lambda h: (-abs(h.record.ir) * abs(h.z), h.record.index))
        return ranked[:top_k]

    @staticmethod
    def consensus(routed: List[FactorHitRaw], z_min: float = 0.5) -> float:
        num = sum(np.sign(h.z) * abs(h.record.ir) for h in routed if abs(h.z) >= z_min)
        den = sum(abs(h.record.ir) for h in routed)
        return float(num / den) if den > 0 else 0.0


def stance(x: float, band: float = 0.15) -> str:
    return "bullish" if x > band else ("bearish" if x < -band else "neutral")


def get_manifest(path: Optional[Path] = None) -> Manifest:
    from ..config import Settings
    return load_manifest(path or Settings().factor_manifest)
