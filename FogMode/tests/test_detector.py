import json,math,copy
from pathlib import Path
import numpy as np
from scipy.special import ndtr,ndtri_exp,log_ndtr
import pytest
import fog_keyless as f
from rail import pair,date,guard,db,service
Z=1.2815515655446004
def test_original():f.self_test()
def test_answers():
    assert f.risk(None,15,arrived=5)==pytest.approx(1-4/70)
    for g in range(-20,81):
        assert f.risk(0,g,fixed=8)==pytest.approx(ndtr((11-g)*Z/(7 if g<11 else 13)),abs=1e-13)
    assert f.risk(0,1000)==0 # numerical underflow, unbounded support
    assert f.risk(0,7,before=0)==1
def test_mc():
    rng=np.random.default_rng(418)
    # Common random numbers, independent uniforms for transfer and arrival.
    n=10**6
    u=np.log(rng.random(n))
    walks={k:rng.triangular(*v,n) for k,v in f.BANDS.items()}
    worst=0.
    for i in range(2000):
        mode=list(walks)[i%3]
        floor=float(rng.integers(-60,100))
        gap=max(floor,0)+rng.uniform(1,52)
        extra=float(rng.uniform(0,8))
        # Invert the conditional normal survival function directly.
        z=-ndtri_exp(u+log_ndtr((3-floor)*Z/(7 if floor<3 else 13)))
        a=3+z*np.where(z<0,7/Z,13/Z)
        mc=np.mean(a+walks[mode]+extra>gap)
        worst=max(worst,abs(mc-f.risk(0,gap,mode,before=floor,extra=extra)))
    print('Worst absolute error',worst)
    assert worst<=.005
def test_properties():
    rng=np.random.default_rng(91)
    for _ in range(400):
        g,t=map(int,rng.integers([-50,-60],[230,200]))
        a,b,c=[f.risk(0,g,k,before=t) for k in f.BANDS]
        assert 0<=a<=b+1e-12 and b<=c+1e-12 and c<=1
        assert b<=f.risk(0,g-1,before=t)+1e-12
        assert b<=f.risk(0,g,before=t+1)+1e-12
        s=f.timestamp('2026-12-31T23:59:00+05:30')
        assert b==f.risk(s,s+g,before=s+t)
def test_p1_tail():
    for late in (38,45,68,90):assert 0<=f.risk(0,180,before=late)<.001
def test_p2_sequence():
    seq=[f.classify(600,610,640,570+i,before=565,stale2=s) for i,s in enumerate([False,True,True,False])]
    assert [x['state'] for x in seq]==['LOW_RISK','WATCH','WATCH','LOW_RISK']
    assert len({x['p_last'] for x in seq})==1
    assert seq[1]['p_last']<.02 and seq[1]['p_schedule']>.88
def test_p3_feed():
    assert not hasattr(f,'replay')
    assert f.age_bad({},10)
    assert f.classify(545,570,570,550,before=515,stale1=True)['state']=='WATCH'
    assert f.classify(545,570,570,550,before=550)['state']=='AT_RISK'
@pytest.mark.xfail(strict=True,reason='P2: threshold hysteresis for fresh reports remains outside the stale-warning fix')
@pytest.mark.parametrize('gaps,stale,expected',[
    ([18,20],[False,False],['AT_RISK','AT_RISK']),
    ([25,27,29],[False,False,False],['WATCH','WATCH','WATCH'])])
def test_hysteresis(gaps,stale,expected):
    assert [f.classify(0,g,g,-10+i,before=-20,stale2=s)['state'] for i,(g,s) in enumerate(zip(gaps,stale))]==expected
def test_stale_downgrade_holds_existing_warning():
    initial = f.classify(0,18,18,-10,before=-20)
    assert initial['state']=='AT_RISK'
    held = f.classify(0,40,40,-9,before=-20,stale2=True,previous_state=initial['state'])
    assert held['state']=='AT_RISK' and held['data_delayed']

def test_p4_p5_real():
    a,b=fixtures()
    ah,ag=a['data']['stations'][-2:]
    def err(s,k):return f.timestamp(s['actual_'+k])-f.timestamp(s['scheduled_'+k])
    assert err(ag,'arrival')-err(ah,'departure')==pytest.approx(-27.433333)
    assert err(b['data']['stations'][-2],'departure')==pytest.approx(23.683333)
def fixtures():
    return [json.loads(next(Path('fixtures').glob(n+'*.json')).read_text()) for n in ('12548','12280')]
def test_edges():
    a,b=fixtures()
    runs=pair(date(2026,12,18))
    def detect(x,y):return f.detect([x,y],runs,['JP','AGC','GWL'],f.timestamp('2026-12-18T14:00:00+05:30'))
    assert detect(a,b)['state']=='DEPARTED'
    assert detect({'http':404},b)['state']=='RUN_NOT_FOUND'
    assert detect({'data':None},b)['state']=='UNKNOWN'
    assert detect(a,{'data':dict(b['data'],status='CANCELLED')})['state']=='DISRUPTED'
    r=b['data']['stations']
    r[-2].pop('platform_number',None)
    assert detect(a,b)['platform']=='unknown'
    r.reverse()
    assert detect(a,b)['state']=='ROUTE_UNVERIFIED'
    r.reverse()
    r.append(r[-1])
    assert detect(a,b)['state']=='ROUTE_UNVERIFIED'
    assert f.classify(0,1,1,10,departed=1,arrived=2)['state']=='MISSED'
    assert f.classify(0,1,None,5,arrived=0)['state']=='UNKNOWN'
    b=fixtures()[1]
    s=b['data']['stations'][-2]
    s.pop('actual_departure')
    s.update(has_departed=False,etd=None,timing_basis='scheduled')
    assert f.detect([a,b],runs,['JP','AGC','GWL'],f.timestamp('2026-12-18T10:00:00+05:30'),revised=f.timestamp('2026-12-18T11:00:00+05:30'))['p_last']==0
def test_budget(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    c=db()
    guard(c,'history','',64)
    with pytest.raises(SystemExit):guard(c,'history','',65)
    with pytest.raises(SystemExit):guard(c,'live','x',61)
    assert not service('12548','2026-12-18')


def test_out_of_order_events():
    a,b=fixtures()
    a['data']['stations'][0]['actual_departure']='2026-12-18T08:00:00+05:30'
    assert f.detect([a,b],pair(date(2026,12,18)),['JP','AGC','GWL'],f.timestamp('2026-12-18T14:00:00+05:30'))['state']=='UNKNOWN'
def test_p2_refresh_gap():
    assert not f.classify(600,625,650,570,before=565,stale2=True)['refresh_train2']
