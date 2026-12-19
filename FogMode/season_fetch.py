"""2025 only. One request per immutable cache key."""
from rail import *
from urllib.parse import urlencode
TASK='seasons2025'
def fetch(n,d,route=False):
    name='route-'+n if route else n
    p=DATA/'routes'/n/(d+'.json') if route else path(n,d)
    if p.exists():return read(p)
    c=db()
    url='https://ir.railcore.tech/v1/'
    if route:
        a,b=n.split('-')
        url+='routes/trains?'+urlencode(dict([('from',a),('to',b),('date',d),('quota','GN'),('trains','all')]))
    else:url+=f'trains/{n}/live?date={d}'
    key=os.getenv('RAILCORE_KEY') or os.getenv('RAILCORE_API_KEY')
    if not key:raise SystemExit('Missing key')
    with c:
        c.execute('begin immediate')
        if p.exists():return read(p)
        if c.execute('select count(*) from calls where train=? and origin_date=?',(name,d)).fetchone()[0]:raise SystemExit('Already attempted '+name+' '+d)
        count=c.execute('select count(*) from calls where journey=?',(TASK,)).fetchone()[0]
        if count>=80:raise SystemExit('80 calls')
        guard(c,'live',TASK,1)
        with (DATA/'plans.jsonl').open('a') as log:print(json.dumps([now().isoformat(),TASK,1,[[name,d]]]),file=log)
        attempt=c.execute("insert into calls values(?,?,?,?, 'pending',?,?,0)",(str(now().date()),'season',name,d,TASK,now().isoformat())).lastrowid
    req=Request(url,headers={'X-RailCore-Key':key,'User-Agent':'FogMode/5.1','Accept':'application/json'})
    wait=0
    try:
        try:response=build_opener(NoRedirect).open(req,timeout=18)
        except HTTPError as err:response=err
        with response as r:
            code=r.code
            raw=r.read().decode('utf8','replace').replace(key,'[redacted]')
            try:b=json.loads(raw)
            except ValueError:b={'body':raw}
            if code!=200:b['http']=code
            if code==429:
                retry=r.headers.get('Retry-After','60')
                wait=time.time()+int(retry) if retry.isdigit() else parsedate_to_datetime(retry).timestamp()
    except OSError:code,b=0,{'http':0}
    save(p,b)
    with c:c.execute('update calls set status=?,wait_until=? where rowid=?',(code,wait,attempt))
    print(count+1,name,d,code,flush=True)
    if code in (401,402,403):raise SystemExit('Access stop')
    if wait:time.sleep(max(0,wait-time.time()))
    return b
def show(n,d,s):
    r=fetch(n,d).get('data') or {}
    rows=r.get('stations',[])
    print(r.get('status'),[(x['station_code'],*[str(x.get(k,'-'))[:19] for k in ('scheduled_arrival','actual_arrival','scheduled_departure','actual_departure')]) for x in rows if x['station_code']==s],sum(bool(x.get('actual_arrival') or x.get('actual_departure')) for x in rows))
def route(n,d):
    b=fetch(n,d,True)
    print(str(b.get('data') or b.get('error'))[:1050])
