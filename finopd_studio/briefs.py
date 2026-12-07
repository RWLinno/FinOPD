"""Durable daily briefs and point-in-time memory. Never sends external messages."""
import asyncio
import datetime as dt
import hashlib
import json
import os
import sqlite3
from pathlib import Path

import pandas as pd

from .forecast import forecast
from .market import US_UNIVERSE, last_completed_session
from .schemas import AnalyzeRequest

class BriefStore:
    def __init__(self, directory=None):
        self.directory = Path(directory or os.environ.get("FINOPD_STATE_DIR", "runtime"))
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "briefs.sqlite3"
        with self.connect() as c:
            c.execute("CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, session TEXT NOT NULL, ticker TEXT NOT NULL, body TEXT NOT NULL)")

    def connect(self):
        c = sqlite3.connect(self.path, timeout=30)
        c.execute("PRAGMA journal_mode=WAL")
        return c

    def put(self, report):
        payload = json.dumps(report, ensure_ascii=False, allow_nan=False)
        identity = hashlib.sha256(payload.encode()).hexdigest()[:20]
        with self.connect() as c:
            c.execute("INSERT OR IGNORE INTO reports VALUES (?,?,?,?)", (identity, report["session"], report["ticker"], payload))
        return identity

    def list(self, limit=60):
        with self.connect() as c:
            rows = c.execute("SELECT id,body FROM reports ORDER BY session DESC,rowid DESC LIMIT ?", (limit,)).fetchall()
        return [{"id": key, **json.loads(body)} for key, body in rows]

    def matured_memory(self, ticker, frame, cutoff):
        """Mature real recorded proposals after 20 sessions; only outcomes before cutoff."""
        with self.connect() as c:
            rows = c.execute("SELECT body FROM reports WHERE ticker=? AND session<? ORDER BY session DESC LIMIT 100", (ticker, str(cutoff))).fetchall()
        episodes, seen = [], set()
        for (body,) in rows:
            r = json.loads(body)
            if r.get("synthetic") or r["session"] in seen: continue
            seen.add(r["session"])
            later = frame.loc[frame.index > pd.Timestamp(r["session"])]
            # Entry at next session close, mark exit 20 sessions later.
            if len(later) < 21 or later.index[20].date() >= cutoff: continue
            d = r["analysis"]["decision"]
            exposure = float(d["position_pct"]) if d["action"] == "buy" else 0.0
            net = exposure * (float(later.close.iloc[20] / later.close.iloc[0])-1) - exposure * .0025
            episodes.append({"asset": ticker, "decision_date": r["session"],
                             "horizon_end": str(later.index[20].date()),
                             "regime": r["analysis"].get("regime", {}).get("regime", "unknown"),
                             "action": d["action"], "net_return": net,
                             "note": "Recorded research proposal; marked after 20 sessions, 25 bps round trip."})
        return episodes

async def generate_brief(service, store, ticker, session=None, mode="offline"):
    session = session or last_completed_session()
    if session > last_completed_session(): raise ValueError("Session is not closed yet")
    raw, info = await asyncio.to_thread(service.data.load, ticker, session)
    from .data import CutoffGuard
    frame = CutoffGuard(service.settings.today()).apply(raw, session, 750).df
    if frame.index[-1].date() != session:
        raise ValueError(f"Stale series: latest bar {frame.index[-1].date()}, required {session}")
    memory = store.matured_memory(ticker, frame, session)
    req = AnalyzeRequest(ticker=ticker, as_of_date=session, mode=mode,
                         options={"lookback_days": 250, "memory_episodes": memory,
                                  "bootstrap_memory": False, "debate_rounds": 1, "timeout_s": 300})
    analysis = (await service.analyze(req)).model_dump(mode="json")
    row = {"ticker": ticker, "session": str(session), "market": "US", "synthetic": info.synthetic,
           "source": info.source, "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
           "analysis": analysis, "forecast": forecast(frame),
           "history": [{"date": str(i.date()), "close": float(v)} for i,v in frame.close.iloc[-120:].items()],
           "last_close": float(frame.close.iloc[-1]),
           "day_change": float(frame.close.iloc[-1]/frame.close.iloc[-2]-1),
           "model_used": any(m.get("provider", "").startswith("openai_compat:") for m in analysis["agents"]),
           "adapter_sha256": sorted({m.get("details", {}).get("adapter_sha256") for m in analysis["agents"]
                                     if m.get("details", {}).get("adapter_sha256")}),
           "factor_provider": "private" if service.manifest.private else "public-basic",
           "execution": "Research proposal for next session; no orders sent"}
    identity = store.put(row)
    return {"id": identity, **row}

async def generate_daily(service, store, tickers=None, mode="offline", session=None):
    reports, errors = [], []
    for ticker in tickers or US_UNIVERSE:
        try: reports.append(await generate_brief(service, store, ticker, session, mode))
        except Exception as e: errors.append({"ticker": ticker, "error": str(e)})
    return {"reports": reports, "errors": errors}
