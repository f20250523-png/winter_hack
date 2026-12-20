"""Offline timetable and live-snapshot tests for the two warning screens."""
from datetime import datetime
import json
from pathlib import Path

import pytest

import fog_keyless as f
import serve


DATA = Path(__file__).resolve().parents[1] / 'data'
DAY = '2026-12-22'  # Tuesday in IST
NEXT = '2026-12-23'


def time(clock):
    return f.timestamp(f'{DAY}T{clock}:00+05:30')


def train(number, dep, **kw):
    return dict(number=number, dep=dep, **kw)


def test_midnight_weekdays_extra_and_next_run():
    calls = []

    def search(a, b, day):
        calls.append((a, b, day))
        return dict(trains=[
            train('12345', '00:55', days=['Wed']),
            train('12346', '00:30', days=['TUE']),
            train('12347', '00:12'),  # ready at 00:12
            train('12348', '00:15'),  # walk fits, risk still too high
            train('12349', '00:44', arr='01:23'),
            train('12349', '00:44'),
            train('12350', '01:10'), train('12351', '01:25'),
            train('12352', '24:05'), train('12353', '23:59')])

    a = serve.alternatives(dict(base=time('23:47'), before=time('23:18')),
                           time('23:20'), 10, 'AGC', 'GWL', ('12345', DAY), search=search)
    assert calls == [('AGC', 'GWL', DAY), ('AGC', 'GWL', NEXT)]
    assert a['ready'].startswith(NEXT+'T00:12') and a['walk'] == 25
    assert [t['number'] for t in a['options']] == ['12349', '12345', '12350']
    first = a['options'][0]
    assert first['arrival'].startswith(NEXT+'T01:23')
    assert first['risk'] == pytest.approx(f.risk(time('23:47'), time('00:44')+1440, 'unknown',
                                                before=time('23:18'), extra=10))


def test_all_eligible_scored_strict_threshold(monkeypatch):
    scores = iter([.15, .1499, .04, .06, .001])
    called = []

    def classify(base, dep, *args, **kwargs):
        called.append(dep)
        return dict(state='LOW_RISK', p_last=next(scores))

    monkeypatch.setattr(f, 'classify', classify)
    rows = [train('11111', '12:15'), train('22222', '12:45')]
    rows += [train(str(30000+i), f'13:0{i}') for i in range(5)]
    a = serve.alternatives(dict(arrived=time('12:00')), time('12:01'), 0, 'AGC', 'GWL',
                           ('22222', DAY), search=lambda a,b,d: dict(trains=rows if d==DAY else []))
    assert called == [time(f'13:0{i}') for i in range(5)]
    assert [t['number'] for t in a['options']] == ['30001', '30002', '30003']


def test_real_route_exact_station_and_overnight_arrival(monkeypatch):
    body = json.loads((DATA / 'routes/CNB-NDLS/2026-12-22.json').read_text())
    monkeypatch.setattr(serve, 'lookup', lambda *args: body)
    trains = serve.trains_between('CNB', 'NDLS', DAY)['trains']
    assert trains and {t['number'] for t in trains}.isdisjoint({'22437', '12225'})
    assert serve.trains_between('CNB', 'NDLS', NEXT)['note']  # mismatched date
    a = serve.alternatives(dict(arrived=time('00:00')), time('00:01'), 0, 'CNB', 'NDLS', ('99999', DAY))
    assert a['options'] and a['missing_days'] == [NEXT]
    assert all(t['risk'] < .15 for t in a['options'])
    late = serve.alternatives(dict(arrived=time('21:00')), time('22:30'), 0, 'CNB', 'NDLS',
                              ('99999', DAY), search=lambda *args: dict(trains=[
                                  train('33333', '22:25'), train('44444', '23:30', minutes=150)]))
    assert late['options'][0]['arrival'].startswith(NEXT+'T02:00')


def freeze(monkeypatch, clock):
    monkeypatch.setattr(serve, 'live_reader', lambda *args: None)
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat(clock+'+05:30').astimezone(tz)
    monkeypatch.setattr(serve, 'datetime', Clock)
    monkeypatch.setenv('RAILCORE_KEY', 'offline')


