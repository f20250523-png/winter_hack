import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.record_live import *
from score import scores
def score(day):
    j=str(day);folder=DATA/'live'/j
    logs=[read(p) for p in sorted(folder.glob('tick-*.json'))]
    if not logs:raise SystemExit('No recorded observations')
    runs=pair(day)
    batch(runs,'live',j)
    a,b=[finished(*r) for r in runs]
    if not a or not b:raise SystemExit('Need both completed runs')
    ar=ts(ag(a['stations']).get('actual_arrival'));dp=ts(ag(b['stations']).get('actual_departure'))
    if None in (ar,dp):raise SystemExit('Actual interchange times missing')
    forecasts=[]; errors_by=defaultdict(list)
    for log in logs:
        x,out=log['inputs'],log['output']
        if not x:continue
        for k,y in [('api_eta',ar),('base',ar),('api_etd',dp),('reconstructed',dp)]:
            if x[k] is not None and x['now']<y:errors_by[k].append(x[k]-y)
        if x['now']>=ar and x['arrived'] is None and x['before'] and x['before']>ar:
            x['base']=None
        forecasts.append(dict(x,day=j,kind='real',gap=0,poll=0,drop=0,truth_a=ar,truth_d=dp,
            platform=out.get('platform','unknown'),p=out.get('p_last'),state=out['state']))
    report,_,_=scores(forecasts)
    report+=table('Predictor n Error_P10/50/90_min',[(k,len(v),pct(v)) for k,v in errors_by.items()])
    report+=f'\n{len(logs)-len(forecasts)} incomplete snapshots. Poll 0 denotes adaptive live recording.'
    (folder/'live_report.md').write_text(report,encoding='utf8')
    print(report[:900])
if __name__=='__main__':score(date.fromisoformat(sys.argv[1]))
