import json
from pathlib import Path
import random
import pytest
import fog_keyless as f
import serve

REAL = Path(__file__).parent / 'fixtures' / 'real'


def miss_share(*args):
    outs = serve.outcomes(*args)
    return sum(o[0] < 0 for o in outs) / len(outs)


def test_picture_matches_detector_risk():
    """The grid behind the picture must agree with f.risk() to within 3 percentage points."""
    rng = random.Random(7)
    worst = 0.
    for _ in range(600):
        band = rng.choice(list(f.BANDS))
        base = 0.
        before = rng.choice([None, rng.uniform(-60, 40)])
        depart = rng.uniform(-10, 70)
        extra = rng.choice([0., 5., 10.])
        arrived = rng.choice([None, None, None, rng.uniform(-20, 40)])
        expect = f.risk(base, depart, band, before=before, arrived=arrived, extra=extra)
        got = miss_share(base, before, arrived, depart, f.BANDS[band], extra)
        worst = max(worst, abs(got - expect))
    assert worst <= .03, worst


def test_positions_follow_p_last_exactly():
    for p in (0., .084, .234, .552, 1.):
        plan = serve.positions(0., -5., None, 25., f.BANDS['different'], 0., p)
        assert len(plan['figs']) == 100
        assert plan['counts']['p'] == 100 - round(100 * p)
        assert sum(plan['counts'].values()) == 100


def test_zones_make_sense():
    plan = serve.positions(0., None, None, 200., f.BANDS['same'], 0., None)
    assert plan['counts']['p'] == 100
    plan = serve.positions(0., 150., None, 60., f.BANDS['different'], 0., None)
    assert plan['counts']['t'] == 100 and all(x['v'] > 0 for x in plan['figs'])


def test_trip_times_on_real_journey():
    a = json.loads((REAL / '12548_2026-12-17.json').read_text())
    b = json.loads((REAL / '12280_2026-12-18.json').read_text())
    times, model = serve.trip_times(a, b, 'AGC')
    assert times['arr_actual'].startswith('2026-12-18T06:43') and times['plat1'] == '5'
    assert times['dep_actual'].startswith('2026-12-18T09:53') and times['plat2'] == '1'
    assert model['arrived'] == pytest.approx(f.timestamp(times['arr_actual']))
    assert model['depart'] is not None


@pytest.mark.parametrize('case,state', [('low', 'LOW_RISK'), ('watch', 'WATCH'), ('risk', 'AT_RISK'),
                                        ('unknown', 'UNKNOWN'), ('error', 'RUN_NOT_FOUND')])
def test_demo_states(case, state):
    res = serve.demo(case)
    assert res['state'] == state
    if state != 'RUN_NOT_FOUND':
        assert res['plan']['counts']['p'] == 100 - round(100 * res['p_last'])


def test_lookups_cache_cap_and_errors(tmp_path, monkeypatch=None):
    import io, os
    from urllib.error import HTTPError
    calls = []
    body = {'data': {'trains': [{'train_number': '12548', 'train_name': 'GARIB RATH', 'departure_time': '03:15',
                                 'arrival_time': '07:05', 'running_days': ['MON']}],
                     'results': [{'station_code': 'AGC', 'display_name': 'Agra Cantonment', 'city': 'Agra'},
                                 {'station_code': 'AF', 'display_name': 'Agra Fort', 'city': 'Agra'}],
                     'stops': [{'station_code': 'JP', 'day': 2}, {'station_code': 'AGC', 'day': 2}]}}

    class R(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): pass

    def fake(req, timeout=0):
        calls.append(req.full_url)
        assert req.get_header('X-railcore-key') == 'test-key'
        if 'denied' in req.full_url:
            raise HTTPError(req.full_url, 403, 'no', {}, None)
        return R(json.dumps(body).encode())

    old = (serve.CACHE, serve.urlopen, os.environ.get('RAILCORE_KEY'), serve.LOOKUP_CAP)
    serve.CACHE, serve.urlopen = Path(str(tmp_path)) / 'c.json', fake
    os.environ['RAILCORE_KEY'] = 'test-key'
    try:
        t = serve.trains_between('JP', 'AGC', '2026-12-21')
        assert t['trains'][0]['number'] == '12548' and len(calls) == 1
        serve.trains_between('JP', 'AGC', '2026-12-21')
        assert len(calls) == 1  # served from cache
        s = serve.stations('agra')
        assert [x['code'] for x in s['results']][:2] == ['AGC', 'AF']
        assert serve.run_day('12548', 'JP')['day'] == 2
        assert serve.stations('denied')['note'] == {'error': 'HTTP', 'code': 403}
        serve.LOOKUP_CAP = len(calls) - 1
        assert serve.trains_between('AGC', 'GWL', '2026-12-21')['note'] == {'error': 'BUDGET'}
        assert 'test-key' not in serve.CACHE.read_text()
    finally:
        serve.CACHE, serve.urlopen, serve.LOOKUP_CAP = old[0], old[1], old[3]
        if old[2] is None:
            os.environ.pop('RAILCORE_KEY', None)
        else:
            os.environ['RAILCORE_KEY'] = old[2]
