"""Runtime settings, read from environment variables only (no secrets in files)."""
from __future__ import annotations

import datetime as dt
import os
from dataclasses import dataclass, field
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent
BACKEND_DIR = PKG_DIR.parent
STUDIO_DIR = BACKEND_DIR


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass(frozen=True)
class Settings:
    # OpenAI-compatible LLM endpoint (e.g. vLLM serving Qwen3.5-9B + LoRA).
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_timeout_s: float = 30.0
    # Optional local LoRA adapter path; if set it must exist for `live` to be ready.
    lora_path: str = ""
    # Market data.
    data_dir: Path = STUDIO_DIR / "data" / "sample"
    enable_yfinance: bool = False
    # Paths.
    showcase_dir: Path = STUDIO_DIR / "showcases"
    factor_manifest: Path = PKG_DIR / "assets" / "basic_us.jsonl"
    # Request limits.
    request_timeout_s: float = 60.0
    max_lookback_days: int = 750
    # Fixed "today" for reproducible tests; empty means the server clock (UTC).
    today_override: str = ""
    cors_origins: tuple = field(default_factory=lambda: ("http://localhost:5173",
                                                         "http://127.0.0.1:5173"))

    def today(self) -> dt.date:
        if self.today_override:
            return dt.date.fromisoformat(self.today_override)
        return dt.datetime.now(dt.timezone.utc).date()

    @classmethod
    def from_env(cls) -> "Settings":
        kw = {}
        kw["llm_base_url"] = _env("FINOPD_LLM_BASE_URL") or _env("OPENAI_BASE_URL")
        kw["llm_api_key"] = _env("FINOPD_LLM_API_KEY") or _env("OPENAI_API_KEY")
        kw["llm_model"] = _env("FINOPD_LLM_MODEL") or _env("OPENAI_MODEL")
        if _env("FINOPD_LLM_TIMEOUT_S"):
            kw["llm_timeout_s"] = float(_env("FINOPD_LLM_TIMEOUT_S"))
        kw["lora_path"] = _env("FINOPD_LORA_PATH")
        if _env("FINOPD_FACTOR_MANIFEST"):
            kw["factor_manifest"] = Path(_env("FINOPD_FACTOR_MANIFEST")).expanduser()
        if _env("FINOPD_DATA_DIR"):
            kw["data_dir"] = Path(_env("FINOPD_DATA_DIR"))
        kw["enable_yfinance"] = _env("FINOPD_ENABLE_YFINANCE", "0").lower() in ("1", "true", "yes")
        if _env("FINOPD_SHOWCASE_DIR"):
            kw["showcase_dir"] = Path(_env("FINOPD_SHOWCASE_DIR"))
        if _env("FINOPD_REQUEST_TIMEOUT_S"):
            kw["request_timeout_s"] = float(_env("FINOPD_REQUEST_TIMEOUT_S"))
        kw["today_override"] = _env("FINOPD_TODAY")
        if _env("FINOPD_CORS_ORIGINS"):
            kw["cors_origins"] = tuple(o.strip() for o in _env("FINOPD_CORS_ORIGINS").split(","))
        return cls(**kw)
