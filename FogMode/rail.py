"""Serial, budgeted RailCore requests. All dates IST."""
import os,json,sqlite3,time,re
from datetime import datetime,date,timedelta
from pathlib import Path
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError
from email.utils import parsedate_to_datetime
from fog_keyless import IST
HISTORY_BUDGET,LIVE_BUDGET,DAILY_CAP=64,60,90
DATA=Path('data')
def now():return datetime.now(IST)
def pair(day):
    return [('12548',str(day-timedelta(days=1))),('12280',str(day))]
def service(n,d):
    return date.fromisoformat(d).weekday() in {'12548':[0,2,3,6],'12280':range(7)}[n]
def path(n,d):return DATA/'raw'/n/(d+'.json')
def save(p,b):
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(b,ensure_ascii=False),encoding='utf8')
    tmp.replace(p)
def read(p):return json.loads(p.read_text(encoding='utf8'))
def db():
    DATA.mkdir(exist_ok=True)
    c=sqlite3.connect(DATA/'calls.sqlite',timeout=30)
    c.execute('create table if not exists calls(date,purpose,train,origin_date,status,journey,at,wait_until real)')
    return c
def usage(c,j=''):
    return [c.execute('select count(*) from calls where '+q,(v,)).fetchone()[0] for q,v in [
        ("purpose in ('history','probe') and ?=1",1),
        ("purpose='live' and journey=?",j),("date=?",str(now().date())),("substr(date,1,7)=?",str(now().date())[:7])]]
def guard(c,p,j,k):
    h,l,d,m=usage(c,j)
    if k and (d+k>DAILY_CAP or m+k>500 or (l+k>LIVE_BUDGET if p=='live' else h+k>HISTORY_BUDGET)):
        raise SystemExit('Budget stop '+str((h,l,d,m)))
    if c.execute('select count(*) from calls where status=402 and substr(date,1,7)=?',(str(now().date())[:7],)).fetchone()[0]:
        raise SystemExit('Monthly quota exhausted')
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a):return None
def batch(items,p='history',j=''):
    if p not in ('history','probe','live') or (p=='live' and not re.fullmatch(r'\d{4}-\d\d-\d\d',j)):raise ValueError(p)
    todo=[]
    for n,d in dict.fromkeys(items):
        if not service(n,d):raise ValueError(('No scheduled service',n,d))
        f=path(n,d)
        if f.exists():
            b=read(f)
            if (b.get('data') or {}).get('status')=='COMPLETED' and not b.get('http') or (p!='live' and b.get('http')==404):continue
        if p=='live' and any((DATA/'live'/j).glob('*_'+n+'.json')):
            if any((read(x).get('data') or {}).get('status')=='COMPLETED' for x in (DATA/'live'/j).glob('*_'+n+'.json')):continue
        todo.append((n,d))
    c=db()
    with (DATA/'plans.jsonl').open('a') as log:print(json.dumps([now().isoformat(),p,len(todo),todo]),file=log)
    print(p,len(todo),todo,flush=True)
    guard(c,p,j,len(todo))
    key=os.getenv('RAILCORE_API_KEY')
    if todo and not key:raise SystemExit('Missing required environment variable')
    for n,d in todo:
        until=c.execute('select max(wait_until) from calls').fetchone()[0] or 0
        time.sleep(max(0,until-time.time()))
        with c:
            c.execute('begin immediate')
            guard(c,p,j,1)
            if c.execute("select count(*) from calls where train=? and origin_date=? and status='pending'",(n,d)).fetchone()[0]:raise RuntimeError('Check pending request')
            idx=c.execute("insert into calls values(?,?,?,?, 'pending',?,?,0)",(str(now().date()),p,n,d,j,now().isoformat())).lastrowid
        url=f'https://ir.railcore.tech/v1/trains/{n}/live?date={d}'
        req=Request(url,headers={'X-RailCore-Key':key,'User-Agent':'FogMode/5.1','Accept':'application/json'})
        wait=0
        try:
            try:r=build_opener(NoRedirect).open(req,timeout=20)
            except HTTPError as exc:r=exc
            with r:
                code=r.code
                raw=r.read().decode('utf8','replace').replace(key,'[redacted]')
                try:b=json.loads(raw)
                except ValueError:b={'body':raw}
                if code!=200:b['http']=code
                if code==429:
                    retry=r.headers.get('Retry-After','60')
                    wait=time.time()+int(retry) if retry.isdigit() else parsedate_to_datetime(retry).timestamp()
        except OSError:code,b=0,{'http':0}
        stamp=now()
        cache=DATA/'live'/j/(stamp.strftime('%Y%m%dT%H%M%S%f')+'_'+n+'.json') if p=='live' else path(n,d)
        if cache.exists():save(DATA/'attempts'/f'{idx}-previous.json',read(cache))
        save(cache,b)
        if p=='live' and code==200 and (b.get('data') or {}).get('status')=='COMPLETED':save(path(n,d),b)
        with c:c.execute('update calls set status=?, wait_until=? where rowid=?',(code,wait,idx))
        print(n,d,code,(b.get('data') or {}).get('status'),len((b.get('data') or {}).get('stations',[])),flush=True)
        if code in (401,402,403):raise SystemExit('Access stop '+str(code))
        if code==429:time.sleep(max(0,wait-time.time()))
    print('usage',usage(c,j))

