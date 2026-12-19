"""Evaluate candidates offline without using test observations for fitting."""
from calibrate import *
import sys

def folds(trips,obs,sites,mode):
    periods={'Jan':'2026-01','Apr':'2026-04'}
    for trip in trips:
        if mode=='Year' and not trip['day'].startswith('2026-'):continue
        if mode in periods and not trip['day'].startswith(periods[mode]):continue
        key=trip['a']['run_id']
        train=[r for r in obs if r['run_id']!=key and (mode=='LOO' or r['year']==2025)]
        yield trip,fit(train,sites)

def flag(n):
    return 'not interpretable' if n<10 else 'interpretable'

def coverage(inbound,pairs,obs,sites,mode):
    groups=defaultdict(list)
    misses=defaultdict(set)
    for trip,_ in folds(pairs,obs,sites,mode):
        if trip['b']['target'][0]>=trip['a']['target'][0]:continue
        for r in ticks(trip):
            if r['horizon'] and r['now']<r['end'] and r['locked'] is None:
                for group in ('All',trip['site'],r['horizon'],trip['site']+' '+r['horizon']):
                    misses[group].add(trip['a']['run_id'])
    for trip,profile in folds(inbound,obs,sites,mode):
        site=trip['site']
        actual=trip['a']['target'][0]
        for row in ticks(trip):
            if row['base'] is None or row['now']>=actual:continue
            for v in VARIANTS:
                base,lower,q=inputs(row,v,profile,site)
                if v=='Naive':
                    pos=0 if actual<base else 2 if actual>base else 1
                else:
                    pit=1-exp(min(0.,fog.log_survival(actual-base,q)-fog.log_survival(lower-base,q)))
                    pos=0 if pit<.1 else 2 if pit>.9 else 1
                h=row['horizon']
                for g in ('All',site,h,site+' '+h):groups[g,v].append((trip['a']['run_id'],pos))
    for (group,v),entries in sorted(groups.items()):
        for unit in ('run','forecast'):
            chosen=entries if unit=='forecast' else list(dict(entries).items())
            n=len(chosen)
            c=Counter(x for _,x in chosen)
            m=len(misses[group])
            yield dict(check=mode,group=group,variant=v,unit=unit,n=n,distinct_runs=len(dict(entries)),
                       real_misses=m,interpretation=flag(m),below=c[0]/n,within=c[1]/n,above=c[2]/n)

def alerts(trip,profile,mode):
    a,b=trip['a'],trip['b']
    arr,sa,ar=a['target']
    dep,sd,dp=b['target']
    platform=fog.platform_band(ar.get('platform_number'),dp.get('platform_number'))
    first=dict.fromkeys(VARIANTS)
    for r in ticks(trip):
        if r['now']>=dep or r['base'] is None:continue
        for v in VARIANTS:
            if first[v] is not None:continue
            base,lower,q=inputs(r,v,profile,trip['site'])
            if v=='Naive':
                alarm=(r['locked'] if r['locked'] is not None else base)+13>r['forecast']
            else:
                if q not in decisions:decisions[q]=decision_for(q)
                result=decisions[q](base,sd,r['forecast'],r['now'],platform,before=lower,arrived=r['locked'],
                    stale1=r['now']-r['before']>fog.TTL,stale2=r['stale2'],trend=fog.trend_minutes(r['points'],sa))
                alarm=result['state']=='AT_RISK'
            if alarm:first[v]=r['now']
    for v,t in first.items():
        yield dict(check=mode,site=trip['site'],day=trip['day'],run_id=a['run_id'],variant=v,miss=int(dep<arr),
                   margin_min=round(dep-arr,6),alarm=int(t is not None),first_IST=clock(t) if t is not None else '',
                   lead_min=round(dep-t,6) if t is not None else None)