def test_real_agra_miss_uses_actual_arrival(monkeypatch):
    freeze(monkeypatch, '2025-01-02T11:26:00')
    monkeypatch.setattr(f, 'get_run', lambda run, key: json.loads(
        (DATA / 'raw' / run[0] / (run[1]+'.json')).read_text()))
    def search(a, b, d):
        assert (a,b) == ('AGC', 'GWL')
        return dict(trains=[train('11111', '10:30'), train('22222', '11:41'),
                            train('33333', '11:58')] if d=='2025-01-02' else [])
    monkeypatch.setattr(serve, 'trains_between', search)
    res = serve.check(dict(t1=['12548'], t2=['12002'], date=['2025-01-02'], extra=['5']))
    assert res['state'] == 'MISSED'
    a = res['alternatives']
    assert a['ready'].startswith('2025-01-02T11:45:35')
    assert [t['number'] for t in a['options']] == ['33333']


def test_live_anchor_and_lookup_failure_do_not_erase_warning(monkeypatch):
    freeze(monkeypatch, DAY+'T10:00:00')
    def snapshot(run, key):
        rows = ([dict(station_code='JP', scheduled_departure=serve.iso(time('09:10')),
                      actual_departure=serve.iso(time('09:59'))),
                 dict(station_code='AGC', scheduled_arrival=serve.iso(time('09:45')))]
                if run[0]=='12548' else
                [dict(station_code='AGC', scheduled_departure=serve.iso(time('10:38'))),
                 dict(station_code='GWL')])
        return dict(data=dict(train_number=run[0], journey_date=run[1], stations=rows,
                              last_reported_at=serve.iso(time('09:59'))))
    monkeypatch.setattr(f, 'get_run', snapshot)
    q = dict(t1=['12548'], t2=['12280'], date=[DAY])
    monkeypatch.setattr(serve, 'trains_between', lambda a,b,d: dict(trains=[
        train('11111','10:40'), train('22222','11:15')] if d==DAY else []))
    res = serve.check(q)
    assert res['state'] == 'AT_RISK'
    assert res['alternatives']['ready'].startswith(DAY+'T10:49')
    assert [t['number'] for t in res['alternatives']['options']] == ['22222']
    def offline(*args):
        raise TimeoutError
    monkeypatch.setattr(serve, 'trains_between', offline)
    failed = serve.check(q)
    assert failed['state'] == 'AT_RISK' and failed['p_last'] == res['p_last']
    assert failed['alternatives']['missing_days'] == [DAY, NEXT]


def test_unverified_arrival_and_no_matching_options():
    for model in [{}, dict(base=time('11:00'), before=time('09:00'), stale1=True)]:
        a = serve.alternatives(model, time('10:00'), 0, 'AGC', 'GWL', ('12345',DAY),
                               search=lambda *args: pytest.fail('no reliable arrival'))
        assert a['reason'] == 'inbound' and not a['options']
    a = serve.alternatives(dict(arrived=time('09:00')), time('10:00'), 0, 'AGC', 'GWL',
                           ('12345',DAY), search=lambda *args: dict(trains=[]))
    assert a['options'] == a['missing_days'] == []


def test_offline_demo_screens(monkeypatch):
    monkeypatch.setattr(serve, 'lookup', lambda *args: pytest.fail('demo used network'))
    for case in ('risk', 'missed'):
        options = serve.demo(case)['alternatives']['options']
        assert len(options) == 3 and all(t['risk'] < .15 for t in options)
    for case in ('low', 'watch', 'unknown', 'departed', 'error'):
        assert 'alternatives' not in serve.demo(case)


@pytest.fixture
def snapshots():
    return json.loads((DATA.parent / 'tests/fixtures/real/agc_predictions_2026-12-20.json').read_text())


REPLAY = f.timestamp('2026-12-20T13:00:00+05:30')


def test_real_live_agc_reversal(snapshots):
    _, model = serve.trip_times(snapshots['11078'], snapshots['20424'], 'AGC', REPLAY)
    def search(a,b,d):
        return dict(trains=[train('19326','14:00'), train('20424','14:20')]
                    if d == '2026-12-20' else [])
    args = model, REPLAY, 0, 'AGC', 'GWL', ('12280','2026-12-20')
    assert not serve.alternatives(*args, search=search)['options']
    a = serve.alternatives(*args, search=search, live=lambda n,d:snapshots[n])
    assert a['ready'].startswith('2026-12-20T14:48:39')
    first, second = a['options']
    assert first['number'] == '20424' and first['departure'][11:19] == '15:40:55'
    assert first['arrival'][11:19] == '17:04:29'
    assert second['number'] == '19326' and second['departure'][11:19] == '16:08:09'
    assert all(t['live'] and t['risk'] < f.WATCH for t in a['options'])
    assert all(t['relies_on_delay'] for t in a['options'])
    assert a['expires'][11:19] == '13:03:39'
    assert not a['missing_days']


