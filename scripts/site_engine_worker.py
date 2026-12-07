"""Outbound-only bridge: claim hosted jobs, execute locally, sync real results."""
import json,os,time
from pathlib import Path
import httpx

def main():
    origin=os.environ['FINOPD_SITE_URL'].rstrip('/');local=os.environ.get('FINOPD_WORKSPACE_URL','http://127.0.0.1:8765')
    secrets=json.loads(Path(os.environ['FINOPD_SITE_CREDENTIALS']).read_text())
    headers={'Authorization':'Bearer '+secrets['backend_token'],'OAI-Sites-Authorization':'Bearer '+secrets['site_token'],'Content-Type':'application/json'}
    with httpx.Client(timeout=45) as remote,httpx.Client(timeout=30,trust_env=False) as engine:
        def sync(claim):
            snapshot=engine.get(local+'/v1/quant/status').raise_for_status().json();experiments=engine.get(local+'/v1/quant/experiments').raise_for_status().json()
            return remote.post(origin+'/_engine/sync',headers=headers,json={'snapshot':snapshot,'experiments':experiments,'claim':claim}).raise_for_status().json()
        def update(key,payload):remote.post(origin+'/_engine/jobs/'+key,headers=headers,json=payload).raise_for_status()
        while True:
            try:
                job=sync(True).get('job')
                if job:
                    key=job['id']
                    try:
                        response=engine.post(local+'/v1/quant/calculate',json=job['request']);response.raise_for_status();local_id=response.json()['id']
                        while True:
                            result=engine.get(local+'/v1/quant/jobs/'+local_id).raise_for_status().json();result['id']=key;update(key,result)
                            sync(False)
                            if result['status'] in ('complete','failed'):break
                            time.sleep(2)
                        print(json.dumps({'job':key,'status':result['status']}),flush=True)
                    except Exception as exc:
                        update(key,{'status':'failed','stage':'failed','error':str(exc)[:300]})
                time.sleep(5)
            except Exception as exc:
                # Never include headers or credentials in operational logs.
                print(json.dumps({'bridge_error':type(exc).__name__}),flush=True);time.sleep(15)

if __name__=='__main__':main()
