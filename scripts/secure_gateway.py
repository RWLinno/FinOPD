"""Authenticated allowlist gateway for a private hosted workspace."""
import os,secrets
import httpx
from fastapi import FastAPI,Request
from fastapi.responses import JSONResponse,Response
import uvicorn

TOKEN=os.environ['FINOPD_BACKEND_TOKEN']
UPSTREAM=os.environ.get('FINOPD_WORKSPACE_URL','http://127.0.0.1:8765')
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)

@app.api_route('/{path:path}',methods=['GET','POST','PUT','PATCH','DELETE','OPTIONS'])
async def proxy(path:str,request:Request):
    supplied=request.headers.get('Authorization','').removeprefix('Bearer ')
    if not secrets.compare_digest(supplied,TOKEN):return JSONResponse({'error':'Unauthorized'},401)
    allowed=path in ('v1/quant/status','v1/quant/experiments','v1/quant/calculate') or (path.startswith('v1/quant/jobs/') and len(path.split('/'))==4)
    if not allowed or request.method not in ('GET','POST'):return JSONResponse({'error':'Not found'},404)
    body=bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body)>65536:return JSONResponse({'error':'Request too large'},413)
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            result=await client.request(request.method,UPSTREAM+'/'+path,content=bytes(body),headers={'Content-Type':'application/json'})
        return Response(result.content,result.status_code,headers={'Content-Type':'application/json','Cache-Control':'no-store'})
    except httpx.HTTPError:return JSONResponse({'error':'Calculation backend unavailable'},503)

if __name__=='__main__':uvicorn.run(app,host='127.0.0.1',port=8767)
