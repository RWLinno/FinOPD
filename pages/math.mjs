/* Pure calculations shared by the public workbench and its acceptance tests. */
export const mean=a=>a.reduce((s,v)=>s+v,0)/Math.max(1,a.length);
export const std=a=>Math.sqrt(a.reduce((s,v)=>s+(v-mean(a))**2,0)/Math.max(1,a.length-1));
export function metrics(curve){
  if(!curve.length)return {total:0,sharpe:0,vol:0,drawdown:0};
  const e=[1,...curve.map(p=>p.value)],r=e.slice(1).map((v,i)=>v/e[i]-1);let peak=1,dd=0;
  for(const v of e){peak=Math.max(peak,v);dd=Math.max(dd,1-v/peak)}
  return {total:e.at(-1)-1,sharpe:std(r)?mean(r)/std(r)*Math.sqrt(252):0,vol:std(r)*Math.sqrt(252),drawdown:dd};
}
export function align(stocks){
  if(!stocks.length)return [];
  const maps=stocks.map(s=>new Map(s.history.map(p=>[p.date,p.close])));
  return stocks[0].history.filter(p=>maps.every(m=>Number.isFinite(m.get(p.date))&&m.get(p.date)>0))
    .map(p=>({date:p.date,prices:maps.map(m=>m.get(p.date))})).sort((a,b)=>a.date.localeCompare(b.date));
}
export function causalWeights(rows,index,mode,manual,targetVol=.15){
  const n=rows[index].prices.length,first=Math.max(1,index-60),r=[];
  for(let i=first;i<=index;i++)r.push(rows[i].prices.map((p,j)=>p/rows[i-1].prices[j]-1));
  let weights=Array(n).fill(1/n);
  if(mode==='manual')weights=manual.map(v=>Math.max(0,Number(v)||0));
  if(mode==='risk')weights=weights.map((_,j)=>1/Math.max(.005,std(r.map(x=>x[j]))));
  if(mode==='trend')weights=weights.map((_,j)=>{
    const history=rows.slice(Math.max(0,index-199),index+1).map(x=>x.prices[j]);
    const momentum=rows[index].prices[j]/rows[Math.max(0,index-60)].prices[j]-1;
    return rows[index].prices[j]>=mean(history)&&momentum>0?1/Math.max(.005,std(r.map(x=>x[j]))):0;
  });
  let total=weights.reduce((a,b)=>a+b,0);
  if(total>0&&(mode!=='manual'||total>1))weights=weights.map(v=>v/total);
  // A concentration cap leaves residual capital in cash; no leverage.
  weights=weights.map(v=>Math.min(.4,v));
  const vol=std(r.map(row=>row.reduce((s,v,j)=>s+v*weights[j],0)))*Math.sqrt(252);
  if(vol>targetVol&&mode!=='manual')weights=weights.map(v=>v*targetVol/vol);
  return weights;
}
export function simulate(stocks,{mode='risk',manual=[],sessions=252,feeBps=12.5,targetVol=.15,rebalance=21}={}){
  const rows=align(stocks),n=stocks.length,feeRate=Math.max(0,feeBps)/1e4;
  if(rows.length<65||n<1)return {curve:[],error:'history'};
  const start=Math.max(60,rows.length-sessions);let cash=1,shares=Array(n).fill(0),pending=null,fees=0,trades=0,latest=Array(n).fill(0),turnover=0;
  const curve=[];
  for(let i=start;i<rows.length;i++){
    const price=rows[i].prices;let equity=cash+shares.reduce((s,q,j)=>s+q*price[j],0);
    if(pending){
      const old=shares.map((q,j)=>q*price[j]);let fee=0,desired=[];
      for(let k=0;k<12;k++){desired=pending.map(w=>w*(equity-fee));fee=desired.reduce((s,v,j)=>s+Math.abs(v-old[j])*feeRate,0)}
      turnover+=desired.reduce((s,v,j)=>s+Math.abs(v-old[j]),0);fees+=fee;
      shares=desired.map((v,j)=>v/price[j]);cash=equity-fee-desired.reduce((a,b)=>a+b,0);latest=pending;pending=null;trades++;
    }
    if((i-start)%rebalance===0&&i<rows.length-2)pending=causalWeights(rows,i,mode,manual,targetVol);
    if(i===rows.length-1){const value=shares.reduce((s,q,j)=>s+q*price[j],0);fees+=value*feeRate;cash+=value*(1-feeRate);shares.fill(0)}
    equity=cash+shares.reduce((s,q,j)=>s+q*price[j],0);curve.push({date:rows[i].date,value:equity});
  }
  const returns=[];for(let i=Math.max(1,rows.length-252);i<rows.length;i++)returns.push(rows[i].prices.map((p,j)=>p/rows[i-1].prices[j]-1));
  const covariance=stocks.map((_,j)=>stocks.map((_,k)=>mean(returns.map(r=>(r[j]-mean(returns.map(x=>x[j])))*(r[k]-mean(returns.map(x=>x[k])))))));
  const correlation=covariance.map((row,j)=>row.map((v,k)=>v/Math.max(1e-12,Math.sqrt(covariance[j][j]*covariance[k][k]))));
  let seed=42;const rand=()=>{seed=(1664525*seed+1013904223)>>>0;return seed/4294967296};
  const scenarios=Array.from({length:1024},()=>{
    const start=Math.floor(rand()*Math.max(1,returns.length-4));let total=1;
    for(let i=start;i<Math.min(start+5,returns.length);i++)total*=1+returns[i].reduce((s,v,j)=>s+v*latest[j],0);
    return total-1;
  }).sort((a,b)=>a-b);
  return {curve,metrics:metrics(curve),weights:latest,fees,trades,turnover,correlation,scenarios,
    var95:-scenarios[Math.floor(.05*scenarios.length)],cvar95:-mean(scenarios.slice(0,Math.ceil(.05*scenarios.length))),
    start:curve[0].date,end:curve.at(-1).date,observations:curve.length};
}
export function monthly(curve,key='value'){
  let previous=1;const months=new Map();for(const p of curve)months.set(p.date.slice(0,7),p[key]);
  return [...months].map(([date,value])=>{const result={date,value:value/previous-1};previous=value;return result});
}
export function valuation(price,pe,growth,terminalPE,discount,years=3){
  if(!(price>0&&pe>0&&discount>-1))return null;
  const eps=price/pe, future=eps*(1+growth)**years*terminalPE, fair=future/(1+discount)**years;
  return {eps,future,fair,upside:fair/price-1};
}
