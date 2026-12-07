"""Typed errors mapped to HTTP status codes and a stable `error.code` string."""
from __future__ import annotations

from typing import Any, Dict, Optional


class StudioError(Exception):
    http_status = 400
    code = "bad_request"

    def __init__(self, message: str, *, stage: Optional[str] = None,
                 details: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.message = message
        self.stage = stage
        self.details = details or {}


class FutureCutoffError(StudioError):
    """as_of_date is later than the server's current date: future data cannot exist."""
    http_status = 422
    code = "future_cutoff"


class DataNotFoundError(StudioError):
    http_status = 404
    code = "data_not_found"


class InsufficientHistoryError(StudioError):
    http_status = 422
    code = "insufficient_history"


class LookAheadViolation(StudioError):
    """Raised if any row dated after the cutoff reaches the agent layer (should never happen)."""
    http_status = 500
    code = "lookahead_violation"


class ModeNotReadyError(StudioError):
    http_status = 503
    code = "mode_not_ready"


class ShowcaseNotFoundError(StudioError):
    http_status = 404
    code = "showcase_not_found"


class AnalysisTimeoutError(StudioError):
    http_status = 504
    code = "analysis_timeout"


class ProviderError(StudioError):
    http_status = 502
    code = "provider_error"
