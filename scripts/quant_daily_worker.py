"""Refresh the real quant workspace after each completed US session."""
import json,os,time
from pathlib import Path
import httpx
from finopd_studio.market import last_completed_session,US_UNIVERSE

def main():
    origin=os.environ.get('FINOPD_WORKSPACE_URL','http://127.0.0.1:8765')
    while True:
        try:
            with httpx.Client(timeout=30,trust_env=False) as client:
                status=client.get(origin+'/v1/quant/status').raise_for_status().json()
                current=status.get('latest') or {}
                if current.get('session')!=str(last_completed_session()) and not status.get('running'):
                    request={**current.get('parameters',{}),'symbols':current.get('symbols',list(US_UNIVERSE))}
                    request['previous_weights']={s['symbol']:s.get('previous_weight',0) for s in current.get('securities',[])}
                    job=client.post(origin+'/v1/quant/calculate',json=request).raise_for_status().json()
                    print(json.dumps({'session':str(last_completed_session()),'job_id':job['id']}),flush=True)
        except Exception as exc:print(json.dumps({'error':str(exc)}),flush=True)
        time.sleep(300)

if __name__=='__main__':main()
