"""LLM provider layer: OpenAI-compatible HTTP client + deterministic rule fallback."""
from .base import LLMProvider, LLMResult
from .openai_compat import OpenAICompatProvider
from .rule import RuleProvider

__all__ = ["LLMProvider", "LLMResult", "OpenAICompatProvider", "RuleProvider"]
