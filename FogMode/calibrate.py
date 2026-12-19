"""Offline calibration from cached RailCore station events."""
import csv
import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from functools import partial
from math import exp
from pathlib import Path
from statistics import mean, median
from types import FunctionType

import fog_keyless as fog
from math2025 import GAPS, table, wilson, clock

RAW = Path('data/raw')
PROCESSED = Path('data/processed')
OUTPUT = PROCESSED/'calibration'
BASELINE = (-4, 3, 16)
VARIANTS = ('Production', 'Table', 'Re-anchor', 'Table + re-anchor', 'Naive')
ts = fog.timestamp

def load_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def write_csv(path, rows):
    if rows:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('w', newline='', encoding='utf8') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

def checkpoint(part, message):
    with Path('AGENTS.md').open('a', encoding='utf8') as file:
        file.write(f'\n### Calibration part {part}\n{message}\n')

def plans():
    seen=set()
    for day, site, season, first, second in load_json(PROCESSED/'seasons2025/plan.json'):
        key=(day,site,tuple(first or ()),tuple(second or ()))
        if key in seen:continue
        seen.add(key)
        yield day,site,season,first,second
    for site,day,n,d,m,e,period in load_json(PROCESSED/'paid60_dec19/plan.json'):
        yield day,site,'winter' if period=='winter' else 'spring',[n,d],[m,e]
    for path in sorted((RAW/'12548').glob('202[56]-*.json')):
        day=str(date.fromisoformat(path.stem)+timedelta(days=1))
        if (RAW/'12280'/(day+'.json')).exists():
            yield day,'AGC','winter',['12548',path.stem],['12280',day]

def check(spec, site, kind, old=False):
    train,origin=spec
    path=RAW/train/(origin+'.json')
    raw=load_json(path) if path.exists() else {}
    run=raw.get('data') or {}
    rows=run.get('stations') or []
    issues=[]
    events=[]
    present=expected=0
    index=None
    target=None
    last=None
    matched=[r['station_code'] for r in rows if run.get('started_at') and
             r.get('actual_departure')==run['started_at']]
    if not rows or run.get('journey_date')!=origin or str(run.get('train_number'))!=train:
        issues.append('Missing or unidentified run')
    elif (rows[0].get('scheduled_departure') or '')[:10]!=origin:
        issues.append('Origin schedule date mismatch')
    for j,row in enumerate(rows):
        code=row['station_code']
        if code==site:
            if index is not None:issues.append('Duplicate interchange')
            index=j
        for event in ('arrival','departure'):
            booked=row.get('scheduled_'+event)
            actual=row.get('actual_'+event)
            expected+=int(bool(booked))
            present+=int(bool(booked and actual))
            if old and j==0 and event=='departure' and not actual:
                actual=run.get('started_at')
            if not actual:continue
            observed=ts(actual)
            if last is not None and observed<last-1e-8:
                issues.append(f'{code} {event} reverses chronology')
            last=observed
            field=row.get('delay_'+event+'_minutes')
            if booked and field is not None and abs(observed-ts(booked)-float(field))>1.000001:
                issues.append(f'{code} {event} delay differs by >1 min')
            if booked and row.get('is_stopping') is not False:
                events.append((observed,ts(booked),code,event,j))
            if code==site and event==kind and booked and row.get('is_stopping') is not False:
                target=(observed,ts(booked),row)
    if target is None:
        issues.append(f'Missing direct interchange {kind}' if not old else f'Missing interchange {kind}')
    # The arrival fit requires the arrival and a direct departure anchor.
    if kind=='arrival' and target and not any(e[3]=='departure' and e[4]<index for e in events):
        issues.append('Missing upstream departure anchor')
    return dict(run_id=f'{train}/{origin}',site=site,kind=kind,issues=issues,
                events=events,target=target,index=index,matched=matched,present=present,expected=expected)

def audit_all():
    pairs=[]
    inbound={}
    audits={}
    connections=[]
    for day,site,season,first,second in plans():
        legs=[]
        previously=[]
        for spec,kind in [(first,'arrival'),(second,'departure')]:
            if spec is None:
                legs.append(None)
                previously.append(None)
                continue
            item=check(spec,site,kind)
            old=check(spec,site,kind,old=True)
            legs.append(item)
            previously.append(old)
            audits[item['run_id'],site,kind]=dict(run_id=item['run_id'],site=site,role=kind,
                present=item['present'],expected=item['expected'],started_at_matches=' '.join(item['matched']),
                before=' | '.join(old['issues']) or 'pass',after=' | '.join(item['issues']) or 'pass')
        a,b=legs
        if a and not a['issues']:
            inbound[a['run_id'],site]=dict(day=day,site=site,season=season,a=a,b=None)
        if first and second:
            old_ok=all(not x['issues'] for x in previously)
            after_ok=all(not x['issues'] for x in legs)
            gap=None
            if after_ok:
                gap=round(b['target'][0]-a['target'][0],6)
                pairs.append(dict(day=day,site=site,season=season,a=a,b=b))
            connections.append(dict(day=day,site=site,train1=a['run_id'],train2=b['run_id'],
                before=old_ok,after=after_ok,gap=gap,
                issues=' | '.join(f"{leg['kind']} · {issue}" for leg in legs for issue in leg['issues'])))
    dataset=list(audits.values())
    write_csv(OUTPUT/'run_audit.csv',dataset)
    write_csv(OUTPUT/'connection_audit.csv',connections)
    return list(inbound.values()),pairs,dataset,connections

