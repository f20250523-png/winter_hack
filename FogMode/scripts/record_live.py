"""Run from project root. No background scheduler."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from replay import *
def slots(day):
    if not all(service(*r) for r in pair(day)):raise ValueError('Not a service date')
    # Last observed RailCore timetable, 07:05 IST.
    start=datetime.combine(day,datetime.min.time(),IST)+timedelta(hours=4,minutes=5)
    return [start+timedelta(minutes=m) for m in [0,30,60,90,*range(120,361,10)]]
def latest(folder,n,d):
    files=sorted(folder.glob('*_'+n+'.json'))
    return read(files[-1]) if files else read(path(n,d)) if path(n,d).exists() else {}
def snapshot(bodies,runs,clock,*,previous_state=None):
    t=clock.timestamp()/60
    out=f.detect(bodies,runs,['JP','AGC','GWL'],t,previous_state=previous_state)
    a,b=[(x.get('data') or {}).get('stations',[]) for x in bodies]
    x={}
    if a and b and all(any(s['station_code']=='AGC' for s in st) for st in (a,b)):
        sa=ts(ag(a).get('scheduled_arrival'));sd=ts(ag(b).get('scheduled_departure'))
        if None not in (sa,sd):
            x=inputs(events(a,0,1),events(b,0,2),sa,sd,t,t,0,False)
            x.update(scheduled=sa,reconstructed=x['forecast'],api_eta=ts(ag(a).get('eta')),api_etd=ts(ag(b).get('etd')))
            if ag(b).get('timing_basis') in ('reported','predicted','estimated') and x['api_etd'] is not None:x['forecast']=x['api_etd']
            else:x['forecast']=sd
            if out.get('p_last') is not None:
                current=bodies[0]['data']
                pos=[s['station_code'] for s in upstream(a)]
                report=ts(current.get('last_reported_at') or (current.get('freshness') or {}).get('last_reported_at'))
                if current.get('current_station_code') in pos and report and report<=t and x['arrived'] is None:
                    x['before']=max(x['before'] or report,report)
                x.update(stale1=out['stale1'],stale2=out['stale2'])
    return dict(at=clock.isoformat(),inputs=x,output=out)
def record(day):
    j=str(day);folder=DATA/'live'/j
    folder.mkdir(parents=True,exist_ok=True)
    runs=pair(day)
    for slot in slots(day):
        event=folder/('tick-'+slot.strftime('%H%M')+'.json')
        if event.exists() or (now()-slot).total_seconds()>90:continue
        time.sleep(max(0,(slot-now()).total_seconds()))
        if usage(db(),j)[1]+2>58:break
        batch(runs,'live',j)
        bodies=[latest(folder,*r) for r in runs]
        older=sorted(p for p in folder.glob('tick-*.json') if p.name < event.name)
        previous_state=read(older[-1]).get('output',{}).get('state') if older else None
        try:log=snapshot(bodies,runs,now(),previous_state=previous_state)
        except (KeyError,ValueError,TypeError,IndexError,AttributeError,StopIteration):
            log=dict(at=now().isoformat(),inputs={},output={'state':'UNKNOWN'})
        save(event,log)
        print(log['at'],log['output'].get('p_last'),log['output']['state'],flush=True)
        if log['output']['state'] in ('DEPARTED','MISSED','DISRUPTED'):break
if __name__=='__main__':record(date.fromisoformat(sys.argv[1]))
