"""Point-in-time cutoff guard.

Two rules:
1. A request whose cutoff is later than the server's current date is rejected
   (`FutureCutoffError`); such data cannot be known.
2. Every frame handed to the agent layer is truncated to rows dated <= cutoff and is
   wrapped in `PointInTimeFrame`, whose `assert_safe()` is called again right before the
   agents run. Any violation raises `LookAheadViolation` instead of silently continuing.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import pandas as pd

from ..errors import FutureCutoffError, InsufficientHistoryError, LookAheadViolation

REQUIRED_COLUMNS = ("open", "high", "low", "close", "volume")


@dataclass(frozen=True)
class PointInTimeFrame:
    df: pd.DataFrame
    cutoff: dt.date
    rows_dropped_after_cutoff: int

    def assert_safe(self) -> None:
        if len(self.df) and self.df.index.max().date() > self.cutoff:
            raise LookAheadViolation(
                f"row dated {self.df.index.max().date()} exceeds cutoff {self.cutoff}",
                stage="cutoff_guard")


class CutoffGuard:
    def __init__(self, today: dt.date):
        self.today = today

    def check_request(self, as_of: dt.date) -> None:
        if as_of > self.today:
            raise FutureCutoffError(
                f"as_of_date {as_of} is after the current date {self.today}; "
                "future market data cannot be requested",
                stage="cutoff_guard", details={"as_of_date": str(as_of),
                                               "today": str(self.today)})

    @staticmethod
    def normalize(df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        df.columns = [str(c).lower() for c in df.columns]
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise InsufficientHistoryError(f"missing OHLCV columns: {missing}",
                                           stage="data_load")
        idx = pd.to_datetime(df.index)
        if getattr(idx, "tz", None) is not None:
            idx = idx.tz_localize(None)
        df.index = idx.normalize()
        df.index.name = "date"
        df = df[~df.index.duplicated(keep="last")].sort_index()
        return df[list(REQUIRED_COLUMNS)].astype(float)

    def apply(self, df: pd.DataFrame, as_of: dt.date, lookback: int,
              min_rows: int = 60) -> PointInTimeFrame:
        self.check_request(as_of)
        df = self.normalize(df)
        cutoff_ts = pd.Timestamp(as_of)
        safe = df.loc[df.index <= cutoff_ts]
        dropped = int(len(df) - len(safe))
        safe = safe.iloc[-lookback:]
        if len(safe) < min_rows:
            raise InsufficientHistoryError(
                f"only {len(safe)} rows on or before {as_of}; need >= {min_rows}",
                stage="cutoff_guard", details={"rows": len(safe), "min_rows": min_rows})
        frame = PointInTimeFrame(df=safe, cutoff=as_of, rows_dropped_after_cutoff=dropped)
        frame.assert_safe()
        return frame
