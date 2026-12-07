"""Incremental cloud publication of research data; credentials remain on the host."""
import json,os,time
from pathlib import Path
import httpx
from finopd_studio.market_hub.store import Store
from finopd_studio.market_hub.service import MarketService

def main():
    origin=os.environ['FINOPD_SITE_URL'].rstrip('/');local=os.environ.get('FINOPD_WORKSPACE_URL','http://127.0.0.1:8765');root=Path(os.environ.get('FINOPD_STATE_DIR','runtime'));store=Store(root/'market_hub.sqlite3')
    secrets=json.loads(Path(os.environ['FINOPD_SITE_CREDENTIALS']).read_text());headers={'Authorization':'Bearer '+secrets['backend_token'],'OAI-Sites-Authorization':'Bearer '+secrets['site_token'],'Content-Type':'application/json'}
    cursor=store.get('cloud_cursor',0);watch_version=store.get('cloud_watch_version',0)
    with httpx.Client(timeout=60) as remote,httpx.Client(timeout=30,trust_env=False) as engine:
        while True:
            try:
                status=engine.get(local+'/v1/market/status').raise_for_status().json();changes=store.changes(cursor,120)
                # Do not copy scan symbol arrays or internal queue request payloads.
                response=remote.post(origin+'/_engine/market/sync',headers=headers,json={'status':status,'after':cursor,'changes':changes,'jobs':status['jobs'][:20]}).raise_for_status().json()
                cursor=response['cursor'];store.set('cloud_cursor',cursor)
                if (response.get('watchlist_updated') or 0)>watch_version:
                    w=response['watchlist'];store.set('watchlist',w['symbols']);watch_version=response['watchlist_updated'];store.set('cloud_watch_version',watch_version)
                for job in response.get('jobs',[]):
                    existing=store.job(job['id'])
                    if job['status']=='cancelled':
                        if existing and existing['status'] in ('queued','running'):
                            store.update_job(job['id'],status='cancelled',message='Cancelled from workspace')
                            if existing['action']=='scan' and existing['request'].get('scope')=='all':store.set('all_scan_enabled',False)
                    elif not existing:
                        r=engine.post(local+'/v1/market/jobs',json={**job['request'],'external_id':job['id']})
                        if r.status_code>=400:
                            j=store.create_job({**job['request'],'external_id':job['id']});store.update_job(j['id'],status='failed',message='Invalid or unavailable symbol')
                time.sleep(.15 if len(changes)==120 else 4)
            except Exception as exc:
                print(json.dumps({'market_bridge_error':type(exc).__name__}),flush=True);time.sleep(10)
if __name__=='__main__':main()