def bucket(horizon):
    return '<90' if horizon<90 else '>=90'

def observations(inbound):
    result=[]
    for trip in inbound:
        a=trip['a']
        arrival,scheduled,_=a['target']
        for actual,booked,station,event,index in a['events']:
            if index>=a['index'] or event!='departure' or booked>=scheduled:continue
            horizon=round(scheduled-booked,6)
            result.append(dict(run_id=a['run_id'],train=a['run_id'].split('/')[0],
                interchange=trip['site'],year=int(trip['day'][:4]),month=int(trip['day'][5:7]),
                season=trip['season'],S=station,horizon_bucket=bucket(horizon),horizon_min=horizon,
                extra_delay=round((arrival-scheduled)-(actual-booked),6)))
    write_csv(PROCESSED/'calibration_obs.csv',result)
    return result

def empirical(rows):
    counts=Counter(r['run_id'] for r in rows)
    if len(counts)<8:return None,len(counts)
    points=sorted((r['extra_delay'],1/counts[r['run_id']]) for r in rows)
    quantiles=[]
    for cut in (.1,.5,.9):
        total=0
        for x,w in points:
            total+=w
            if total+1e-10>=cut*len(counts):
                quantiles.append(x)
                break
    if len(quantiles)!=3 or not quantiles[0]<quantiles[1]<quantiles[2]:
        return None,len(counts)
    return quantiles,len(counts)

def fit(rows,sites):
    whole,n=empirical(rows)
    def entry(values,count,fallback,name):
        return dict(quantiles=values if values is not None else fallback['quantiles'],runs=count,
                    source=name if values is not None else fallback['source'],fitted=values is not None)
    overall=entry(whole,n,dict(quantiles=BASELINE,source='production default'),'all data')
    profiles={'all':overall,'pooled':{},'approaches':{s:{} for s in sorted(sites)}}
    for h in ('<90','>=90'):
        subset=[r for r in rows if r['horizon_bucket']==h]
        values,count=empirical(subset)
        pooled=profiles['pooled'][h]=entry(values,count,overall,'pooled '+h)
        for s in sorted(sites):
            values,count=empirical([r for r in subset if r['interchange']==s])
            profiles['approaches'][s][h]=entry(values,count,pooled,f'{s} {h}')
    return profiles

def lookup(model,site,h):
    return tuple(model['approaches'].get(site,{}).get(h,model['pooled'][h])['quantiles'])

def decision_for(q):
    # Use original state rules and production risk integration with the candidate quantiles.
    decision=FunctionType(fog.classify.__code__, {**fog.classify.__globals__,
                        'risk':partial(fog.risk,q=q),'QUANTILES':q},
                        argdefs=fog.classify.__defaults__, closure=fog.classify.__closure__)
    decision.__kwdefaults__=fog.classify.__kwdefaults__
    return decision

decisions={}

def ticks(trip,gap=None):
    a,b=trip['a'],trip['b']
    arrival,scheduled,_=a['target']
    left=[e for e in a['events'] if e[4]<a['index']]
    right=[e for e in b['events'] if e[4]<b['index'] or
           (e[4]==b['index'] and e[3]=='arrival')] if b else []
    actual,booked,_=b['target'] if b else (arrival,scheduled+90,None)
    shift=0 if gap is None else scheduled+gap-booked
    booked+=shift
    actual+=shift
    now=booked-360
    while now<=actual:
        observed=[e for e in left if e[0]<=now]
        outbound=[e for e in right if e[0]+shift<=now]
        latest=observed[-1] if observed else None
        arrival_locked=arrival if arrival<=now else None
        base=scheduled+latest[0]-latest[1] if latest else None
        horizon=bucket(round(scheduled-latest[1],6)) if latest else None
        forecast=booked+max(0,outbound[-1][0]-outbound[-1][1]) if outbound else booked
        stale2=not outbound or now-outbound[-1][0]-shift>fog.TTL
        if b and b['index']==0 and now<booked:stale2=False
        yield dict(now=now,base=base,before=latest[0] if latest else None,horizon=horizon,
                   locked=arrival_locked,forecast=forecast,booked=booked,end=actual,
                   last2=outbound[-1][0]+shift if outbound else None,stale2=stale2,
                   points=[(e[1],e[0]) for e in observed if e[3]=='departure'])
        if now==actual:break
        now=min(actual,now+5)

def inputs(row,variant,profile,site):
    q=lookup(profile,site,row['horizon']) if 'Table' in variant and row['horizon'] else BASELINE
    base,before=row['base'],row['before']
    if 're-anchor' in variant.lower() and row['locked'] is None and base is not None and row['now']>base:
        base=before=row['now']
    return base,before,q
