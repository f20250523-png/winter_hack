from rail import *
import csv,sys
from fog_keyless import timestamp
OUT=DATA/'processed'
def write(name,rows,cols=None):
    OUT.mkdir(parents=True,exist_ok=True)
    with (OUT/(name+'.csv')).open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=cols or list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def rows(name):
    f=OUT/(name+'.csv')
    if not f.exists():return []
    with f.open(encoding='utf8') as stream:return list(csv.DictReader(stream))
def finished(n,d):
    f=path(n,d)
    if not f.exists():return
    r=read(f).get('data') or {}
    if str(r.get('train_number'))==n and r.get('journey_date')==d and r.get('status')=='COMPLETED' and len(r.get('stations',[]))>2:return r
def delta(s,k):
    a,b=[timestamp(s.get(x+'_'+k)) for x in ('actual','scheduled')]
    if None not in (a,b):return round(a-b,6)
def process():
    labels={r['journey_date']:r['fog_label'] for r in rows('connections')}
    runs,con=[],[]
    for f in sorted((DATA/'raw').glob('*/*.json')):
        n,d=f.parent.name,f.stem
        r=finished(n,d)
        if not r:continue
        day=str(date.fromisoformat(d)+timedelta(days=int(n=='12548')))
        for s in r['stations']:
            runs.append(dict(train=n,origin_date=d,journey_date=day,station=s['station_code'],km=s.get('distance_km'),**{k:s.get(k) for k in 'scheduled_arrival scheduled_departure actual_arrival actual_departure'.split()},delay_arr=delta(s,'arrival'),delay_dep=delta(s,'departure'),platform=s.get('platform_number'),timing_basis=s.get('timing_basis')))
        save(Path('tests/fixtures/real')/(n+'_'+d+'.json'),{'data':{k:r[k] for k in ('train_number','journey_date','status','stations')}})
        if n!='12548':continue
        other=finished('12280',day)
        if not other:continue
        a,b=([s for s in x['stations'] if s['station_code']=='AGC'] for x in (r,other))
        if len(a)!=1 or len(b)!=1:continue
        a,b=a[0],b[0]
        if delta(a,'arrival') is None or delta(b,'departure') is None:continue
        ar,dp=a['actual_arrival'],b['actual_departure']
        label=labels.get(day,'fog' if day[5:]>='12-15' or day[5:]<='02-15' else 'normal')
        con.append(dict(journey_date=day,arrival=ar,platform1=a.get('platform_number'),departure=dp,platform2=b.get('platform_number'),gap=round(timestamp(dp)-timestamp(ar),6),delay1=delta(a,'arrival'),delay2=delta(b,'departure'),fog_label=label))
    write('runs',runs,'train origin_date journey_date station km scheduled_arrival scheduled_departure actual_arrival actual_departure delay_arr delay_dep platform timing_basis'.split())
    write('connections',con,'journey_date arrival platform1 departure platform2 gap delay1 delay2 fog_label'.split())
    print(len(runs),len(con),[x['journey_date'] for x in con])
def collect():
    probe=pair(date(2025,12,18))
    batch(probe,'probe')
    old=all(finished(*x) and any(s.get('actual_arrival') for s in finished(*x)['stations']) for x in probe)
    print('last season',old)
    # December 17 already fetched outside this cache. Never request it again.
    dates=[date(2026,12,16)-timedelta(days=i) for i in range(80)]
    if old:dates=[date(2026,1,31)-timedelta(days=i) for i in range(40)]+dates
    ds=[x for x in dates if all(service(*t) for t in pair(x)) and pair(x)!=probe]
    for i in range(0,len(ds),4):
        process()
        left=min(30-len(rows('connections')),(64-usage(db())[0])//2)
        if left<=0:break
        items=[t for x in ds[i:i+min(4,left)] for t in pair(x)]
        batch(items)
        if any(path(*t).exists() and read(path(*t)).get('http')==429 for t in items):break
    process()
if __name__=='__main__':
    if '--fetch' in sys.argv:collect()
    else:process()
