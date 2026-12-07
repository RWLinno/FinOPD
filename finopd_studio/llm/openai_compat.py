"""OpenAI-compatible chat-completions client (vLLM, SGLang, LM Studio, hosted APIs).

Configured only through env vars (see config.py). The API key is held in memory and
never logged or echoed in reports. Uses `httpx` directly to avoid a hard dependency on
the `openai` SDK.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import List, Tuple

import httpx

from ..errors import ProviderError
from .base import LLMResult

_JSON_RE = re.compile(r"\{.*\}", re.S)


class OpenAICompatProvider:
    name = "openai_compat"

    def __init__(self, base_url: str, api_key: str, model: str, lora_path: str = "",
                 default_timeout_s: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.model = model or ""
        self.lora_path = lora_path
        self.default_timeout_s = default_timeout_s

    def readiness(self) -> Tuple[bool, List[str]]:
        reasons = []
        if not self.base_url:
            reasons.append("OPENAI_BASE_URL / FINOPD_LLM_BASE_URL not set")
        if not self.model:
            reasons.append("model name not set (FINOPD_LLM_MODEL / OPENAI_MODEL)")
        if self.lora_path and not Path(self.lora_path).exists():
            reasons.append("FINOPD_LORA_PATH is set but the adapter weights are missing")
        return (not reasons), reasons

    def probe(self, timeout_s: float = 3.0) -> Tuple[bool, str]:
        """Network check: GET {base}/models. Used by /healthz?probe=1 only."""
        ok, reasons = self.readiness()
        if not ok:
            return False, "; ".join(reasons)
        try:
            r = httpx.get(f"{self.base_url}/models", headers=self._headers(), timeout=timeout_s)
            r.raise_for_status()
            ids = [m.get("id") for m in r.json().get("data", [])]
            if self.model not in ids:
                return False, f"endpoint reachable but model not served (served: {ids[:5]})"
            return True, "endpoint reachable, model served"
        except Exception as e:
            return False, f"endpoint unreachable: {type(e).__name__}"

    def _headers(self):
        h = {"Content-Type": "application/json"}
        if self._api_key:
            h["Authorization"] = f"Bearer {self._api_key}"
        return h

    def complete_json(self, system: str, user: str, *, timeout_s: float) -> LLMResult:
        body = {"model": self.model, "temperature": 0.0, "max_tokens": 512,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": user}]}
        t0 = time.perf_counter()
        try:
            r = httpx.post(f"{self.base_url}/chat/completions", json=body,
                           headers=self._headers(), timeout=timeout_s)
            r.raise_for_status()
            payload = r.json()
        except httpx.TimeoutException:
            raise ProviderError(f"LLM call exceeded {timeout_s:.1f}s", stage="llm",
                                details={"timeout_s": timeout_s})
        except Exception as e:
            raise ProviderError(f"LLM call failed: {type(e).__name__}", stage="llm")
        text = payload.get("choices", [{}])[0].get("message", {}).get("content", "") or ""
        # Qwen3-style reasoning models may emit <think>...</think> before the JSON.
        text_wo_think = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
        m = _JSON_RE.search(text_wo_think)
        if not m:
            raise ProviderError("LLM reply contained no JSON object", stage="llm")
        try:
            data = json.loads(m.group(0))
        except json.JSONDecodeError:
            raise ProviderError("LLM reply JSON could not be parsed", stage="llm")
        return LLMResult(data=data, model=payload.get("model", self.model),
                         latency_ms=(time.perf_counter() - t0) * 1000, raw=text[:2000],
                         usage=payload.get("usage", {}),
                         adapter_sha256=payload.get("adapter_sha256", "")
                         if re.fullmatch(r"[0-9a-f]{64}", str(payload.get("adapter_sha256", ""))) else "")
