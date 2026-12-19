"""Reconstruct causal observations, with outcome columns reserved for scoring."""
from analysis_tools import *
import fog_keyless as f
import random,gzip,functools
GAPS=(5,10,15,20,25,30,40,50,60)
def events(st,drop,seed):
    rng=random.Random(seed)
    out=[]
    for s in upstream(st)+[ag(st)]:
        if rng.random()<drop:continue
        for kind in ('arrival','departure'):
            if delta(s,kind) is None:continue
            out.append((ts(s['actual_'+kind]),ts(s['scheduled_'+kind]),s['station_code'],kind,s.get('is_stopping')))
    return sorted(out)
def inputs(a,b,sa,sd,t,poll,offset,control):
    left=[e for e in a if e[0]<=t]
    right=[e for e in b if e[0]+offset<=poll]
    arrived=next((e[0] for e in left if e[2]=='AGC' and e[3]=='arrival'),None)
    points=[(e[1],e[0]) for e in left if e[3]=='departure' and e[4]]
    last=left[-1] if left else None
    anchor=next((e for e in reversed(left) if e[3]=='departure' and e[4]),None)
    before=last[0] if last else None
    base=sa+last[0]-last[1] if last else None
    delay=right[-1][0]-right[-1][1] if right and not control else 0
    pred=sd+max(0,delay)
    departed=next((e[0]+offset for e in right if e[2]=='AGC' and e[3]=='departure'),None) if not control else (sd if t>=sd else None)
    return dict(base=base,before=before,arrived=arrived,departed=departed,booked=sd,forecast=pred,now=t,
        stale1=before is None or t-before>5,stale2=False if control else poll<t or not right or t-right[-1][0]-offset>5,
        trend=f.trend_minutes(points,sa),station=anchor[2] if anchor else '',anchor=anchor[0] if anchor else None,
        last2=right[-1][0]+offset if right and not control else None)
def compute(x,band):
    return f.classify(platform=band,**{k:v for k,v in x.items() if k not in ('station','anchor','last2')})
def replay_one(c,a,b,kind,gap,interval,drop):
    day=c['journey_date']
    sa,sd=ts(ag(a)['scheduled_arrival']),ts(ag(b)['scheduled_departure'])
    ar,dp=ts(c['arrival']),ts(c['departure'])
    control=kind=='control'
    offset=0 if kind=='real' else (ar if control else sa)+gap-sd
    booked=sd+offset
    end=booked if control else dp+offset
    start=sa-180
    left,right=events(a,drop,day+'a'),events(b,drop,day+'b')
    band=f.platform_band(c['platform1'],c['platform2'])
    t=start
    while t<=end:
        poll=start+((t-start)//interval)*interval
        x=inputs(left,right,sa,booked,t,poll,offset,control)
        out=compute(x,band)
        yield dict(day=day,kind=kind,gap=gap,poll=interval,drop=drop,scheduled=sa,truth_a=ar,truth_d=end,platform=band,**x,
            state=out['state'],p=out.get('p_last'),inbound=out.get('p_inbound'),schedule_risk=out.get('p_schedule'),stress=out.get('p_trend'))
        if t==end:break
        t=min(t+5,end)
def replay():
    old=f.risk
    f.risk=functools.lru_cache(50000)(old)
    count=0
    try:
        with gzip.open(OUT/'replay.csv.gz','wt',newline='') as stream:
            for c,a,b in journeys():
                for kind in ('real','shift','control'):
                    for gap in ([0] if kind=='real' else GAPS):
                        for interval,drop in ([(5,0)] if kind=='control' else [(5,0),(15,0),(30,0),(60,0),(5,.2),(5,.4)]):
                            for r in replay_one(c,a,b,kind,gap,interval,drop):
                                if not count:
                                    w=csv.DictWriter(stream,fieldnames=list(r))
                                    w.writeheader()
                                w.writerow(r)
                                count+=1
    finally:f.risk=old
    return count
def records():
    with gzip.open(OUT/'replay.csv.gz','rt') as stream:
        for r in csv.DictReader(stream):
            for k,v in r.items():
                if k not in ('day','station','platform','kind','state'):
                    r[k]=None if not v else v=='True' if v in ('True','False') else float(v)
            yield r
def errors(rs):
    buckets=defaultdict(list)
    for r in rs:
        lead=r['truth_d']-r['now']
        if r['kind']=='real' and r['poll']==5 and not r['drop'] and lead>0:
            buckets['0-30' if lead<=30 else '30-60' if lead<=60 else '60-120' if lead<=120 else '120+'].append(r['forecast']-r['truth_d'])
    return table('Lead_min n Predicted_minus_actual_P10/50/90',[(k,len(x),pct(x)) for k,x in sorted(buckets.items())])
if __name__=='__main__':
    print(replay())
    print(errors(records()))
