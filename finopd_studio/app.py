"""FastAPI transport layer. Thin: validation, error mapping, SSE framing only.

Endpoints (v1, stable):
  GET  /healthz                 readiness per mode, manifest hash, data providers
  GET  /v1/universe             tickers available from local data
  GET  /v1/showcases            showcase index
  GET  /v1/showcases/{id}       one showcase (paper-derived JSON)
  POST /v1/analyze              AnalyzeRequest -> AnalysisReport
  POST /v1/analyze/stream       same, as Server-Sent Events (agent-by-agent progress)
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import API_VERSION, __version__
from .config import Settings
from .errors import StudioError
from .schemas import (AnalysisReport, AnalyzeRequest, ErrorResponse, Health, ShowcaseSummary,
                      UniverseEntry)
from .service import StudioService, error_payload, new_request_id

logger = logging.getLogger("finopd_studio")

class BriefRequest(BaseModel):
    ticker: str = Field(min_length=1, max_length=15)
    mode: str = "offline"
    market: str = "US"


def create_app(service: Optional[StudioService] = None) -> FastAPI:
    svc = service or StudioService(Settings.from_env())
    app = FastAPI(title="FinOPD Studio API", version=__version__,
                  description="Research prototype - not investment advice. No order execution.")
    app.state.service = svc
    app.add_middleware(CORSMiddleware, allow_origins=list(svc.settings.cors_origins),
                       allow_methods=["GET", "POST"], allow_headers=["*"],
                       expose_headers=["X-Request-ID"])

    @app.middleware("http")
    async def _rid(request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or new_request_id()
        request.state.rid = rid[:64]
        token = os.environ.get("FINOPD_API_TOKEN", "")
        if token and request.url.path.startswith(("/v1/", "/healthz")):
            supplied = request.headers.get("Authorization", "").removeprefix("Bearer ")
            if not secrets.compare_digest(supplied, token):
                return JSONResponse({"error": {"message": "API token required"}}, status_code=401)
        resp = await call_next(request)
        resp.headers["X-Request-ID"] = request.state.rid
        return resp

    @app.exception_handler(StudioError)
    async def _studio_err(request: Request, e: StudioError):
        return JSONResponse(error_payload(e, request.state.rid), status_code=e.http_status)

    @app.exception_handler(RequestValidationError)
    async def _val_err(request: Request, e: RequestValidationError):
        errs = [{"loc": list(x.get("loc", [])), "msg": x.get("msg")} for x in e.errors()]
        return JSONResponse({"error": {"code": "invalid_request", "message": "request "
                                       "validation failed", "request_id": request.state.rid,
                                       "stage": "validation", "details": {"errors": errs}}},
                            status_code=422)

    @app.get("/healthz", response_model=Health)
    def healthz(probe: bool = False) -> Dict[str, Any]:
        modes = svc.mode_status()
        if probe and modes["live"]["ready"]:
            ok, why = svc.llm.probe()
            if not ok:
                modes["live"] = {"ready": False, "reasons": [why]}
        return {"status": "ok", "version": __version__, "api_version": API_VERSION,
                "modes": modes, "factor_manifest": svc.manifest.stats,
                "data_provider": svc.data.status()}

    @app.get("/v1/universe", response_model=List[UniverseEntry])
    def universe():
        return svc.data.universe()

    @app.get("/v1/showcases", response_model=List[ShowcaseSummary])
    def showcases():
        return svc.showcases.list()

    @app.get("/v1/showcases/{sid}", responses={404: {"model": ErrorResponse}})
    def showcase(sid: str):
        return svc.showcases.get(sid)

    @app.post("/v1/analyze", response_model=AnalysisReport,
              responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse},
                         503: {"model": ErrorResponse}, 504: {"model": ErrorResponse}})
    async def analyze(req: AnalyzeRequest, request: Request):
        return await svc.analyze(req, request_id=request.state.rid)

    @app.post("/v1/analyze/stream")
    async def analyze_stream(req: AnalyzeRequest, request: Request):
        rid = request.state.rid
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()

        def progress(event: str, payload: Dict[str, Any]) -> None:
            loop.call_soon_threadsafe(queue.put_nowait, (event, payload))

        async def runner():
            try:
                rep = await svc.analyze(req, request_id=rid, progress=progress)
                await queue.put(("report", rep.model_dump(mode="json")))
            except StudioError as e:
                await queue.put(("error", error_payload(e, rid)))
            except Exception as e:  # pragma: no cover - unexpected
                logger.exception("stream failure")
                await queue.put(("error", {"error": {"code": "internal", "message":
                                                     type(e).__name__, "request_id": rid}}))
            await queue.put(None)

        async def gen():
            yield _sse("accepted", {"request_id": rid, "mode": req.mode})
            task = asyncio.create_task(runner())
            try:
                while True:
                    item = await queue.get()
                    if item is None:
                        break
                    yield _sse(*item)
            finally:
                task.cancel() if not task.done() else None

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache"})

    from .briefs import BriefStore, generate_brief
    from .market import PROFILES, US_UNIVERSE, last_completed_session
    from .schemas import TICKER_RE
    # Lazy creation keeps importing the service free of filesystem writes.
    def store():
        return BriefStore()

    @app.get("/v1/desk")
    def desk():
        return {"profiles": PROFILES, "universe": US_UNIVERSE,
                "session": str(last_completed_session()), "modes": svc.mode_status(),
                "reports": store().list(), "factor_provider": "private" if svc.manifest.private else "public-basic"}

    @app.post("/v1/briefs")
    async def brief(req: BriefRequest):
        ticker = req.ticker.strip().upper()
        if req.market != "US":
            return JSONResponse({"error": {"message": "Local market factors and execution rules are not validated yet."}}, status_code=422)
        if req.mode not in ("offline", "live") or not TICKER_RE.fullmatch(ticker):
            return JSONResponse({"error": {"message": "Invalid ticker or mode"}}, status_code=422)
        try:
            return await generate_brief(svc, store(), ticker, mode=req.mode)
        except ValueError as e:
            return JSONResponse({"error": {"message": str(e)}}, status_code=422)

    @app.get("/v1/demo")
    async def demo():
        from .forecast import forecast
        from .data import CutoffGuard
        settings = Settings(today_override=svc.settings.today_override)
        demo_svc = StudioService(settings)
        rows = demo_svc.data.universe()
        row = next(r for r in rows if r["ticker"] == "SYNTH-TREND")
        date = row["last_date"]
        report = await demo_svc.analyze(AnalyzeRequest(ticker="SYNTH-TREND", as_of_date=date))
        raw, info = demo_svc.data.load("SYNTH-TREND", date)
        f = CutoffGuard(settings.today()).apply(raw, date, 750).df
        return {"ticker": "SYNTH-TREND", "session": str(date), "synthetic": True,
                "source": info.source, "analysis": report.model_dump(mode="json"),
                "forecast": forecast(f), "last_close": float(f.close.iloc[-1]),
                "day_change": float(f.close.iloc[-1]/f.close.iloc[-2]-1),
                "model_used": False, "factor_provider": "public-basic",
                "history": [{"date": str(i.date()), "close": float(v)} for i,v in f.close.iloc[-120:].items()]}

    from .quant.api import register_quant
    register_quant(app)
    from .market_hub.api import register_market
    register_market(app)

    web = Path(__file__).resolve().parent.parent / "web"
    if web.exists(): app.mount("/", StaticFiles(directory=web, html=True), name="web")
    return app


def _sse(event: str, data: Dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


app = None  # created lazily by `uvicorn finopd_studio.app:get_app --factory`


def get_app() -> FastAPI:
    return create_app()
