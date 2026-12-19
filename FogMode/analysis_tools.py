from collections import defaultdict
from statistics import median
import numpy as np
from collect import *
from fog_keyless import timestamp as ts
def pct(xs):
    return '/'.join('%.2f'%x for x in np.percentile(xs,[10,50,90])) if len(xs) else 'NA'
def corr(x,y):
    return round(float(np.corrcoef(x,y)[0,1]),3) if len(x)>2 and np.ptp(x) and np.ptp(y) else 'NA'
def journeys():
    for c in rows('connections'):
        yield c,*[finished(n,d)['stations'] for n,d in pair(date.fromisoformat(c['journey_date']))]
def ag(st):return next(s for s in st if s['station_code']=='AGC')
def upstream(st):return st[:st.index(ag(st))]
def departures(st):
    return [s for s in upstream(st) if delta(s,'departure') is not None and s.get('is_stopping') is True]
def table(head,rs):
    return '\n|'+'|'.join(head.split())+'|\n|'+'---|'*len(head.split())+'\n'+''.join('|'+'|'.join(map(str,r))+'|\n' for r in rs)
def groups(seq,fields):
    d=defaultdict(list)
    for r in seq:d[tuple(r[k] for k in fields.split())].append(r)
    return sorted(d.items())
def track():
    seg=[];rec=[];joint=[]
    for c,a,b in journeys():
        day=c['journey_date']; fog=c['fog_label']
        joint.append(dict(fog=fog,x=float(c['delay1']),y=float(c['delay2'])))
        points=[]
        for s in upstream(a):
            kind='departure' if delta(s,'departure') is not None else 'arrival'
            v=delta(s,kind)
            if v is None:continue
            planned=ts(ag(a)['scheduled_arrival'])-ts(s['scheduled_'+kind])
            actual=ts(c['arrival'])-ts(s['actual_'+kind])
            if actual<=0:continue
            points.append(v)
            change=v-points[-3] if len(points)>=3 else v-points[-2] if len(points)>1 else None
            seg.append(dict(day=day,fog=fog,station=s['station_code'],event=kind,scheduled=planned,actual=actual,slack=planned-actual,extra=actual-planned,change=change))
        d=departures(b)
        if d:rec.append(dict(day=day,station=d[-1]['station_code'],recovery=delta(d[-1],'departure')-float(c['delay2'])))
    if seg:write('stretches',seg)
    if rec:write('recovery',rec)
    tab=[];trend=[];ah=[]
    for (s,fog),g in groups(seg,'station fog'):
        x=np.array([r['extra'] for r in g])
        tab.append([s,fog,len(g),*(round(median(r[k] for r in g),2) for k in ['scheduled','actual','slack']),pct(x),round(100*np.mean(x< -4),1),round(100*np.mean(x>16),1)])
        if s=='AH':ah.append((fog,len(g),round(-np.median(x),2),int(sum(x<0))))
        v=[r for r in g if r['change'] is not None]
        if v:
            t=[r['change'] for r in v]; y=[r['extra'] for r in v]
            cells=[]
            for sign in [1,0,-1]:
                z=[b for a,b in zip(t,y) if np.sign(a)==sign]
                cells.append(f'{len(z)} / {median(z):.2f}' if z else '0 / NA')
            trend.append([s,fog,len(v),corr(t,y),*cells])
    report='## Track and recovery\nMinutes. Scheduled, actual and slack are medians. Compare extra-delay percentiles to -4/+3/+16. Each tail target is 10%. At n=30 the standard error near 10% is about 5.5 percentage points. Smaller groups are less precise.\n'
    report+=table('Station Season n Scheduled Actual Slack P10/50/90 Below% Above%',tab)
    report+='\nTrend uses net change over up to three reports, by sign. Cells show count / median subsequent delay change.\n'+table('Station Season n Pearson Growing Flat Shrinking',trend)
    brief='AH median observed slack '+', '.join(f'{k} {m} min ({r}/{n} positive)' for k,n,m,r in ah)+'. '
    if len(ah)==2:brief+=f'Normal minus fog median {ah[1][2]-ah[0][2]:.2f} min. '
    else:brief+='No two-season comparison. '
    brief+='Calendar labels cannot establish a weather effect. '
    for (k,),g in groups(joint,'fog'):
        brief+=f"{k} AGC delay correlation {corr([r['x'] for r in g],[r['y'] for r in g])} (n={len(g)}). "
    pos=[r['recovery'] for r in rec if r['recovery']>0]
    brief+=f'12280 recovered from its last upstream stopping departure on {len(pos)}/{len(rec)} dates. Positive recovery P10/50/90 {pct(pos)} min.'
    return report+'\n'+brief+'\n',brief
