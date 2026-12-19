import math
import random
import pytest
import fog_keyless as f

@pytest.mark.parametrize('band,gap,extra,expected',[
    ('different',13,0,.642857),('different',18,0,.126984),
    ('different',10,0,.942857),('same',8,0,.166667),
    ('unknown',20,0,.246154),('different',18,5,.642857)])
def test_arrived(band,gap,extra,expected):
    assert abs(f.risk(None,gap,band,arrived=0,extra=extra,q=(-4,3,16))-expected)<=1e-6

@pytest.mark.parametrize('departure,expected',[(570,.187469),(560,.572635)])
def test_fixed(departure,expected):
    assert abs(f.risk(545,departure,fixed=13,before=None,q=(-4,3,16))-expected)<=.002

def test_invariants():
    rng=random.Random(202501)
    shift=f.timestamp('2025-12-31T23:59:00+05:30')
    for _ in range(500):
        eta=rng.randint(-100,100)
        d=rng.randint(1,180)
        lower=-rng.randint(0,120)
        extra=rng.randint(0,30)
        step=rng.randint(1,30)
        def prob(k='different',a=eta,b=d,e=extra,s=0):
            p=f.risk(a+s,b+s,k,before=lower+s,extra=e)
            assert math.isfinite(p) and 0<=p<=1
            return p
        p=prob()
        assert prob(e=extra+step)+1e-12>=p
        assert prob(a=eta+step)+1e-12>=p
        assert prob(b=d+step)<=p+1e-12
        assert prob('same')<=p+1e-12 and p<=prob('unknown')+1e-12
        assert prob(s=shift)==p==prob(s=rng.randint(-50000,50000))

def stamp(m):
    return f'2025-01-02T10:{m:02}:00+05:30'

def sample():
    a,b=[dict(train_number=str(i),journey_date='2025-01-02',
              stations=[dict(station_code=k,is_stopping=True) for k in codes])
         for i,codes in enumerate(['XABC','YBDE'])]
    a['stations'][1].update(actual_departure=stamp(5),scheduled_departure=stamp(4))
    a['stations'][2].update(actual_arrival=stamp(25),scheduled_arrival=stamp(22))
    b['stations'][1].update(actual_departure=stamp(20),scheduled_departure=stamp(19))
    return [a,b]

def state(r):
    return f.detect([{'data':x} for x in r],[(str(i),'2025-01-02') for i in range(2)],
                    list('ABD'),f.timestamp(stamp(50)))['state']

def test_missed():
    assert state(sample())=='MISSED'

@pytest.mark.parametrize('leg',[0,1])
@pytest.mark.parametrize('case',['cancelled','partial','outside','skipped'])
def test_disruptions(leg,case):
    r=sample()
    train=r[leg]
    if case=='cancelled':train['status']='CANCELLED'
    elif case=='skipped':train['stations'][2-leg]['is_stopping']=False
    else:
        start,end=(['XA','DE'] if case=='outside' else ['AB','BD'])[leg]
        train['cancellation']=dict(status='PARTIALLY_CANCELLED',from_station_code=start,to_station_code=end)
    assert state(r)==('MISSED' if case=='outside' else 'DISRUPTED')

@pytest.mark.parametrize('leg',[0,1])
def test_diverted(leg):
    r=sample()
    r[leg].update(status='DIVERTED',official_notice={'is_diverted':True})
    r[leg]['stations'][2-leg].update(station_code='Z',is_diverted=True)
    assert state(r)=='DISRUPTED'

@pytest.mark.parametrize('leg',[0,1])
@pytest.mark.parametrize('arrival',[15,25])
def test_reversed(leg,arrival):
    r=sample()
    r[0]['stations'][2]['actual_arrival']=stamp(arrival)
    r[leg]['stations'][0]['actual_departure']=stamp(42)
    assert state(r)=='UNKNOWN'



@pytest.mark.parametrize('leg',[0,1])
def test_partial_removes_interchange(leg):
    r=sample()
    r[leg]['cancellation']=dict(status='PARTIALLY_CANCELLED',from_station_code='B',to_station_code='D')
    del r[leg]['stations'][2-leg]
    assert state(r)=='DISRUPTED'


def test_warning_persists_until_fresh_or_terminal():
    start=f.classify(100,118,118,90,before=90)
    assert start['state']=='AT_RISK'
    held=f.classify(100,120,120,121,before=90,stale2=True,previous_state=start['state'])
    assert held['state']=='AT_RISK' and held['data_delayed']
    fresh=f.classify(100,145,145,122,before=120,arrived=99,previous_state=held['state'])
    assert fresh['state']=='UNKNOWN'  # upstream evidence conflicts with actual arrival
    fresh=f.classify(100,145,145,122,before=90,arrived=99,previous_state=held['state'])
    assert fresh['state']=='LOW_RISK' and not fresh.get('data_delayed')
    terminal=f.classify(100,120,120,125,before=121,departed=120,stale2=True,previous_state=held['state'])
    assert terminal['state']=='MISSED'


def test_warning_carried_through_detect():
    r=sample()
    for train in r:
        for stop in train['stations']:
            for key in ('actual_departure','actual_arrival'):
                stop.pop(key,None)
    result=f.evaluate([{'data':x} for x in r],[(str(i),'2025-01-02') for i in range(2)],
                      list('ABD'),f.timestamp(stamp(50)),previous_state='AT_RISK')
    assert result['state']=='AT_RISK' and result['data_delayed']
