"""Read-only MCP interface, using the official Python SDK (v1 compatibility line).

No shell, trading, arbitrary HTTP, or private-factor source tool is exposed.
"""
import json
from mcp.server.fastmcp import FastMCP
from .briefs import BriefStore
from .market import PROFILES, last_completed_session

mcp = FastMCP("FinOPD research")

@mcp.tool()
def market_status() -> dict:
    """Read supported markets and latest fully closed US session."""
    return {"profiles": PROFILES, "last_completed_us_session": str(last_completed_session())}

@mcp.tool()
def latest_briefs(ticker: str = "", limit: int = 6) -> list:
    """Read saved research briefs with dates, source and model-use evidence."""
    ticker = ticker.strip().upper()
    return [r for r in BriefStore().list(200) if not ticker or r["ticker"] == ticker][:max(1, min(30, limit))]

@mcp.resource("finopd://capabilities")
def capabilities() -> str:
    return json.dumps({"orders": False, "private_factor_source": False,
                       "supported_market": "US", "forecast": "empirical range, not calibrated probability"})

if __name__ == "__main__": mcp.run(transport="stdio")
