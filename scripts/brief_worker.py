"""In-app daily delivery worker. No email, chat, notification or trading credentials.

Checks for a completed US session every minute. One report per symbol/session/mode;
missing data retries later, with a visible error. Run under your process supervisor.
"""
import asyncio
import json
import os
from finopd_studio.briefs import BriefStore, generate_daily
from finopd_studio.market import last_completed_session, US_UNIVERSE
from finopd_studio.service import StudioService

async def main():
    service,store=StudioService(),BriefStore()
    mode=os.environ.get('FINOPD_DAILY_MODE','offline')
    if mode not in ('offline','live'): raise ValueError('FINOPD_DAILY_MODE must be offline or live')
    while True:
        session=str(last_completed_session())
        done={r['ticker'] for r in store.list(200) if r['session']==session
              and not r.get('synthetic') and r['analysis']['mode']==mode
              and (mode!='live' or r.get('model_used'))}
        missing=[s for s in US_UNIVERSE if s not in done]
        if missing:
            result=await generate_daily(service,store,missing,mode=mode)
            for r in result['reports']:
                if mode=='live' and not r.get('model_used'):
                    result['errors'].append({'ticker':r['ticker'],'error':'Model unavailable; retained basic brief and will retry.'})
            print(json.dumps({'session':session,'saved':len(result['reports']),'errors':result['errors']}),flush=True)
            await asyncio.sleep(900 if result['errors'] else 60)
        else: await asyncio.sleep(60)

if __name__=='__main__':asyncio.run(main())
