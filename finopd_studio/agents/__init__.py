"""Studio agent roster. See ARCHITECTURE.md for the layer diagram."""
from .analysts import ChartAnalyst, EventAnalyst, FactorAnalyst, MemoryAnalyst, PatternReasoner
from .base import StudioAgent
from .debate import run_debate
from .manager import POLICY_ID, PortfolioManager
from .risk import RiskController, RiskReflection

__all__ = ["StudioAgent", "ChartAnalyst", "PatternReasoner", "EventAnalyst", "FactorAnalyst",
           "MemoryAnalyst", "RiskController", "RiskReflection", "PortfolioManager",
           "run_debate", "POLICY_ID"]
