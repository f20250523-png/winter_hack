"""Fog Mode local page. python serve.py -> http://localhost:8765
One check per button press, no polling. Binds to 127.0.0.1 only.
RAILCORE_KEY is read by this server and never sent to the browser.
fog_keyless.py is used as is. This file adds the page, reads the interchange
times out of the same payloads, and spreads the detector's own delay and
walking-time model into 100 likely positions for the picture.
"""
import json, os, re, time
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from math import log
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse, parse_qs, urlencode
from urllib.request import Request, urlopen
from pathlib import Path
import fog_keyless as f

PAGE_FILE = Path(__file__).with_name('page.html')  # read on every request, so edits show on reload


# ---------- lookups for the trip form (station search, trains between stations, day of run) ----------
CACHE = Path(os.environ.get('FOGMODE_CACHE') or Path(__file__).with_name('data') / 'cache' / 'lookups.json')
LOOKUP_CAP = 30  # per IST day, so the 100 daily requests stay free for live checks
KNOWN = {'JP': ('Jaipur Junction', 'Jaipur'), 'AGC': ('Agra Cantt', 'Agra'), 'GWL': ('Gwalior Junction', 'Gwalior')}


def _cache():
    try:
        return json.loads(CACHE.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {'entries': {}, 'days': {}}


def _keep(db):
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE.with_suffix('.tmp')
    tmp.write_text(json.dumps(db), encoding='utf-8')
    tmp.replace(CACHE)


def lookup(name, path, params, ttl_days):
    """One cached RailCore GET. Errors come back as {'error': ...} and are never cached or counted."""
    db = _cache()
    hit = db['entries'].get(name)
    if hit and time.time() - hit['at'] < ttl_days * 86400:
        return hit['data']
    key = os.environ.get('RAILCORE_KEY')
    if not key:
        return {'error': 'SETUP'}
    today = str(datetime.now(f.IST).date())
    if db['days'].get(today, 0) >= LOOKUP_CAP:
        return {'error': 'BUDGET'}
    url = 'https://ir.railcore.tech/v1' + path + ('?' + urlencode(params) if params else '')
    req = Request(url, headers={'X-RailCore-Key': key, 'User-Agent': 'FogMode/5.1', 'Accept': 'application/json'})
    try:
        with urlopen(req, timeout=3 if path.endswith('/live') else 4 if path == '/routes/trains' else 12) as res:
            body = json.load(res)
    except HTTPError as exc:
        return {'error': 'HTTP', 'code': exc.code}
    except (URLError, TimeoutError, ValueError, OSError):
        return {'error': 'NETWORK'}
    db = _cache()
    db['days'] = {today: db['days'].get(today, 0) + 1}
    if name.startswith('live:'):
        db['entries'] = {k:v for k,v in db['entries'].items()
                         if not k.startswith('live:') or time.time()-v['at'] < 86400}
    db['entries'][name] = {'at': time.time(), 'data': body}
    _keep(db)
    return body


def stations(q):
    q = q.strip()
    if not re.fullmatch(r"[A-Za-z][A-Za-z .()'-]{0,39}", q):
        return dict(results=[])
    low = q.lower()
    found = [dict(code=c, name=n, city=city) for c, (n, city) in KNOWN.items()
             if c.lower() == low or n.lower().startswith(low) or city.lower().startswith(low)]
    note = None
    if len(q) >= 3:
        body = lookup('st:' + low, '/stations/search', {'q': q, 'limit': 8}, 30)
        if 'error' in body:
            note = body
        else:
            for x in ((body.get('data') or {}).get('results') or []):
                code = str(x.get('station_code') or '').upper()
                if re.fullmatch('[A-Z]{2,5}', code) and all(code != y['code'] for y in found):
                    found.append(dict(code=code, name=x.get('display_name') or x.get('station_name') or code,
                                      city=x.get('city') or ''))
    return dict(results=found[:8], note=note)


def trains_between(a, b, day):
    if not (re.fullmatch('[A-Z]{2,5}', a) and re.fullmatch('[A-Z]{2,5}', b)):
        return dict(trains=[], note={'error': 'INPUT'})
    date.fromisoformat(day)
    body = lookup(f'rt:{a}-{b}-{day}', '/routes/trains', {'from': a, 'to': b, 'date': day, 'match': 'station'}, 1)
    if 'error' in body:
        return dict(trains=[], note=body)
    data = body.get('data') or {}
    if data.get('journey_date', day) != day or not isinstance(data.get('trains'), list):
        return dict(trains=[], note={'error': 'TIMETABLE'})
    out = []
    for t in data['trains']:
        # Some city-level matches use a different terminal in the same city.
        if t.get('from_station_code', a) != a or t.get('to_station_code', b) != b:
            continue
        if t.get('status') == 'CANCELLED' or t.get('is_cancelled'):
            continue
        num = str(t.get('train_number') or '')
        if re.fullmatch('[0-9A-Z]{4,6}', num):
            out.append(dict(number=num, name=t.get('train_name') or '', dep=t.get('departure_time') or '',
                            arr=t.get('arrival_time') or '', days=t.get('running_days') or [],
                            minutes=t.get('duration_minutes')))
    out.sort(key=lambda t: t['dep'])
    return dict(trains=out)


def run_day(train, station):
    if not (re.fullmatch('[0-9A-Z]{4,6}', train) and re.fullmatch('[A-Z]{2,5}', station)):
        return dict(day=None)
    body = lookup('sc:' + train, f'/trains/{train}/schedule', None, 7)
    if 'error' in body:
        return dict(day=None, note=body)
    for stop in ((body.get('data') or {}).get('stops') or []):
        if stop.get('station_code') == station and isinstance(stop.get('day'), int):
            return dict(day=stop['day'])
    return dict(day=None)


def iso(m):
    return None if m is None else datetime.fromtimestamp(m * 60, f.IST).isoformat()


def ts(v):
    try:
        return f.timestamp(v)
    except (ValueError, TypeError, AttributeError):
        return None


def at_stop(body, code):
    r = (body or {}).get('data') or {}
    rows = r.get('stations') or []
    hits = [i for i, s in enumerate(rows) if s.get('station_code') == code]
    return r, rows, (hits[0] if len(hits) == 1 else None)


def trip_times(b1, b2, code, now=None):
    """Interchange times for display, plus the inputs the picture needs (minutes).
    Mirrors detect() in fog_keyless.py for base, before and departure."""
    out, model = {}, {}
    r1, rows1, j = at_stop(b1, code)
    r2, rows2, i = at_stop(b2, code)
    report = ts(r1.get('last_reported_at') or (r1.get('freshness') or {}).get('last_reported_at'))
    if j is not None:
        a = rows1[j]
        planned, base, before = ts(a.get('scheduled_arrival')), None, None
        points = []
        for row in rows1[:j]:
            for kind in ('arrival', 'departure'):
                actual, sched = ts(row.get('actual_' + kind)), ts(row.get('scheduled_' + kind))
                if actual is None:
                    continue
                before = actual if before is None else max(actual, before)
                if sched is not None and planned is not None:
                    base = planned + (actual - sched)
                    if kind == 'departure' and row.get('is_stopping') is True:
                        points.append((sched, actual))
        arrived = ts(a.get('actual_arrival'))
        codes = [s.get('station_code') for s in rows1]
        current = r1.get('current_station_code')
        if (arrived is None and now is not None and report is not None and report <= now
                and codes.count(current) == 1 and codes.index(current) < j):
            before = report if before is None else max(report, before)
        out.update(arr_booked=iso(planned), arr_actual=a.get('actual_arrival'), arr_expected=iso(base),
                   plat1=a.get('platform_number'))
        model.update(base=base, before=before, arrived=arrived,
                     trend=f.trend_minutes(points, planned) if points else 0.)
    if i is not None:
        b = rows2[i]
        booked = ts(b.get('scheduled_departure'))
        if (booked is not None and b.get('actual_departure') is None and i == 0
                and r2.get('rescheduled_minutes')):
            booked += float(r2['rescheduled_minutes'])
        eta = ts(b.get('etd')) if b.get('timing_basis') in ('predicted', 'reported', 'estimated') else None
        if b.get('timing_basis') == 'scheduled' and i == 0 and not r2.get('started_at'):
            eta = None
        out.update(dep_booked=iso(booked) if booked is not None else b.get('scheduled_departure'),
                   dep_actual=b.get('actual_departure'), dep_expected=iso(eta), plat2=b.get('platform_number'))
        model['depart'] = eta if eta is not None else booked
    out['report1'] = iso(report)
    out['where1'] = r1.get('current_station_code')
    return out, model


def delay_quantile(u, floor):
    """Extra delay x with P(delay > x | delay > floor) = 1-u, using the detector's own log_survival."""
    q = f.QUANTILES
    target = log(1 - u) + (0. if floor is None else f.log_survival(floor, q))
    lo = -60. if floor is None else floor
    hi = max(lo, 0.) + 400.
    for _ in range(80):
        mid = (lo + hi) / 2
        if f.log_survival(mid, q) > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def outcomes(base, before, arrived, depart, band, extra=0., nd=40, nw=20):
    """Deterministic grid over the detector's delay and walking models. Each item is
    (minutes to spare at departure, arrival, walking minutes)."""
    walks = f.walks(tuple(band), nw)
    if arrived is not None:
        arrivals = [arrived]
    else:
        floor = None if before is None else before - base
        arrivals = [base + delay_quantile((k + .5) / nd, floor) for k in range(nd)]
    return [(depart - (a + t + extra), a, t + extra) for a in arrivals for t in walks]


def positions(base, before, arrived, depart, band, extra=0., p=None):
    """100 likely versions of the passenger at the moment train 2 leaves.
    z: 'p' on the departure platform (v = minutes spare), 'b' crossing (v = share of the walk done),
    't' still on train 1 (v = minutes short). When p is given the number on the platform
    is set to match it exactly, so the picture and the detector's words agree."""
    outs = sorted(outcomes(base, before, arrived, depart, band, extra), key=lambda o: -o[0])
    n = len(outs)
    picks = [outs[int((k + .5) * n / 100)] for k in range(100)]
    made = 100 - round(100 * p) if p is not None else sum(o[0] >= 0 for o in picks)
    figs = []
    for k, (spare, a, w) in enumerate(picks):
        if k < made:
            figs.append(dict(z='p', v=round(max(spare, 0.), 1)))
        elif a <= depart:
            figs.append(dict(z='b', v=round(min(max((depart - a) / w, 0.), .97) if w > 0 else .5, 3)))
        else:
            figs.append(dict(z='t', v=round(a - depart, 1)))
    return dict(figs=figs, counts={z: sum(x['z'] == z for x in figs) for z in 'tbp'},
                model_miss=sum(o[0] < 0 for o in outs) / n)


def add_plan(res, model, extra):
    band = f.BANDS.get(res.get('platform'))
    if band:
        res['walk'] = list(band)
    if (band and res.get('state') in ('LOW_RISK', 'WATCH', 'AT_RISK', 'UNKNOWN')
            and model.get('depart') is not None
            and (model.get('arrived') is not None or model.get('base') is not None)):
        res['plan'] = positions(model.get('base'), model.get('before'), model.get('arrived'),
                                model['depart'], band, extra, res.get('p_last'))
    return res


WEEKDAYS = ('MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN')


def service_time(day, clock):
    if not isinstance(clock, str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', clock):
        return None
    return ts(f'{day}T{clock}:00+05:30')


def live_reader(station, now):
    """Bound optional reads per warning. Learn origin offsets from earlier live runs."""
    entries = _cache()['entries']
    today = iso(now)[:10]
    remaining = 4
    deadline = None

    def read(number, day):
        nonlocal remaining, deadline
        if deadline is None:
            deadline = time.monotonic() + 7
        offset = None
        for name, hit in reversed(entries.items()):
            if name.startswith('live:'+number+':') or name == 'sc:'+number:
                data = hit['data'].get('data') or {}
                stops = data.get('stations') or data.get('stops') or []
                offset = next((s.get('day') for s in stops if s.get('station_code') == station), None)
                if offset:
                    break
        origin = min(today, f.origin(day, offset or 1))
        for _ in range(2):
            name = f'live:{number}:{origin}'
            cached = time.time() - entries.get(name, {}).get('at', 0) < 120
            if cached:
                body = entries[name]['data']
            else:
                if remaining <= 0 or time.monotonic() >= deadline:
                    return None
                remaining -= 1
                body = lookup(name, f'/trains/{number}/live', {'date': origin}, 2/1440)
            if body.get('error'):
                if body.get('code') in (401, 402, 403, 429) or body.get('error') in ('BUDGET','SETUP','NETWORK'):
                    remaining = 0
                return None
            run, rows, i = at_stop(body, station)
            if (str(run.get('train_number')), run.get('journey_date')) != (number, origin):
                return None
            if i is None:
                return body if offset or origin == day else None
            scheduled = ts(rows[i].get('scheduled_departure'))
            if scheduled is None:
                return body if offset or origin == day else None
            if iso(scheduled)[:10] == day:
                return body
            # Day two and later through-trains can originate before the boarding date.
            corrected = f.origin(day, rows[i].get('day') or 1)
            if corrected == origin or corrected > today:
                return None
            origin = corrected
        return None
    return read


def live_times(body, station, destination, now):
    """Return fresh departure/arrival, or reject an unavailable service."""
    run, rows, i = at_stop(body, station)
    _, _, j = at_stop(body, destination)
    cancel = run.get('cancellation') or {}
    if (i is None or j is None or i >= j or run.get('status') in ('CANCELLED','COMPLETED')
            or cancel.get('status') in ('CANCELLED','PARTIALLY_CANCELLED')
            or any(rows[k].get('is_stopping') is False or rows[k].get('timing_basis') == 'cancelled'
                   for k in (i,j))):
        return None
    stop = rows[i]
    if (stop.get('actual_departure') or stop.get('has_departed')
            or any(s.get('actual_arrival') or s.get('actual_departure') for s in rows[i+1:])):
        return None
    scheduled = ts(stop.get('scheduled_departure'))
    if scheduled is None:
        return None
    current = not f.age_bad(run, now)
    def estimate(row, field):
        if current and row.get('timing_basis') in ('predicted','estimated','reported'):
            return ts(row.get(field))
    dep = estimate(stop, 'etd')
    if dep is None and i == 0 and run.get('rescheduled_minutes'):
        seen = ts((run.get('freshness') or {}).get('retrieved_at'))
        if seen is not None and 0 <= now-seen <= f.TTL:
            dep = scheduled + float(run['rescheduled_minutes'])
    end = estimate(rows[j], 'eta') if dep is not None else ts(rows[j].get('scheduled_arrival'))
    report = ts((run.get('freshness') or {}).get('last_reported_at') or run.get('last_reported_at'))
    return scheduled, dep, end, report if current else None


def alternatives(model, now, extra, interchange, destination, booked, *, search=None, live=None):
    """Score timetable departures using the same inbound evidence as the warning."""
    search = search or trains_between
    started = time.monotonic()
    base, arrived, before = (model.get(k) for k in ('base', 'arrived', 'before'))
    out = dict(options=[], missing_days=[], checked=iso(now))
    if arrived is None and (base is None or before is None or model.get('stale1')
                            or now > base + f.QUANTILES[2] or (now >= base and before < now-f.TTL)):
        return dict(out, reason='inbound')

    # The timetable does not identify the alternative's platform. Never reuse
    # the booked platform. Keep the full walk distribution for the risk score.
    walk = f.BANDS['unknown'][1] + extra
    arrival = arrived if arrived is not None else max(base, now)
    ready = arrival + walk
    out.update(walk=walk, ready=iso(ready))
    today = datetime.fromtimestamp(now * 60, f.IST).date()
    candidates = {}
    for day in (today, today + timedelta(days=1)):
        try:
            result = search(interchange, destination, day.isoformat())
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            result = dict(note={'error': 'NETWORK'})
        note = result.get('note') or {}
        if note:
            if note.get('code') != 404:
                out['missing_days'].append(day.isoformat())
            if note.get('code') in (401, 402, 403, 429) or note.get('error') in ('SETUP', 'BUDGET'):
                out['blocked'] = note.get('error')
                break
            continue
        for train in result['trains']:
            days = train.get('days') or []
            if days and WEEKDAYS[day.weekday()] not in {str(x)[:3].upper() for x in days}:
                continue
            dep = service_time(day, train.get('dep'))
            key = (train['number'], day.isoformat())
            if dep is None or key == booked or key == model.get('inbound_service'):
                continue
            candidates.setdefault(key, (dep, train))
    cutoff = max(now, ready)
    ordered = sorted(candidates, key=lambda k: candidates[k][0])
    upcoming = [k for k in ordered if cutoff < candidates[k][0] <= now+360]
    earlier = [k for k in reversed(ordered) if cutoff-240 <= candidates[k][0] <= cutoff]
    # Include originally impossible departures before filtering by transfer time.
    shortlist = upcoming[:1] + earlier[:1] + upcoming[1:2] + earlier[1:2] + upcoming[2:3] + earlier[2:]
    updates = {}
    if live and not out.get('blocked'):
        for key in shortlist:
            try:
                body = live(*key)
                if body:
                    updates[key] = live_times(body, interchange, destination, now+(time.monotonic()-started)/60)
            except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError):
                updates[key] = None
    for key, (scheduled, train) in candidates.items():
        forecast = report = None
        duration = train.get('minutes')
        end = service_time(key[1], train.get('arr'))
        if isinstance(duration, int) and 0 < duration < 7 * 1440:
            end = scheduled + duration
        elif end is not None and end <= scheduled:
            end += 1440
        if key in updates:
            if updates[key] is None:
                continue
            scheduled, forecast, end, report = updates[key]
        dep = forecast if forecast is not None else scheduled
        if dep <= cutoff:
            continue
        score = f.classify(base, scheduled, forecast, now, 'unknown', before=before,
                           arrived=arrived, extra=extra, trend=model.get('trend', 0.))
        if score['state'] != 'LOW_RISK' or score['p_last'] >= f.WATCH:
            continue
        relies_on_delay = forecast is not None and (scheduled <= cutoff or score['p_schedule'] >= f.WATCH)
        out['options'].append(dict(number=train['number'], name=train.get('name') or '',
                                   departure=iso(dep), scheduled=iso(scheduled), live=forecast is not None,
                                   relies_on_delay=relies_on_delay,
                                   report=iso(report), arrival=iso(end) if end and end > dep else None,
                                   risk=score['p_last']))
    out['options'].sort(key=lambda x: x['departure'])
    out['options'] = out['options'][:3]
    oldest = min([now] + [ts(t['report']) for t in out['options'] if t['live'] and t['report']])
    out['expires'] = iso(oldest + f.TTL)
    return out


def check(q, *, already_sent=(), background=False):
    g = lambda k, d='': q.get(k, [d])[0]
    t1, t2, day = g('t1').upper(), g('t2').upper(), g('date')
    if not re.fullmatch('[0-9A-Z]{4,6}', t1) or not re.fullmatch('[0-9A-Z]{4,6}', t2):
        return dict(state='RUN_NOT_FOUND', reason='Check train numbers')
    n1, n2 = [int(x) for x in g('day', '2,1').split(',')]
    route = g('route', 'JP,AGC,GWL').upper().split(',')
    if len(route) != 3 or not all(re.fullmatch('[A-Z]{2,5}', x) for x in route):
        return dict(state='ROUTE_UNVERIFIED', reason='Route needs three station codes')
    extra = min(60., max(0., float(g('extra', '0') or 0)))
    prev = g('prev') if g('prev') in ('LOW_RISK', 'WATCH', 'AT_RISK', 'UNKNOWN') else None
    runs = [(t1, f.origin(day, n1)), (t2, f.origin(day, n2))]
    if g('src') == 'loko':
        if any(date.fromisoformat(d) > datetime.now(f.IST).date() for _, d in runs):
            return dict(state='UNKNOWN', reason='Future origin date. Use an active or recent run')
        try:
            bodies = [f.loko_get(*runs[0]), f.loko_get(*runs[1])]
        except HTTPError as exc:
            return dict(state='UNKNOWN', reason=f'Loko HTTP {exc.code}. No automatic retries')
        except (URLError, TimeoutError, ValueError, OSError):
            return dict(state='UNKNOWN', reason='Loko connection or response unavailable')
        clock = datetime.now(f.IST)
        now = clock.timestamp() / 60
        res = f.check_loko(bodies, runs, route, clock, extra, None, previous_state=prev)
        snaps = [f.loko_snapshot(b, r, now) for b, r in zip(bodies, runs)]
        inbound = snaps[0]
        res['times'], model = trip_times(snaps[0], snaps[1], route[1], now)
    else:
        key = os.environ.get('RAILCORE_KEY')
        if not key:
            return dict(state='SETUP', reason='RAILCORE_KEY is not set in the environment that started serve.py')
        pair = []
        for run in runs:
            body = f.get_run(run, key)
            if background and body.get('http') in (401, 402, 403, 429):
                return dict(state='API_PAUSED', code=body['http'])
            pair.append(body)
        latest = []
        def refresh(r):
            latest.append(f.get_run(r, key, True))
            return latest[-1]
        now = datetime.now(f.IST).timestamp() / 60
        res = f.evaluate(pair, runs, route, now, extra, None, refresh, previous_state=prev)
        if background and latest and latest[-1].get('http') in (401, 402, 403, 429):
            return dict(state='API_PAUSED', code=latest[-1]['http'])
        second = latest[-1] if latest and res.get('refresh_status') == 'rechecked' else pair[1]
        inbound = pair[0]
        res['times'], model = trip_times(pair[0], second, route[1], now)
    if res['state'] in ('AT_RISK', 'MISSED') and res['state'] not in already_sent:
        model['stale1'] = f.age_bad(inbound.get('data') or {}, now)
        model['inbound_service'] = (t1, (res['times'].get('arr_booked') or day)[:10])
        res['alternatives'] = alternatives(model, now, extra, route[1], route[2], (t2, day),
                                           live=live_reader(route[1], now))
    return res if background else add_plan(res, model, extra)


def demo(case):
    """Synthetic answers through the real classify() for reviewing the page without a key."""
    if case == 'error':
        return dict(state='RUN_NOT_FOUND', reason='12548 origin date has no run', demo=True)
    if case == 'departed':
        real = Path(__file__).with_name('tests') / 'fixtures' / 'real'
        pair = [json.loads((real / n).read_text()) for n in ('12548_2026-12-17.json', '12280_2026-12-18.json')]
        now = f.timestamp('2026-12-18T10:30:00+05:30')
        res = f.detect(pair, [('12548', '2026-12-17'), ('12280', '2026-12-18')], ['JP', 'AGC', 'GWL'], now)
        res['times'], model = trip_times(pair[0], pair[1], 'AGC', now)
        res['demo'] = True
        return add_plan(res, model, 0.)
    now = datetime.now(f.IST).timestamp() / 60
    depart = float(round(now) + 45)
    gap = {'low': 60, 'watch': 25, 'risk': 9, 'unknown': 42}.get(case, 25)
    base, before, stale1 = depart - gap, now - 3, case == 'unknown'
    if stale1:
        before = now - 40
    arrived = None
    if case == 'missed':
        depart, arrived = now - 12, now - 2
        base, before = arrived, now - 35
    res = f.classify(base, depart, None, now, 'different', before=before, stale1=stale1,
                     arrived=arrived, departed=depart if arrived is not None else None)
    res.update(platform='different', demo=True,
               times=dict(arr_booked=iso(base - 34), arr_expected=iso(base), plat1='5',
                          dep_booked=iso(depart), plat2='1', report1=iso(before)))
    model = dict(base=base, before=before, arrived=arrived, depart=depart)
    if arrived is not None:
        res['times'].update(arr_actual=iso(arrived), dep_actual=iso(depart))
    if case in ('risk', 'missed'):
        def sample_trains(a, b, day):
            trains = []
            for offset, number, name in [(18, '90001', 'Early Express'), (37, '90002', 'Gwalior Express'),
                                         (76, '90003', 'Central Express'), (130, '90004', 'Intercity')]:
                stamp = iso(base + offset)
                if stamp[:10] == day:
                    trains.append(dict(number=number, name=name, dep=stamp[11:16], minutes=95))
            return dict(trains=trains)
        res['alternatives'] = alternatives(model, now, 0, 'AGC', 'GWL', ('12280', iso(depart)[:10]),
                                           search=sample_trains)
    return add_plan(res, model, 0.)


class H(BaseHTTPRequestHandler):
    monitor = None

    def do_POST(self):
        if self.path != '/api/monitor' or not self.monitor:
            return self.send(404, '{}', 'application/json')
        # Only accept a JSON request from this local page, never a cross-site form.
        host = self.headers.get('Host')
        if (host not in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}')
                or self.headers.get('Origin') != 'http://' + host
                or self.headers.get_content_type() != 'application/json'):
            return self.send(403, '{}', 'application/json')
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 2048:
                raise ValueError()
            event = json.loads(self.rfile.read(size))
            if not isinstance(event, dict) or event.get('action') not in ('status','start','stop'):
                raise ValueError()
        except (TypeError, ValueError):
            return self.send(400, '{}', 'application/json')
        try:
            answer = self.monitor(event)
        except Exception:
            return self.send(503, '{}', 'application/json')
        return self.send(200, json.dumps(answer), 'application/json')

    def send(self, code, body, kind):
        data = body.encode()
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == '/':
            page = PAGE_FILE.read_text(encoding='utf-8')
            if self.monitor:
                page = page.replace('data-monitor="off"', 'data-monitor="on"')
            return self.send(200, page, 'text/html; charset=utf-8')
        if u.path in ('/api/stations', '/api/trains', '/api/day'):
            q = parse_qs(u.query)
            g = lambda k: q.get(k, [''])[0]
            try:
                out = (stations(g('q')) if u.path == '/api/stations' else
                       trains_between(g('from').upper(), g('to').upper(), g('date')) if u.path == '/api/trains' else
                       run_day(g('train').upper(), g('station').upper()))
            except (ValueError, TypeError, KeyError) as exc:
                out = dict(note={'error': 'INPUT', 'detail': str(exc)})
            return self.send(200, json.dumps(out), 'application/json')
        if u.path in ('/api/check', '/api/demo'):
            q = parse_qs(u.query)
            try:
                out = check(q) if u.path == '/api/check' else demo(q.get('case', ['watch'])[0])
            except (KeyError, ValueError, TypeError, IndexError, OSError) as exc:
                out = dict(state='UNKNOWN', reason=str(exc))
            return self.send(200, json.dumps(out, allow_nan=False), 'application/json')
        self.send(404, 'not found', 'text/plain')

    def log_message(self, *a):
        pass


if __name__ == '__main__':
    print('Fog Mode on http://localhost:8765  (RAILCORE_KEY %s)' % ('set' if os.environ.get('RAILCORE_KEY') else 'NOT set'), flush=True)
    HTTPServer(('127.0.0.1', 8765), H).serve_forever()
