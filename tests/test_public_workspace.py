import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).parents[1]
def module(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/'scripts'/f'{name}.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def test_projection_drops_private_fields():
    m=module('export_public_workspace')
    result=m.stock_projection({'symbol':'AAPL','api_key':'secret','factor_expr':'private',
        'forecast':{'expected_return':.01,'drivers':[{'name':'private','expression':'do not publish'}]},
        'news':[{'headline':'A headline','summary':'article body','url':'https://example.com'}],
        'research':{'prompt':'private prompt','sections':[{'role':'equity','content':'private report','status':'complete'}]}})
    text=json.dumps(result)
    for secret in ['secret','private','article body']:assert secret not in text
    assert result['forecast']['expected_return']==.01

def test_macro_missing_values_and_future_observations():
    m=module('refresh_public_context')
    result=m.parse_macro('observation_date,DGS10,UNRATE\n2025-01-01,4.2,4.1\n2025-01-02,.,\n2025-01-03,4.3,\n2027-01-01,99,99\n','2026-12-08')
    assert result[0]['value']==4.3 and result[0]['date']=='2025-01-03'
    assert result[1]['value']==4.1

def test_filing_links_and_dates():
    m=module('refresh_public_context')
    d={'cik':'320193','name':'Apple','filings':{'recent':{'form':['10-K','4','8-K'],'filingDate':['2026-10-30','2026-12-01','2027-01-01'],'reportDate':['2026-09-30']*3,'accessionNumber':['0000320193-26-000123']*3,'primaryDocument':['report.htm']*3}}}
    rows=m.parse_filings(d,'AAPL','2026-12-08')
    assert len(rows)==1 and rows[0]['url']=='https://www.sec.gov/Archives/edgar/data/320193/000032019326000123/report.htm'

def test_published_records_match_original_metrics():
    published=json.loads((ROOT/'pages/data/workspace.json').read_text())
    registry=json.loads((ROOT/'experiments/registry.json').read_text())['experiments']
    for run in published['runs']:
        original=next(r for r in registry if r['id']==run['id'])
        assert run['metrics']==original['metrics']
        assert abs(run['curve'][-1]['strategy']-1-run['metrics']['total_return'])<1e-10
    assert any(r['metrics']['total_return']<0 for r in published['runs'])
    assert any(r['metrics']['total_return']>0 for r in published['runs'])
