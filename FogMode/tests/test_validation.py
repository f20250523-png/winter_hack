from models.segment_runtime import Segment
from replay import *
from scripts.record_live import slots,snapshot
from score import truth,split
def test_candidate():
    m=Segment()
    r=dict(arrived=None,station='AH',anchor=0,now=10,forecast=35)
    assert m(r,5) is None
    m.add('12280','AH',40)
    m.add('12548','AH',30)
    assert m(r,5)==.5
    r['now']=31
    assert m(r,5)==1
    for _ in range(7):m.add('12548','AH',30)
    assert m(r,5) is None
    r['now']=10
    assert m(r,5)==0
def test_p5_causal():
    c,a,b=next(journeys())
    for kind in ['real','control','shift']:
        for r in replay_one(c,a,b,kind,10,15,0):
            assert all(r[k] is None or r[k]<=r['now'] for k in ['before','last2','arrived','departed','anchor'])
            if kind=='control':assert truth(r,10)==0
            if kind=='shift':assert r['booked']-r['scheduled']==10
    assert not set(split()[0])&set(split()[1])
def test_record():
    assert len(slots(date(2026,12,21)))*2+2<=60
    runs=pair(date(2026,12,18))
    assert snapshot([read(path(*r)) for r in runs],runs,datetime.fromisoformat('2026-12-19T00:10:00+05:30'))['output']['state']=='DEPARTED'
def test_p5_proxy():
    a=[(1,0,'JP','departure',True)]
    b=[(2,1,'NZM','departure',True),(20,12,'MTJ','departure',True)]
    assert inputs(a,b,30,50,18,18,0,False)['forecast']==51
    assert inputs(a,b,30,50,23,18,0,False)['forecast']==51
    assert inputs(a,b,30,50,23,23,0,False)['forecast']==58
