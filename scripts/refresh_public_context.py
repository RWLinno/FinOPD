"""Refresh government market context without credentials; usable in Pages CI."""
from __future__ import annotations
import argparse, csv, datetime as dt, io, json, time, urllib.request, zipfile
from pathlib import Path

SERIES = {
    'DGS10': ('10-year Treasury', '%'), 'DGS2': ('2-year Treasury', '%'),
    'T10Y2Y': ('10Y minus 2Y', 'pp'), 'VIXCLS': ('VIX', 'index'),
    'UNRATE': ('Unemployment', '%'), 'CPIAUCSL': ('Consumer price index', 'index'),
}
# SEC identifiers, never inferred from a company's display name.
COMPANIES = {'AAPL':320193, 'MSFT':789019, 'NVDA':1045810, 'AMZN':1018724,
             'GOOGL':1652044, 'META':1326801, 'TSLA':1318605, 'JPM':19617,
             'GS':886982, 'JNJ':200406, 'WMT':104169, 'CSCO':858877}

def download(url):
    req=urllib.request.Request(url, headers={'User-Agent':'FinOPD data research 1264532114@qq.com', 'Accept':'application/json,text/csv'})
    with urllib.request.urlopen(req,timeout=35) as response:
        raw=response.read()
        if raw.startswith(b'PK'):
            # FRED separates series with different frequencies into CSV members.
            merged={}
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                for name in archive.namelist():
                    if not name.endswith('.csv'):continue
                    for row in csv.DictReader(io.StringIO(archive.read(name).decode('utf-8-sig'))):
                        date=row.pop('observation_date',row.pop('DATE',''))
                        merged.setdefault(date,{}).update(row)
            output=io.StringIO();writer=csv.DictWriter(output,fieldnames=['observation_date',*SERIES],extrasaction='ignore');writer.writeheader()
            writer.writerows({'observation_date':date,**row} for date,row in sorted(merged.items()))
            return output.getvalue()
        return raw.decode('utf-8-sig')

def parse_macro(text, today):
    rows=list(csv.DictReader(io.StringIO(text))); result=[]
    for code,(name,unit) in SERIES.items():
        points=[]
        for row in rows:
            date=row.get('observation_date',row.get('DATE',''))
            if not date or date>today: continue
            try: value=float(row.get(code,''))
            except ValueError: continue
            points.append({'date':date, 'value':value})
        if points:
            result.append({'id':code,'name':name,'unit':unit,'value':points[-1]['value'],
                'date':points[-1]['date'],'history':points[-252:],
                'change':points[-1]['value']-points[-2]['value'] if len(points)>1 else 0,
                'source':'FRED','url':'https://fred.stlouisfed.org/series/'+code})
    return result

def parse_filings(data, symbol, today):
    recent=data.get('filings',{}).get('recent',{}); rows=[]
    for i,form in enumerate(recent.get('form',[])):
        date=recent['filingDate'][i]
        if form not in {'10-K','10-Q','8-K'} or date>today: continue
        accession=recent['accessionNumber'][i].replace('-','')
        rows.append({'symbol':symbol,'company':data.get('name',symbol),'form':form,
            'date':date,'report_date':recent['reportDate'][i],
            'url':f"https://www.sec.gov/Archives/edgar/data/{int(data['cik'])}/{accession}/{recent['primaryDocument'][i]}"})
        if len(rows)>=5:break
    return rows

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',default='pages/data/context.json');a=p.parse_args()
    path=Path(a.output);path.parent.mkdir(parents=True,exist_ok=True)
    old=json.loads(path.read_text()) if path.exists() else {}
    today=dt.datetime.now(dt.timezone.utc).date().isoformat(); failures=[]
    result={'generated_at':dt.datetime.now(dt.timezone.utc).isoformat(), 'macro':old.get('macro',[]), 'filings':old.get('filings',[])}
    try:
        text=download('https://fred.stlouisfed.org/graph/fredgraph.csv?id='+','.join(SERIES)+'&cosd=2023-01-01')
        result['macro']=parse_macro(text,today)
        if not result['macro']: raise ValueError('Empty FRED series')
    except Exception as exc:failures.append({'source':'FRED','error':type(exc).__name__})
    filings={s:[r for r in result['filings'] if r['symbol']==s] for s in COMPANIES}
    for symbol,cik in COMPANIES.items():
        try:
            data=json.loads(download(f'https://data.sec.gov/submissions/CIK{cik:010d}.json'))
            filings[symbol]=parse_filings(data,symbol,today)
        except Exception as exc:failures.append({'source':'SEC','symbol':symbol,'error':type(exc).__name__})
        time.sleep(.2)
    result['filings']=sorted([r for rows in filings.values() for r in rows],key=lambda r:r['date'],reverse=True)
    result['refresh_errors']=failures
    path.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n')
    print(json.dumps({'macro':len(result['macro']),'filings':len(result['filings']),'errors':failures,'output':str(path)}))

if __name__=='__main__':main()
