"""Read-only MCP interface, using the official Python SDK (v1 compatibility line).

No shell, trading, arbitrary HTTP, or private-factor source tool is exposed.
"""
import json
import os
from pathlib import Path
from mcp.server.fastmcp import FastMCP
from .briefs import BriefStore
from .market import PROFILES, last_completed_session

mcp = FastMCP("FinOPD quant workspace")

@mcp.tool()
def market_status() -> dict:
    """Read supported markets and latest fully closed US session."""
    return {"profiles": PROFILES, "last_completed_us_session": str(last_completed_session())}

@mcp.tool()
def latest_briefs(ticker: str = "", limit: int = 6) -> list:
    """Read saved research briefs with dates, source and model-use evidence."""
    ticker = ticker.strip().upper()
    return [r for r in BriefStore().list(200) if not ticker or r["ticker"] == ticker][:max(1, min(30, limit))]

@mcp.tool()
def latest_portfolio() -> dict:
    """Read the last computed portfolio, risk estimates, model identity and dated evidence."""
    file=Path(os.environ.get('FINOPD_STATE_DIR','runtime'))/'quant_latest.json'
    if not file.exists():return {'available':False}
    r=json.loads(file.read_text());securities=[]
    for security in r['securities']:
        securities.append({k:v for k,v in security.items() if k not in ('history','policy_features')})
    return {'available':True,'stale':r['session']!=str(last_completed_session()),'session':r['session'],'calculation_id':r['calculation_id'],'parameters':r['parameters'],'portfolio':r['portfolio'],'securities':securities,'backtest':r['backtest'].get('metrics'),'benchmark':r['backtest'].get('benchmark_metrics'),'provenance':r['provenance']}

@mcp.tool()
def model_experiments() -> dict:
    """Read recorded training, validation and final evaluation metrics without private data."""
    file=Path(__file__).resolve().parents[1]/'experiments'/'registry.json'
    return json.loads(file.read_text()) if file.exists() else {'experiments':[]}

@mcp.resource("finopd://capabilities")
def capabilities() -> str:
    return json.dumps({"orders": False, "private_factor_source": False,
                       "supported_market": "US", "forecast": "empirical range, not calibrated probability"})

if __name__ == "__main__": mcp.run(transport="stdio")
