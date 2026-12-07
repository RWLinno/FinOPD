"""Build matured episodes from the request's own point-in-time history.

For every `stride` trading days we take a past decision date d, apply a simple
momentum proposal, and measure its net outcome over `horizon` trading days. The
episode is admitted only if its horizon closed strictly before the cutoff, so every
input here is already known at `as_of`. This stands in for the paper's memory built
over OPD rounds (which needs the trained policy and is not bundled).
"""
from __future__ import annotations

from typing import List

import pandas as pd

from ..pipeline.regime import classify
from .store import Episode

COST = (15.0 + 5.0) / 1e4  # paper cost convention: 15 bps + 5 bps slippage


def bootstrap_episodes(df: pd.DataFrame, asset: str, horizon: int = 5,
                       stride: int = 5, warmup: int = 40) -> List[Episode]:
    close = df["close"].to_numpy(dtype=float)
    dates = df.index
    out: List[Episode] = []
    last = len(df) - 1
    for i in range(warmup, last - horizon, stride):
        j = i + horizon
        if j >= last:  # horizon must close strictly before the cutoff row
            break
        mom = close[i] / close[i - 20] - 1
        action = "buy" if mom > 0.02 else ("sell" if mom < -0.03 else "hold")
        pos = 1.0 if action == "buy" else 0.0  # long-only, like the paper's backtester
        fwd = close[j] / close[i] - 1
        net = pos * fwd - (COST if pos else 0.0)
        out.append(Episode(asset=asset, decision_date=dates[i].date(),
                           horizon_end=dates[j].date(),
                           regime=classify(close[: i + 1]).regime,
                           action=action, net_return=float(round(net, 6)),
                           origin="bootstrap",
                           note=f"20d momentum {mom:+.3f}; {horizon}d fwd {fwd:+.3f}"))
    return out
