"""Market data providers.

Interface: `load(ticker, end) -> (DataFrame, ProviderInfo)`. Providers may return rows
after `end` (a careless adapter, a vendor that ignores the end parameter); the
`CutoffGuard` truncates them before anything reaches the agents, so correctness does
not depend on provider behaviour.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Protocol, Tuple

import pandas as pd

from ..errors import DataNotFoundError, ProviderError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProviderInfo:
    provider: str
    source: str
    synthetic: bool
    license_note: str


class MarketDataProvider(Protocol):
    name: str

    def available(self) -> Tuple[bool, str]: ...

    def load(self, ticker: str, end: dt.date) -> Tuple[pd.DataFrame, ProviderInfo]: ...

    def universe(self) -> List[Dict]: ...


class LocalFileProvider:
    """Reads `<data_dir>/<TICKER>.csv` or `.parquet` (columns: date, open, high, low,
    close, volume). An optional `MANIFEST.json` declares license/synthetic flags."""

    name = "local"

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self._manifest = self._read_manifest()

    def _read_manifest(self) -> Dict:
        p = self.data_dir / "MANIFEST.json"
        if p.exists():
            try:
                return json.loads(p.read_text())
            except json.JSONDecodeError:
                logger.warning("unreadable data manifest: %s", p.name)
        return {}

    def available(self) -> Tuple[bool, str]:
        if not self.data_dir.is_dir():
            return False, "data directory not found"
        return True, f"{len(self._files())} local series"

    def _files(self) -> Dict[str, Path]:
        out: Dict[str, Path] = {}
        if not self.data_dir.is_dir():
            return out
        for p in sorted(self.data_dir.iterdir()):
            if p.suffix.lower() in (".csv", ".parquet"):
                out[p.stem.upper()] = p
        return out

    def _meta(self, ticker: str) -> Dict:
        return (self._manifest.get("series", {}) or {}).get(ticker, {})

    def load(self, ticker: str, end: dt.date) -> Tuple[pd.DataFrame, ProviderInfo]:
        path = self._files().get(ticker.upper())
        if path is None:
            raise DataNotFoundError(f"no local series for {ticker}", stage="data_load",
                                    details={"available": sorted(self._files())})
        if path.suffix.lower() == ".parquet":
            df = pd.read_parquet(path)
        else:
            df = pd.read_csv(path)
        df.columns = [str(c).lower() for c in df.columns]
        if "date" in df.columns:
            df = df.set_index(pd.to_datetime(df.pop("date")))
        meta = self._meta(ticker.upper())
        info = ProviderInfo(
            provider=self.name, source=f"local:{path.name}",
            synthetic=bool(meta.get("synthetic", False)),
            license_note=meta.get("license", self._manifest.get("license",
                                  "unknown - check before redistribution")))
        return df, info

    def universe(self) -> List[Dict]:
        rows = []
        for t, p in self._files().items():
            try:
                df, info = self.load(t, dt.date.max)
                rows.append({"ticker": t, "first_date": df.index.min().date(),
                             "last_date": df.index.max().date(), "rows": len(df),
                             "synthetic": info.synthetic})
            except Exception as e:  # pragma: no cover - defensive
                logger.warning("skip %s: %s", p.name, e)
        return rows


class YFinanceProvider:
    """Optional adapter. Disabled unless FINOPD_ENABLE_YFINANCE=1 and `yfinance` imports.
    Raw frames use a bounded five-minute memory cache; derived briefs are private."""

    name = "yfinance"

    def __init__(self, enabled: bool):
        self.enabled = enabled
        self._yf = None
        self._cache = OrderedDict()
        self._lock = threading.Lock()
        if enabled:
            try:
                import yfinance  # type: ignore
                self._yf = yfinance
            except ImportError:
                self._yf = None

    def available(self) -> Tuple[bool, str]:
        if not self.enabled:
            return False, "disabled (set FINOPD_ENABLE_YFINANCE=1)"
        if self._yf is None:
            return False, "yfinance not installed"
        return True, "enabled (network required)"

    def load(self, ticker: str, end: dt.date) -> Tuple[pd.DataFrame, ProviderInfo]:
        ok, why = self.available()
        if not ok:
            raise DataNotFoundError(f"yfinance unavailable: {why}", stage="data_load")
        key = (ticker, end)
        with self._lock:
            cached = self._cache.get(key)
            if cached and time.monotonic() - cached[0] < 300:
                return cached[1].copy(deep=True), cached[2]
        start = end - dt.timedelta(days=1200)
        df = None
        for attempt in range(2):
            try:
                # end is exclusive. Keep all downstream consumers on this snapshot.
                df = self._yf.download(ticker, start=str(start), end=str(end + dt.timedelta(days=1)),
                                       progress=False, auto_adjust=True, timeout=30, threads=False)
                if df is not None and len(df): break
            except Exception as e:
                if attempt == 1:
                    raise ProviderError(f"yfinance request failed: {type(e).__name__}", stage="data_load")
        if df is None or len(df) == 0:
            raise DataNotFoundError(f"yfinance returned no rows for {ticker}", stage="data_load")
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [c[0] for c in df.columns]
        info = ProviderInfo(provider=self.name, source=f"yfinance:{ticker}", synthetic=False,
                            license_note="Yahoo Finance terms apply; not redistributed")
        with self._lock:
            self._cache[key] = (time.monotonic(), df.copy(deep=True), info)
            self._cache.move_to_end(key)
            while len(self._cache) > 32: self._cache.popitem(last=False)
        return df, info

    def universe(self) -> List[Dict]:
        return []


class CompositeProvider:
    """Tries providers in order; local files first so tests and demos stay offline."""

    name = "composite"

    def __init__(self, providers: List[MarketDataProvider]):
        self.providers = providers

    def available(self) -> Tuple[bool, str]:
        states = [f"{p.name}={p.available()[1]}" for p in self.providers]
        return any(p.available()[0] for p in self.providers), "; ".join(states)

    def status(self) -> Dict:
        return {p.name: {"ready": p.available()[0], "detail": p.available()[1]}
                for p in self.providers}

    def load(self, ticker: str, end: dt.date) -> Tuple[pd.DataFrame, ProviderInfo]:
        errors = []
        for p in self.providers:
            if not p.available()[0]:
                continue
            try:
                return p.load(ticker, end)
            except DataNotFoundError as e:
                errors.append(f"{p.name}: {e.message}")
        raise DataNotFoundError(f"no provider could load {ticker}", stage="data_load",
                                details={"attempts": errors})

    def universe(self) -> List[Dict]:
        out: List[Dict] = []
        for p in self.providers:
            if p.available()[0]:
                out.extend(p.universe())
        return out


def build_provider(data_dir: Path, enable_yfinance: bool,
                   extra: Optional[List[MarketDataProvider]] = None) -> CompositeProvider:
    providers: List[MarketDataProvider] = list(extra or [])
    providers += [LocalFileProvider(data_dir), YFinanceProvider(enable_yfinance)]
    return CompositeProvider(providers)
