"""Application service: turns an AnalyzeRequest into an AnalysisReport.

The service owns long-lived, read-only resources (settings, data provider, frozen
factor manifest, showcase store, LLM provider). Each call builds a fresh
`RequestContext`; nothing request-specific is stored on the service.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import time
import uuid
from typing import Any, Callable, Dict, Optional

from . import API_VERSION, __version__
from .agents import POLICY_ID
from .config import Settings
from .data import CutoffGuard, build_provider
from .errors import AnalysisTimeoutError, ModeNotReadyError, StudioError
from .llm import OpenAICompatProvider, RuleProvider
from .memory import EpisodeStore
from .pipeline.context import RequestContext
from .pipeline.factors import load_manifest, stance
from .pipeline.orchestrator import run_pipeline
from .replay import build_replay_report
from .schemas import (AnalysisReport, AnalyzeRequest, DataWindow, FactorEvidence, FactorHit,
                      MemoryHit, MemoryReport, Versions)
from .showcases import ShowcaseStore

ENGINE_ID = "finvl@7ff729f (vendored, MIT)"


def new_request_id() -> str:
    return "req_" + uuid.uuid4().hex[:16]


class StudioService:
    def __init__(self, settings: Optional[Settings] = None, provider=None,
                 stage_hook: Callable | None = None):
        self.settings = settings or Settings.from_env()
        s = self.settings
        self.data = provider or build_provider(s.data_dir, s.enable_yfinance)
        self.manifest = load_manifest(s.factor_manifest)
        self.showcases = ShowcaseStore(s.showcase_dir)
        self.rule = RuleProvider()
        self.llm = OpenAICompatProvider(s.llm_base_url, s.llm_api_key, s.llm_model,
                                        s.lora_path, s.llm_timeout_s)
        self.stage_hook = stage_hook

    # ------------------------------------------------------------ status
    def mode_status(self) -> Dict[str, Dict[str, Any]]:
        live_ok, live_reasons = self.llm.readiness()
        data_ok, data_detail = self.data.available()
        off_reasons = [] if data_ok else [f"no market data provider available ({data_detail})"]
        if not live_ok:
            live_reasons = live_reasons + ["live mode needs an OpenAI-compatible endpoint "
                                           "serving the FinOPD policy (e.g. vLLM + LoRA)"]
        return {"replay": {"ready": True, "reasons": []},
                "offline": {"ready": data_ok, "reasons": off_reasons},
                "live": {"ready": live_ok and data_ok,
                         "reasons": live_reasons + ([] if data_ok else off_reasons)}}

    def versions(self, mode: str) -> Versions:
        live = mode == "live"
        return Versions(studio=__version__, api=API_VERSION, policy=POLICY_ID, engine=ENGINE_ID,
                        factor_manifest_sha256=self.manifest.sha256,
                        llm_provider=self.llm.name if live else self.rule.name,
                        llm_model=self.llm.model if live else self.rule.model)

    # ------------------------------------------------------------ analyze
    async def analyze(self, req: AnalyzeRequest, request_id: Optional[str] = None,
                      progress: Callable | None = None) -> AnalysisReport:
        rid = request_id or new_request_id()
        if req.mode == "replay":
            sc = self.showcases.get(req.options.showcase_id or "")
            return build_replay_report(sc, rid, self.versions("replay"), progress)
        status = self.mode_status()[req.mode]
        if not status["ready"]:
            raise ModeNotReadyError(f"mode '{req.mode}' is not ready", stage="readiness",
                                    details={"reasons": status["reasons"],
                                             "fallback": "use mode=offline or mode=replay"})
        budget = req.options.timeout_s or self.settings.request_timeout_s
        deadline = time.monotonic() + budget
        ctx_box: Dict[str, RequestContext] = {}

        def work() -> AnalysisReport:
            ctx = self._build_context(req, rid, deadline, progress)
            ctx_box["ctx"] = ctx
            run_pipeline(ctx, self.manifest, self.stage_hook)
            return self._report(req, ctx)

        try:
            return await asyncio.wait_for(asyncio.to_thread(work), timeout=budget)
        except asyncio.TimeoutError:
            ctx = ctx_box.get("ctx")
            if ctx is not None:
                ctx.deadline = 0.0  # make the worker thread stop at its next checkpoint
            raise AnalysisTimeoutError(
                f"analysis exceeded {budget:.2f}s", stage=ctx.stage if ctx else "data_load",
                details={"timeout_s": budget,
                         "completed_stages": list(ctx.timings_ms) if ctx else [],
                         "hint": "raise options.timeout_s or FINOPD_REQUEST_TIMEOUT_S; in live "
                                 "mode check LLM endpoint latency"})

    def _build_context(self, req: AnalyzeRequest, rid: str, deadline: float,
                       progress) -> RequestContext:
        assert req.as_of_date is not None
        guard = CutoffGuard(self.settings.today())
        guard.check_request(req.as_of_date)  # reject future cutoffs before any I/O
        t0 = time.perf_counter()
        raw, info = self.data.load(req.ticker, req.as_of_date)
        frame = guard.apply(raw, req.as_of_date, req.options.lookback_days)
        ctx = RequestContext(
            request_id=rid, ticker=req.ticker, as_of=req.as_of_date, mode=req.mode,
            options=req.options, frame=frame, episodes=EpisodeStore(as_of=req.as_of_date),
            provider=self.llm if req.mode == "live" else self.rule,
            events=list(req.options.events), deadline=deadline, progress=progress,
            llm_timeout_s=self.settings.llm_timeout_s)
        ctx.timings_ms["data_load"] = round((time.perf_counter() - t0) * 1000, 2)
        ctx.state["provider_info"] = info
        return ctx

    def _report(self, req: AnalyzeRequest, ctx: RequestContext) -> AnalysisReport:
        info = ctx.state["provider_info"]
        f = ctx.frame
        data = DataWindow(provider=info.provider, source=info.source, synthetic=info.synthetic,
                          license_note=info.license_note, rows_used=len(f.df),
                          first_date=f.df.index[0].date(), last_date=f.df.index[-1].date(),
                          rows_dropped_after_cutoff=f.rows_dropped_after_cutoff,
                          cutoff=f.cutoff, cutoff_enforced=True)
        routed = ctx.state.get("factor_routed", [])
        cons = float(ctx.state.get("factor_consensus", 0.0))
        fe = FactorEvidence(
            manifest_sha256=self.manifest.sha256, manifest_records=len(self.manifest.records),
            frozen=True, evaluated=len(ctx.state.get("factor_hits", [])),
            top_k=req.options.factor_top_k, consensus=round(cons, 6), stance=stance(cons),
            top=[FactorHit(name=self.manifest.public_name(h.record),
                           expr="withheld" if self.manifest.private else h.record.expr, ir=h.record.ir,
                           value=round(h.value, 8), z=round(h.z, 4),
                           direction="bullish" if h.z >= 0.5 else
                           ("bearish" if h.z <= -0.5 else "neutral")) for h in routed])
        hits = ctx.state.get("memory_hits", [])
        mem = MemoryReport(
            policy=EpisodeStore.POLICY, isolated_per_request=True,
            admitted=len(ctx.episodes.episodes),
            rejected_unmatured=ctx.episodes.rejected_unmatured,
            hits=[MemoryHit(episode_id=h.episode.episode_id, asset=h.episode.asset,
                            decision_date=h.episode.decision_date,
                            horizon_end=h.episode.horizon_end, regime=h.episode.regime,
                            action=h.episode.action, net_return=h.episode.net_return,
                            layer=h.layer, score=round(h.score, 6),
                            origin=h.episode.origin) for h in hits],
            all_hits_matured_before_as_of=all(h.episode.horizon_end < ctx.as_of for h in hits),
            prior=round(float(ctx.state.get("memory_prior", 0.0)), 6))
        decision = ctx.state["decision"]
        gate = ctx.state["gate"]
        debate = ctx.state.get("debate")
        risk = ctx.state.get("risk", {})
        risks = [f"RiskController: {x}" for x in risk.get("risk_factors", [])]
        if risk.get("recommendation") in ("avoid", "reduce_size"):
            risks.append(f"RiskController recommendation: {risk['recommendation']}")
        if debate is not None and decision.action == "buy" and debate.verdict == "bearish":
            risks.append("Bull/Bear debate verdict is bearish while the proposal is BUY")
        if debate is not None and decision.action == "sell" and debate.verdict == "bullish":
            risks.append("Bull/Bear debate verdict is bullish while the proposal is SELL")
        for d in ctx.shared.detect_disagreements():
            risks.append(f"Shared-memory disagreement: {d}")
        if info.synthetic:
            risks.append("Input series is synthetic; the decision has no market meaning")
        risks += gate.overrides
        return AnalysisReport(
            request_id=ctx.request_id, api_version=API_VERSION, mode=req.mode,
            ticker=req.ticker, as_of_date=req.as_of_date,
            created_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            data=data, agents=ctx.messages, debate=debate, factor_evidence=fe, memory=mem,
            regime=gate, decision=decision, risks=risks, versions=self.versions(req.mode),
            timings_ms=ctx.timings_ms, warnings=ctx.warnings)


def error_payload(e: StudioError, rid: str) -> Dict[str, Any]:
    return {"error": {"code": e.code, "message": e.message, "request_id": rid,
                      "stage": e.stage, "details": e.details}}
