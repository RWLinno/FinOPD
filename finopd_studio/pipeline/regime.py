"""Regime classification and the paper's Edge-Gated Abstention thresholds.

The paper fixes the dead zones (Sec. "Regime-Aware Selective Execution"):
  trending or volatile : (kappa+, kappa-) = (0.15, -0.25)
  otherwise            : (kappa+, kappa-) = (0.60, -0.70)
The paper does not publish its regime classifier, so the volatility/return cut points
below are a Studio heuristic (documented in ARCHITECTURE.md) and are versioned with the
policy id.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

KAPPA = {"trend_or_volatile": (0.15, -0.25), "normal_or_calm": (0.60, -0.70)}
VOLATILE_VOL = 0.30   # annualised 20d vol
TREND_RET20 = 0.05    # |20d return|
CALM_VOL = 0.15


@dataclass(frozen=True)
class RegimeView:
    regime: str          # trending | volatile | normal | calm | unknown
    group: str           # trend_or_volatile | normal_or_calm
    vol20: float
    ret20: float
    kappa_plus: float
    kappa_minus: float


def classify(close: np.ndarray) -> RegimeView:
    close = np.asarray(close, dtype=float)
    if len(close) < 21:
        regime, vol, ret = "unknown", 0.0, 0.0
    else:
        r = np.diff(close[-21:]) / close[-21:-1]
        vol = float(np.std(r) * np.sqrt(252))
        ret = float(close[-1] / close[-21] - 1)
        if vol > VOLATILE_VOL:
            regime = "volatile"
        elif abs(ret) > TREND_RET20:
            regime = "trending"
        elif vol < CALM_VOL:
            regime = "calm"
        else:
            regime = "normal"
    group = "trend_or_volatile" if regime in ("trending", "volatile") else "normal_or_calm"
    kp, km = KAPPA[group]
    return RegimeView(regime, group, round(vol, 6), round(ret, 6), kp, km)
