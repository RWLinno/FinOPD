// Deterministic, dependency-free hosted UI plus an authenticated persistent job queue.
import fs from 'node:fs';
import path from 'node:path';
const [input='web',output='dist/server/index.js']=process.argv.slice(2);
const mime={'.html':'text/html; charset=utf-8','.css':'text/css; charset=utf-8','.js':'application/javascript; charset=utf-8'};
const assets=Object.fromEntries(['index.html','desk.html','app.css','app.js','market.html','market.css','market.js'].map(name=>['/'+name,{body:fs.readFileSync(path.join(input,name),'utf8'),type:mime[path.extname(name)]}]));
const api=fs.readFileSync(new URL('../deploy/worker-api.js',import.meta.url),'utf8');
const market=fs.readFileSync(new URL('../deploy/market-api.js',import.meta.url),'utf8');
const source=`const assets=${JSON.stringify(assets)};
${api}
${market}
export default {async fetch(request,env){
 const url=new URL(request.url);let p=url.pathname;
 const research=await handleMarketMcp(request,env)||await handleMarket(request,env);if(research)return research;
 const response=await handleApi(request,env);if(response)return response;
 if(p==='/')p='/index.html';if(p==='/desk')p='/desk.html';if(p==='/market')p='/market.html';
 const asset=assets[p];if(!asset)return new Response('Not found',{status:404});
 return new Response(asset.body,{headers:{'Content-Type':asset.type,'Cache-Control':'no-cache','X-Content-Type-Options':'nosniff','Referrer-Policy':'same-origin','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'"}});
}};
`;
fs.mkdirSync(path.dirname(output),{recursive:true});fs.writeFileSync(output,source);
console.log(JSON.stringify({output,assets:Object.keys(assets).length,bytes:Buffer.byteLength(source)}));
