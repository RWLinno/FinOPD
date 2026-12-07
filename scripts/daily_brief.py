"""Generate an in-app brief. Schedule after the US close; holidays are calendar-aware."""
import argparse
import asyncio
import json
from finopd_studio.briefs import BriefStore, generate_daily
from finopd_studio.service import StudioService
from finopd_studio.market import US_UNIVERSE

async def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tickers", nargs="+", default=US_UNIVERSE)
    p.add_argument("--mode", choices=["offline", "live"], default="offline")
    args = p.parse_args()
    result = await generate_daily(StudioService(), BriefStore(), args.tickers, args.mode)
    print(json.dumps({"reports": [{"ticker": r["ticker"], "session": r["session"], "id": r["id"]} for r in result["reports"]], "errors": result["errors"]}, indent=2))
    if result["errors"]: raise SystemExit(1)

if __name__ == "__main__": asyncio.run(main())