def shifted(pairs,obs,sites,mode):
    points=defaultdict(list)
    warnings=defaultdict(list)
    real=[]
    for trip,profile in folds(pairs,obs,sites,mode):
        site=trip['site']
        key=trip['a']['run_id']
        arr=trip['a']['target'][0]
        real.extend(alerts(trip,profile,mode))
        for gap in GAPS:
            replay=list(ticks(trip,gap))
            dep=replay[-1]['end']
            for transfer in (6,13,20):
                y=int(round(arr+transfer-dep,6)>0)
                original=int(round(arr+transfer-trip['b']['target'][0],6)>0)
                lead=dict.fromkeys(VARIANTS)
                for r in replay[:-1]:
                    if r['base'] is None:continue
                    for v in VARIANTS:
                        base,lower,q=inputs(r,v,profile,site)
                        p=(float(round((r['locked'] if r['locked'] is not None else base)+transfer-r['forecast'],6)>0) if v=='Naive' else
                           fog.risk(base,r['forecast'],before=lower,arrived=r['locked'],fixed=transfer,q=q))
                        for g in ('All',site):points[g,v,transfer].append((p,y,key,original))
                        if lead[v] is None and r['forecast']>r['now'] and p>=fog.HIGH:
                            lead[v]=dep-r['now']
                for v,l in lead.items():
                    for g in ('All',site):warnings[g,v,transfer].append((y,l,key,original))
    metrics=[]
    bins=[]
    for (g,v,t),cases in sorted(warnings.items()):
        rows=points[g,v,t]
        m=len({key for _,_,key,original in cases if original})
        positive=sum(y for y,*_ in cases)
        neg=len(cases)-positive
        fp=sum(not y and l is not None for y,l,*_ in cases)
        leads=[l for y,l,*_ in cases if y and l is not None]
        fn=positive-len(leads)
        metrics.append(dict(check=mode,group=g,variant=v,T=t,real_misses=m,interpretation=flag(m),
            forecasts=len(rows),scenarios=len(cases),shift_misses=positive,brier=mean((p-y)**2 for p,y,*_ in rows) if rows else None,
            false_alarms=fp,false_alarm_rate=fp/neg if neg else None,missed_warnings=fn,
            missed_warning_rate=fn/positive if positive else None,median_warning_min=median(leads) if leads else None))
        buckets=defaultdict(list)
        for p,*tail in rows:buckets[min(9,int(p*10))].append((p,*tail))
        for i in range(10):
            rs=buckets[i]
            m=len({key for _,_,key,original in rs if original})
            hits=sum(x[1] for x in rs)
            bins.append(dict(check=mode,group=g,variant=v,T=t,bin=f'{10*i}-{10*i+10}',real_misses=m,
                interpretation=flag(m),forecasts=len(rs),miss_forecasts=hits,mean_risk=mean(x[0] for x in rs) if rs else None,
                observed_wilson_95=wilson(hits,len(rs))))
    return metrics,bins,real

def gate(cov,sim,real,mode):
    base={r['unit']:r for r in cov if r['variant']=='Production' and r['group']=='All'}
    br={r['variant']:r['brier'] for r in sim if r['group']=='All' and r['T']==13}
    by=defaultdict(dict)
    for r in real:by[r['variant']][r['run_id']]=r
    for v in VARIANTS[1:-1]:
        cand=[r for r in cov if r['variant']==v and r['group']=='All']
        a=all(abs(r['within']-.8)<abs(base[r['unit']]['within']-.8) and max(r['below'],r['above'])<=.20 for r in cand)
        b=br[v]<min(br['Production'],br['Naive'])
        c=sum(r['alarm'] for r in by[v].values() if not r['miss'])<=sum(r['alarm'] for r in by['Production'].values() if not r['miss'])
        d=all(r['alarm'] and r['lead_min']>=p['lead_min'] for key,p in by['Production'].items()
              if p['miss'] and p['alarm'] for r in [by[v][key]])
        yield dict(check=mode,variant=v,coverage=a,brier=b,false_alarms=c,no_later_warning=d)

def run():
    inbound,pairs,_,_=audit_all()
    obs=observations(inbound)
    sites={x['site'] for x in inbound}
    result=defaultdict(list)
    for mode in ('LOO','Jan','Apr','Year'):
        print('Evaluating',mode,flush=True)
        cov=list(coverage(inbound,pairs,obs,sites,mode))
        metrics,bins,real=shifted(pairs,obs,sites,mode)
        gates=list(gate(cov,metrics,real,mode))
        print(gates,flush=True)
        for name,rows in [('coverage',cov),('shift_metrics',metrics),('calibration_bins',bins),('real_alerts',real),('adoption_gate',gates)]:
            result[name].extend(rows)
    for name,rows in result.items():write_csv(OUTPUT/(name+'.csv'),rows)
    if '--checkpoint' in sys.argv:
        checkpoint(4,'Completed held-out replay with both splits. Coverage, Brier, shift calibration, warnings and real outcomes are in data/processed/calibration. Origin gaps were not imputed.')

if __name__=='__main__':
    run()
