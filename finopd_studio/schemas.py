"""Public API contract (v1). Treat field names here as stable; add, don't rename.

Every response model is a pydantic v2 model so that FastAPI publishes an OpenAPI
schema at /openapi.json, which the frontend types in `frontend/src/api/types.ts` mirror.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Mode = Literal["replay", "live", "offline"]
Stance = Literal["bullish", "bearish", "neutral"]
ActionT = Literal["buy", "sell", "hold"]
TICKER_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-^]{0,14}$")

DISCLAIMERS = [
    "Research prototype - not investment advice.",
    "No orders are placed; outputs are hypothetical decision suggestions.",
    "Offline mode uses a deterministic rule engine, not the trained FinOPD LoRA policy.",
    "Paper showcases are replayed from the published appendix/figures; they are "
    "illustrative and not a claim of representativeness.",
]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- request
class MemoryEpisodeIn(_Strict):
    """Client-supplied episode; admitted only if it matured strictly before as_of."""
    asset: str
    decision_date: dt.date
    horizon_end: dt.date
    regime: str = "unknown"
    action: ActionT = "hold"
    net_return: float = 0.0
    note: str = ""


class EventIn(_Strict):
    """Client-supplied point-in-time event; events dated after as_of are dropped."""
    date: dt.date
    headline: str = Field(..., max_length=300)
    sentiment: float = Field(0.0, ge=-1, le=1)
    relevance: float = Field(0.5, ge=0, le=1)
    event_type: str = "news"


class AnalyzeOptions(_Strict):
    lookback_days: int = Field(250, ge=60, le=750, description="Trading days fed to agents")
    debate_rounds: int = Field(2, ge=0, le=4)
    factor_top_k: int = Field(15, ge=1, le=50, description="Paper setting: 15")
    memory_top_k: int = Field(5, ge=0, le=20, description="Paper setting: 5")
    memory_horizon_days: int = Field(5, ge=1, le=60)
    bootstrap_memory: bool = Field(True, description="Build episodes from the request's own "
                                   "pre-cutoff history (matured only)")
    memory_episodes: List[MemoryEpisodeIn] = Field(default_factory=list, max_length=500)
    events: List[EventIn] = Field(default_factory=list, max_length=200)
    showcase_id: Optional[str] = Field(None, description="Required for mode=replay")
    timeout_s: Optional[float] = Field(None, gt=0, le=300)


class AnalyzeRequest(_Strict):
    ticker: str = Field("ANON", description="Upper-case symbol, e.g. SYNTH-A")
    as_of_date: Optional[dt.date] = Field(None, description="Decision cutoff (inclusive)")
    mode: Mode = "offline"
    options: AnalyzeOptions = Field(default_factory=AnalyzeOptions)

    @field_validator("ticker")
    @classmethod
    def _ticker(cls, v: str) -> str:
        v = v.strip().upper()
        if not TICKER_RE.match(v):
            raise ValueError("ticker must match " + TICKER_RE.pattern)
        return v

    @model_validator(mode="after")
    def _mode_fields(self) -> "AnalyzeRequest":
        if self.mode == "replay":
            if not self.options.showcase_id:
                raise ValueError("mode=replay requires options.showcase_id")
        elif self.as_of_date is None:
            raise ValueError("as_of_date is required for offline/live modes")
        return self


# ---------------------------------------------------------------- report parts
class DataWindow(BaseModel):
    provider: str
    source: str
    synthetic: bool
    license_note: str
    rows_used: int
    first_date: Optional[dt.date] = None
    last_date: Optional[dt.date] = None
    rows_dropped_after_cutoff: int = 0
    cutoff: Optional[dt.date] = None
    cutoff_enforced: bool = True


class AgentMessage(BaseModel):
    """Typed agent message (paper Eq. 1: evidence, confidence, proposal, uncertainty)."""
    agent: str
    role: str
    layer: Literal["data", "analyst", "research", "debate", "risk", "manager", "execution"]
    status: Literal["ok", "failed", "skipped"] = "ok"
    stance: Optional[Stance] = None
    confidence: float = 0.0
    summary: str = ""
    evidence: List[str] = Field(default_factory=list)
    uncertainty: str = ""
    details: Dict[str, Any] = Field(default_factory=dict)
    provider: str = "rule"
    latency_ms: float = 0.0


class DebateTurn(BaseModel):
    round: int
    speaker: Literal["bull", "bear", "judge"]
    text: str
    cites: List[str] = Field(default_factory=list)


class Debate(BaseModel):
    rounds: int
    turns: List[DebateTurn] = Field(default_factory=list)
    bull_strength: float = 0.0
    bear_strength: float = 0.0
    score: float = Field(0.0, description="(bull-bear)/(bull+bear) in [-1,1]")
    verdict: Stance = "neutral"


class FactorHit(BaseModel):
    name: str
    expr: str
    ir: float
    value: float
    z: float
    direction: Stance


class FactorEvidence(BaseModel):
    manifest_sha256: str
    manifest_records: int
    frozen: bool = True
    evaluated: int
    top_k: int
    consensus: float
    stance: Stance
    top: List[FactorHit] = Field(default_factory=list)


class MemoryHit(BaseModel):
    episode_id: str
    asset: str
    decision_date: dt.date
    horizon_end: dt.date
    regime: str
    action: ActionT
    net_return: float
    layer: Literal["short", "mid", "long"]
    score: float
    origin: Literal["bootstrap", "client", "showcase"]


class MemoryReport(BaseModel):
    policy: str
    isolated_per_request: bool = True
    admitted: int
    rejected_unmatured: int
    hits: List[MemoryHit] = Field(default_factory=list)
    all_hits_matured_before_as_of: bool = True
    prior: float = 0.0


class Channel(BaseModel):
    name: str
    direction: float
    confidence: float
    weight: float


class RegimeGate(BaseModel):
    regime: str
    regime_group: Literal["trend_or_volatile", "normal_or_calm", "not_reported"]
    trend_strength: Optional[float] = None
    volatility_percentile: Optional[float] = None
    kappa_plus: Optional[float] = None
    kappa_minus: Optional[float] = None
    nu_raw: float
    risk_multiplier: float
    nu: float
    abstained: bool
    abstention_reason: str = ""
    overrides: List[str] = Field(default_factory=list)
    channels: List[Channel] = Field(default_factory=list)


class Decision(BaseModel):
    action: ActionT
    position_pct: float = Field(..., description="Proposed exposure fraction in [0,1]")
    conviction: Optional[Literal["high", "moderate", "low"]] = Field(
        None, description="null only in replays where the paper does not report it")
    confidence: Optional[float] = None
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    rationale: str


class Versions(BaseModel):
    studio: str
    api: str
    policy: str
    engine: str
    factor_manifest_sha256: str
    llm_provider: str
    llm_model: str


class ShowcaseRef(BaseModel):
    id: str
    sources: List[Dict[str, str]]


class AnalysisReport(BaseModel):
    request_id: str
    api_version: str
    mode: Mode
    ticker: str
    as_of_date: Optional[dt.date]
    created_at: str
    data: Optional[DataWindow] = None
    agents: List[AgentMessage]
    debate: Optional[Debate] = None
    factor_evidence: Optional[FactorEvidence] = None
    memory: Optional[MemoryReport] = None
    regime: RegimeGate
    decision: Decision
    risks: List[str] = Field(default_factory=list)
    versions: Versions
    timings_ms: Dict[str, float] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
    showcase: Optional[ShowcaseRef] = None
    not_reported: List[str] = Field(default_factory=list,
                                    description="Replay only: fields the paper does not report")
    disclaimers: List[str] = Field(default_factory=lambda: list(DISCLAIMERS))


# ---------------------------------------------------------------- misc responses
class ErrorBody(BaseModel):
    code: str
    message: str
    request_id: str
    stage: Optional[str] = None
    details: Dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    error: ErrorBody


class ModeStatus(BaseModel):
    ready: bool
    reasons: List[str] = Field(default_factory=list)


class Health(BaseModel):
    status: Literal["ok"]
    version: str
    api_version: str
    modes: Dict[str, ModeStatus]
    factor_manifest: Dict[str, Any]
    data_provider: Dict[str, Any]
    disclaimer: str = DISCLAIMERS[0]


class ShowcaseSummary(BaseModel):
    id: str
    title: str
    kind: str
    summary: str
    replayable: bool
    sources: List[Dict[str, str]]


class UniverseEntry(BaseModel):
    ticker: str
    first_date: dt.date
    last_date: dt.date
    rows: int
    synthetic: bool
