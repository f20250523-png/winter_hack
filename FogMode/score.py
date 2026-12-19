from replay import *
from math import exp
def pit(r):
    lo=r['before']-r['base']
    y=r['truth_a']-r['base']
    return 1-exp(min(0,f.log_survival(y)-f.log_survival(lo)))
def truth(r,T):return int(round(r['truth_a']+T-r['truth_d'],6)>0)
def production(r,T):
    return f.risk(r['base'],r['forecast'],before=r['before'],arrived=r['arrived'],fixed=T)
def scores(rs,candidate=None):
    stats=defaultdict(lambda:np.zeros(4))
    bins=defaultdict(lambda:np.zeros((10,3)))
    alerts={}; states={}; flaps=defaultdict(lambda:[0,0])
    pits=[];seen=0; forecasts=0;matched=0
    for r in rs:
        if r['now']>=r['truth_d']:continue
        seen+=1
        k=(r['kind'],int(r['poll']),r['drop'])
        trip=(r['day'],r['gap'])
        if r['arrived'] is None and r['base'] is None:continue
        if k in [('real',5,0),('real',0,0)] and r['arrived'] is None and r['now']<r['truth_a']:pits.append(pit(r))
        prior=states.get((k,trip))
        if prior and prior['state']=='AT_RISK' and r['stale2'] and not prior['stale2']:
            flaps[k][1]+=1
            frozen={x:prior[x] for x in 'base booked forecast now before arrived departed stale1 stale2 trend'.split()}
            frozen['stale2']=True
            if f.classify(platform=prior['platform'],**frozen)['state']=='LOW_RISK':flaps[k][0]+=1
        states[k,trip]=r
        valid=r['p'] is not None
        forecasts+=int(valid)
        for T in (6,13,20):
            y=truth(r,T)
            rec=alerts.setdefault((k,T,trip),[y,None,None])
            lead=r['truth_d']-r['now']
            if r['state']=='AT_RISK' and rec[1] is None:rec[1]=lead
            if not valid:continue
            p=production(r,T)
            if p>=.45 and rec[2] is None:rec[2]=lead
            naive=int((r['arrived'] if r['arrived'] is not None else r['base'])+T>r['forecast'])
            booked=int(r['scheduled']+T>r['booked'])
            vals=[('production',p)]
            if candidate:
                q=candidate(r,T)
                if q is not None:
                    vals.append(('segment',q))
                    if T==6 and r['arrived'] is None:matched+=1
                else:vals.append(('segment',p))
            for model,v in vals:
                key=(*k,T,model)
                stats[key]+=[1,(v-y)**2,(naive-y)**2,(booked-y)**2]
                bins[key][min(9,int(v*10))]+=[1,v,y]
    summary=[];cal=[];warn=[]
    for key,(n,b,u,v) in sorted(stats.items()):
        summary.append([*key,int(n),*(round(x/n,5) for x in (b,u,v))])
        if key[-1]=='production':
            g=[x for (k,t,_),x in alerts.items() if k==key[:3] and t==key[3]]
            for i,label in [(1,'state'),(2,'fixed')]:
                pos=sum(x[0] for x in g)
                tp=[x[i] for x in g if x[0] and x[i] is not None]
                fp=sum(1 for x in g if not x[0] and x[i] is not None)
                warn.append([*key[:4],label,len(g),f'{fp}/{len(g)-pos}',f'{pos-len(tp)}/{pos}',round(median(tp),2) if tp else 'NA'])
        for j,(count,p,y) in enumerate(bins[key]):
            cal.append([*key,f'{j*10}-{j*10+10}',int(count),round(p/count,4) if count else '-',round(y/count,4) if count else '-'])
    hist=np.histogram(pits,bins=np.linspace(0,1,11))[0]
    text=f'Pre-departure ticks {seen}, usable risk forecasts {forecasts}. Candidate eligible inbound ticks {matched}.\n\n'
    if pits:
        x=np.array(pits)
        text+=f'Arrival PIT (real runs, n={len(x)}). Below P10 {np.mean(x<.1):.1%}, above P90 {np.mean(x>.9):.1%}, central coverage {np.mean((x>=.1)&(x<=.9)):.1%}. Uniform bins expected.\n\n~~~\n'
        text+=''.join(f'{i*10:2}-{i*10+10:3}% {n:5} '+('#'*round(40*n/max(hist)))+'\n' for i,n in enumerate(hist))+'~~~\n'
    else:text+='No arrival forecasts.\n'
    text+='\nStale-only AT_RISK to LOW_RISK switches / eligible transitions '+str(sum(v[0] for v in flaps.values()))+'/'+str(sum(v[1] for v in flaps.values()))+'. No All Clear state exists.\n'
    text+='\n### Brier scores (lower is better)\n'+table('Set Poll Drop T Model n Brier Naive Schedule',summary)
    text+='\n### Warning quality by trip\nFalse positives / safe trips, unwarned / missed trips, median minutes before departure on true positives. 0/0 means unavailable. State uses production triangular transfer, fixed applies 45% to constant T.\n'+table('Set Poll Drop T Trigger Trips False Unwarned Lead',warn)
    text+='\n### Calibration\n'+table('Set Poll Drop T Model Bin% n Mean Observed',cal)
    return text,summary,warn
def split():
    dates=sorted(r['journey_date'] for r in rows('connections'))
    i=int(len(dates)*.7)
    return dates[:i],dates[i:]
if __name__=='__main__':
    train,test=split()
    s,summary,w=scores(r for r in records() if r['day'] in test)
    print(train,test,summary[:3],w[:2])
    Path('scores.md').write_text(s,encoding='utf8')