@pytest.mark.parametrize('case', ['departed','cancelled','stale','skipped','recovered'])
def test_do_not_rely_on_unusable_delay(snapshots, case):
    r = snapshots['20424']['data']
    if case == 'departed':
        r['stations'][0]['has_departed'] = True
    elif case == 'cancelled':
        r['status'] = 'CANCELLED'
    elif case == 'skipped':
        r['stations'][1]['is_stopping'] = False
    elif case == 'stale':
        r['freshness']['state'] = 'stale'
    else:
        r['stations'][0]['etd'] = serve.iso(REPLAY + 104)
    model = dict(base=REPLAY + 94, before=REPLAY-1)
    result = serve.alternatives(model, REPLAY, 0, 'AGC', 'GWL', ('12280','2026-12-20'),
                                search=lambda a,b,d: dict(trains=[train('20424','14:20')]
                                                          if d=='2026-12-20' else []),
                                live=lambda n,d:snapshots[n])
    assert result['options'] == []


def test_origin_cache_and_live_budget(monkeypatch, snapshots):
    import copy
    calls = []
    monkeypatch.setattr(serve, '_cache', lambda: dict(entries={}))
    def lookup(name, path, params, ttl):
        calls.append(params['date'])
        body = copy.deepcopy(snapshots['11078'])
        if params['date']=='2026-12-20':
            body['data']['journey_date'] = params['date']
            body['data']['stations'][-1]['scheduled_departure'] = '2026-12-21T14:10:00+05:30'
        return body
    monkeypatch.setattr(serve, 'lookup', lookup)
    read = serve.live_reader('AGC', REPLAY)
    assert read('11078','2026-12-20') == snapshots['11078']
    assert calls == ['2026-12-20', '2026-12-19']
    for i in range(10):
        read(str(70000+i),'2026-12-20')
    assert len(calls) == 4


def test_live_stop_and_cache(monkeypatch, snapshots):
    entry = dict(at=serve.time.time(), data=snapshots['11078'])
    monkeypatch.setattr(serve, '_cache', lambda: dict(entries={'live:11078:2026-12-19':entry}))
    calls = []
    def lookup(name, *args):
        calls.append(name)
        return entry['data'] if name=='live:11078:2026-12-19' else dict(error='HTTP',code=429)
    monkeypatch.setattr(serve, 'lookup', lookup)
    read = serve.live_reader('AGC', REPLAY)
    assert read('11078','2026-12-20') == snapshots['11078']
    assert read('20424','2026-12-20') is None
    assert read('19326','2026-12-20') is None
    assert calls == ['live:20424:2026-12-20']


def test_warning_with_cached_real_alternatives(monkeypatch, snapshots):
    # Synthetic tight original booking, recorded inbound and replacement trains.
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromtimestamp(REPLAY*60, tz)
    monkeypatch.setattr(serve, 'datetime', Clock)
    monkeypatch.setenv('RAILCORE_KEY','offline')
    day = '2026-12-20'
    booked = dict(data=dict(train_number='99999', journey_date=day, last_reported_at=serve.iso(REPLAY-1),
                            stations=[dict(station_code='AGC',scheduled_departure=serve.iso(REPLAY+95)),
                                      dict(station_code='GWL')]))
    monkeypatch.setattr(f,'get_run',lambda run,key: snapshots['11078'] if run[0]=='11078' else booked)
    entries = {f'live:{n}:{day}':dict(at=serve.time.time(),data=snapshots[n]) for n in ('19326','20424')}
    monkeypatch.setattr(serve,'_cache',lambda: dict(entries=entries))
    monkeypatch.setattr(serve,'lookup',lambda *args: pytest.fail('unexpected network lookup'))
    monkeypatch.setattr(serve,'trains_between',lambda a,b,d: dict(trains=[
        train('19326','14:00'),train('20424','14:20')] if d == day else []))
    result = serve.check(dict(t1=['11078'],t2=['99999'],date=[day],route=['FDB,AGC,GWL']))
    assert result['state']=='AT_RISK'
    assert [t['number'] for t in result['alternatives']['options']]==['20424','19326']
