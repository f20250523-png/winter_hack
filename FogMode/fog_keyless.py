"""Fog Mode v5.2. Connection detection only, Python 3.10+, standard library.

python fog_keyless.py --loko --date 2026-12-18   # example only, use a recent valid date
python fog_keyless.py                         # synthetic tests, no network
Loko is for a one-off user request in a desktop client, no server polling.
See https://loko.devh.in/docs . Each check sends two train numbers and their
origin dates to Loko. A past trip reports the transfer gap, not proof of boarding.
python fog_keyless.py leg1.json leg2.json --now 2026-12-24T08:00:00+05:30
python fog_keyless.py --live --date 2026-12-24   # uses RAILCORE_KEY
python fog_keyless.py --audit AH completed1.json completed2.json  # held-out 12548 runs
python fog_keyless.py --help
Defaults: 12548 Jaipur -> Agra Cantt, 12280 Agra Cantt -> Gwalior.
--date is the scheduled boarding date of leg 1 (IST). Supply both boarding
day numbers from the timetables and --date2 for a different second date.
Each file is a GET /v1/trains/{number}/live?date={origin_date} response.
Use snapshots as of --now. Do not replay completed runs as live forecasts.

Outputs are conditional planning estimates, not calibrated boarding rates.
Inputs use absolute minutes. p_last uses the last available departure estimate,
p_inbound assumes train 1 has not arrived yet. p_schedule is a separate
sensitivity check. A stale snapshot cannot prove non-arrival or a missed train.
"""
import argparse
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
import json
from math import erfc, exp, fsum, log, pi, sqrt
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

MODEL_VERSION = '5.2'
IST = timezone(timedelta(hours=5, minutes=30))
BANDS = {'same': (4, 6, 10), 'different': (8, 13, 22), 'unknown': (8, 15, 28)}
QUANTILES = (-4, 3, 16)  # illustrative minutes, not fitted to this route
TTL = 5  # prototype freshness limit in minutes for active monitoring
WATCH, HIGH = .15, .45


def log_survival(x, q=QUANTILES):
    """log P(extra delay > x). Use the Gaussian tail expansion beyond 10 SD."""
    lo, med, hi = q
    if not lo < med < hi:
        raise ValueError('unordered delay quantiles')
    z = (x-med)*1.2815515655446004 / (hi-med if x >= med else med-lo)
    if z < 10:
        return log(.5*erfc(z/sqrt(2)))
    u = 1/(z*z)
    return -.5*z*z - log(z) - .5*log(2*pi) + log(1-u+3*u**2-15*u**3+105*u**4-945*u**5)


@lru_cache(maxsize=8)
def walks(band, n=2000):
    """Midpoint integration over transfer-time quantiles."""
    a, m, b = band
    if not 0 <= a <= m <= b:
        raise ValueError('invalid transfer band')
    if a == b:
        return (a,)
    return tuple(a+sqrt(u*(b-a)*(m-a)) if u < (m-a)/(b-a)
                 else b-sqrt((1-u)*(b-a)*(b-m))
                 for u in ((i+.5)/n for i in range(n)))


def risk(base, depart, platform='different', *, before=None, arrived=None,
         extra=0, q=QUANTILES, fixed=None):
    """before is the latest proven upstream time, or now for a what-if only."""
    if extra < 0:
        raise ValueError('extra walking minutes must be nonnegative')
    band = BANDS[platform] if fixed is None else (fixed,)*3
    a, m, b = band
    if arrived is not None:
        x = depart-arrived-extra
        if x >= b: return 0.
        if x <= a: return 1.
        if x <= m: return 1-(x-a)**2/((b-a)*(m-a))
        return (b-x)**2/((b-a)*(b-m))
    floor = float('-inf') if before is None else before-base
    gap = depart-base-extra
    if gap-a <= floor:
        return 1.
    denominator = log_survival(floor, q)
    times = walks(band)
    return fsum(1. if gap-t <= floor else
                exp(min(0., log_survival(gap-t, q)-denominator))
                for t in times)/len(times)


def trend_minutes(points, scheduled_arrival):
    """Stress only. Each point is (scheduled departure, actual departure).
    Continue a strictly increasing three-stop trend for at most one observed span.
    No weight is assigned to this scenario without validation.
    """
    if len(points) < 3: return 0.
    p = points[-3:]
    a, b, c = (actual-planned for planned, actual in p)
    span = p[-1][0]-p[0][0]
    if not a < b < c or span <= 0: return 0.
    return (c-a)*min(1., max(0., scheduled_arrival-p[-1][0])/span)


def preserve_warning(answer, previous_state, stale):
    if previous_state == 'AT_RISK' and stale and answer['state'] in {'UNKNOWN', 'WATCH', 'LOW_RISK'}:
        return dict(answer, state='AT_RISK', data_delayed=True,
                    reason='Previous warning retained while live reports are stale')
    return answer


def classify(base, booked, forecast, now, platform='different', *, before=None,
             arrived=None, departed=None, stale1=False, stale2=False, trend=0, extra=0, previous_state=None):
    """Separate evidence, counterfactuals and the decision. Never infer boarding."""
    if arrived is not None and before is not None and before > arrived:
        return dict(state='UNKNOWN', reason='Upstream event after interchange arrival')
    if departed is not None:
        if (arrived is not None and arrived >= departed) or (
                arrived is None and before is not None and before >= departed):
            return dict(state='MISSED', reason='Departure preceded or coincided with arrival evidence')
        if arrived is None:
            return dict(state='UNKNOWN', reason='Departed, arrival order unverified')
        return dict(state='DEPARTED', reason='Boarding unverified',
                    p_transfer_miss=risk(base, departed, platform, arrived=arrived, extra=extra))
    if arrived is None and base is None:
        return preserve_warning(dict(state='UNKNOWN', reason='No verified inbound anchor'),
                                previous_state, stale1 or stale2)
    if arrived is not None:
        stale1, trend = False, 0
    d = booked if forecast is None else forecast
    if d <= now:
        return preserve_warning(
            dict(state='UNKNOWN', reason='Departure time passed without an actual or newer forecast',
                 refresh_train2=stale2), previous_state, stale1 or stale2)
    def score(leave, limit, shift=0):
        return risk(None if base is None else base+shift, leave, platform,
                    before=limit, arrived=arrived, extra=extra)
    p = score(d, before)
    inbound = score(d, now) if arrived is None else None
    sched = score(booked, before)
    stress = score(d, before, trend) if trend else None
    late = arrived is None and now > base + QUANTILES[2]
    unclear = arrived is None and (stale1 or before is None or (now >= base and before < now-TTL))
    refresh = stale2 and ((p < HIGH <= sched) or booked <= now or (sched < HIGH <= p))
    out = dict(p_last=p, p_inbound=inbound, p_schedule=sched, p_trend=stress,
               trend_extra_min=trend, stale1=stale1, stale2=stale2,
               refresh_train2=refresh, beyond_p90=late,
               confidence='LOW' if unclear or stale2 or late else
                          ('MEDIUM' if platform=='unknown' else 'CURRENT'))
    def result(state, why):
        return preserve_warning(dict(out, state=state, reason=why), previous_state, stale1 or stale2)
    if booked <= now and stale2:
        return result('UNKNOWN','Scheduled departure passed and delayed departure unverified')
    if p >= HIGH and (not stale2 or sched >= HIGH):
        return result('AT_RISK','High at last forecast and no conflicting stale scenario')
    if stale2 and max(p, sched) >= HIGH:
        return result('WATCH','Outcome depends on an unverified departure time')
    if unclear and inbound >= HIGH:
        return result('WATCH','High only if still inbound. Arrival unverified')
    if p >= WATCH:
        return result('WATCH','Last reported departure and inbound evidence')
    if stress is not None and stress >= HIGH:
        return result('WATCH','Sensitive to continued delay growth')
    if stale2 and sched >= WATCH:
        return result('WATCH','Connection depends on a delayed departure')
    if unclear or stale2 or late:
        return result('UNKNOWN','Insufficient current evidence for low risk')
    return result('LOW_RISK','Current evidence supports low modeled risk')


def origin(boarding, day):
    if day < 1: raise ValueError('boarding day must be 1 or greater')
    return (date.fromisoformat(boarding)-timedelta(days=day-1)).isoformat()


def timestamp(value):
    if not value: return None
    dt = datetime.fromisoformat(value.replace('Z','+00:00'))
    if dt.tzinfo is None: raise ValueError('expected timestamp with UTC offset')
    return dt.timestamp()/60


def age_bad(run, now):
    info = run.get('freshness') or {}
    state = str(info.get('state','')).lower()
    at = timestamp(info.get('last_reported_at') or run.get('last_reported_at'))
    if at is None and info.get('age_seconds') is not None and info.get('retrieved_at'):
        at = timestamp(info['retrieved_at'])-float(info['age_seconds'])/60
    return (state in {'stale','expired','unavailable','unknown'} or
            str(run.get('confidence','')).lower()=='low' or at is None or
            not 0 <= now-at <= TTL)


def platform_band(p1, p2):
    p, q = (str(x or '').strip().upper() for x in (p1,p2))
    if not all(re.fullmatch('[1-9][0-9]*[A-Z]?', x) for x in (p,q)): return 'unknown'
    return 'same' if p==q else 'different'


def ordered_actual_events(rows):
    previous = None
    for row in rows:
        for field in ('actual_arrival', 'actual_departure'):
            actual = timestamp(row.get(field))
            if actual is None:
                continue
            if previous is not None and actual < previous:
                return False
            previous = actual
    return True


def detect(payloads, runs, route, now, extra=0, revised=None, *, previous_state=None):
    """Validate both snapshots. revised is a verified replacement departure at B."""
    def stop(state, reason): return dict(state=state, reason=reason)
    segments = []
    for leg, (body, (num, day), src, dest) in enumerate(zip(payloads, runs, route, route[1:]), 1):
        err = body.get('error') or {}
        if body.get('http')==404 or (isinstance(err,dict) and err.get('code')=='NOT_FOUND'):
            return stop('RUN_NOT_FOUND', f'{num} origin {day}')
        r = body.get('data') or {}
        if not r:
            return preserve_warning(stop('UNKNOWN',f'{num} feed unavailable'), previous_state, True)
        if (str(r.get('train_number')),r.get('journey_date')) != (num,day):
            return stop('RUN_MISMATCH',f'Expected {num} origin {day}')
        cancel = r.get('cancellation') or {}
        if r.get('status')=='CANCELLED' or cancel.get('status')=='CANCELLED':
            return stop('DISRUPTED',f'{num} cancelled')
        rows = r.get('stations') or []
        codes = [s['station_code'] for s in rows]
        if not rows: return stop('UNKNOWN','No station data')
        interchange = dest if leg == 1 else src
        notice = r.get('official_notice') or {}
        diverted = r.get('status') == 'DIVERTED' or notice.get('is_diverted') is True
        partial = cancel.get('status') == 'PARTIALLY_CANCELLED'
        if interchange not in codes:
            if diverted:
                return stop('DISRUPTED','Confirmed diversion omits the interchange')
            if partial and interchange in (cancel.get('from_station_code'), cancel.get('to_station_code')):
                return stop('DISRUPTED','Partial cancellation omits the interchange')
        if codes.count(src)!=1 or codes.count(dest)!=1:
            return stop('ROUTE_UNVERIFIED','Missing or ambiguous station')
        i, j = codes.index(src), codes.index(dest)
        if i >= j: return stop('ROUTE_UNVERIFIED','Wrong station order')
        if any(rows[k].get('is_stopping') is False or rows[k].get('timing_basis')=='cancelled'
               for k in (i,j)): return stop('DISRUPTED','Required stop unavailable')
        if cancel.get('status')=='PARTIALLY_CANCELLED':
            x, y = cancel.get('from_station_code'),cancel.get('to_station_code')
            if x not in codes or y not in codes or codes.index(x)>=codes.index(y):
                return stop('UNKNOWN','Check partial cancellation')
            if max(i,codes.index(x)) < min(j,codes.index(y)):
                return stop('DISRUPTED','Cancelled section overlaps booked journey')
        segments.append((r,rows,i,j))
    if any(not ordered_actual_events(rows) for _, rows, _, _ in segments):
        return stop('UNKNOWN','Conflicting order of actual station timestamps')
    (r1,s1,_,j),(r2,s2,i,_) = segments
    b1,b2 = s1[j],s2[i]
    arr, dep = timestamp(b1.get('actual_arrival')), timestamp(b2.get('actual_departure'))
    if any(x is not None and x>now for x in (arr,dep)):
        return stop('UNKNOWN','Future actual in snapshot')
    if b1.get('has_arrived') and arr is None: return stop('UNKNOWN','Arrival timestamp missing')
    if b2.get('has_departed') and dep is None: return stop('UNKNOWN','Departure timestamp missing')
    planned = timestamp(b1.get('scheduled_arrival'))
    booked = revised if revised is not None else timestamp(b2.get('scheduled_departure'))
    if None in (planned, booked): return stop('UNKNOWN','Timetable missing')
    if dep is None and revised is None and i==0 and r2.get('rescheduled_minutes'):
        booked += float(r2['rescheduled_minutes'])
    points, base, before = [], None, None
    for row in s1[:j]:
        for kind in ('arrival','departure'):
            actual = timestamp(row.get('actual_'+kind))
            sched = timestamp(row.get('scheduled_'+kind))
            if actual is None: continue
            if actual > now: return stop('UNKNOWN','Future event in snapshot')
            before = actual if before is None else max(actual,before)
            if sched is not None:
                base = planned+(actual-sched)
                if kind=='departure' and row.get('is_stopping') is True:
                    points.append((sched,actual))
    report = timestamp(r1.get('last_reported_at') or (r1.get('freshness') or {}).get('last_reported_at'))
    current = r1.get('current_station_code')
    positions = [k for k,row in enumerate(s1) if row['station_code']==current]
    if arr is None and len(positions)==1 and report is not None and report<=now:
        if positions[0] >= j:
            return stop('UNKNOWN','Train at or beyond interchange without actual arrival')
        before = max(report,before) if before is not None else report
    forecast = timestamp(b2.get('etd')) if b2.get('timing_basis') in (
        'predicted','reported','estimated') else None
    stale2 = age_bad(r2,now)
    if b2.get('timing_basis')=='scheduled' and booked>now and i==0 and not r2.get('started_at'):
        forecast = None
        # Pre-origin has no moving train reports. Require recent retrieval instead.
        seen = timestamp((r2.get('freshness') or {}).get('retrieved_at'))
        stale2 = seen is None or not 0 <= now-seen <= TTL
    band = platform_band(b1.get('platform_number'),b2.get('platform_number'))
    answer = classify(base,booked,forecast,now,band,before=before,arrived=arr,departed=dep,
                      stale1=age_bad(r1,now),stale2=stale2,trend=trend_minutes(points,planned),
                      extra=extra,previous_state=previous_state)
    return dict(answer, platform=band, origin_dates=[x[1] for x in runs])


def loko_get(number, origin_date, provider='wimt'):
    body=json.dumps(dict(train_number=number,date=origin_date,provider=provider)).encode()
    req=Request('https://lokox.devh.in/api/v1/train/live/status',data=body,
                headers={'Content-Type':'application/json','Accept':'application/json',
                         'User-Agent':'FogMode-Desktop/5.1'})
    with urlopen(req,timeout=16) as response:
        return json.load(response)


def loko_time(row, field):
    """Return IST ISO string from a Loko WIMT stop. No implicit day rollover."""
    sec = row.get(field+'_tm')
    if sec is not None and float(sec) > 0:
        sec = float(sec)
        if sec > 1e11: sec /= 1000
        return datetime.fromtimestamp(sec,IST).isoformat()
    day, hhmm = row.get(field+'_date'), row.get(field+'_time')
    if day and hhmm:
        try:
            return datetime.strptime(day+' '+hhmm, '%d %b %Y %H:%M').replace(tzinfo=IST).isoformat()
        except ValueError:
            pass
    return None


def loko_snapshot(body, run, now):
    """Translate a single person-initiated Loko lookup into a detector input.
    Forecast times can also be called 'actual' upstream. Gate by position,
    report time and departure evidence. Never timestamp a report with fetch time.
    """
    num, day = run
    if not isinstance(body,dict): return {'http':503}
    raw = body.get('data') if isinstance(body.get('data'),dict) else body
    stops = raw.get('days_schedule') or []
    when = raw.get('start_date') or ''
    for fmt in ('%d-%m-%Y','%Y-%m-%d','%d %b %Y'):
        try:
            when = datetime.strptime(when,fmt).date().isoformat()
            break
        except ValueError:
            continue
    else:
        when = (loko_time(stops[0],'sch_departure') or '')[:10] if stops else ''
    if not when: return {'http':503}
    status = str(raw.get('running_status') or raw.get('running status') or '').lower()
    current = raw.get('curStn')
    report = raw.get('lastUpdateIsoDate')
    reported = timestamp(report)
    if reported is not None and reported > now:
        reported, report = None, None
    codes = [x.get('station_code') for x in stops]
    pos = codes.index(current) if current and codes.count(current)==1 else None
    r = dict(train_number=str(raw.get('train_number') or num), journey_date=when,
             last_reported_at=report, current_station_code=current, stations=[])
    if status in {'cancelled','canceled'} or raw.get('cancelled') is True:
        r['status']='CANCELLED'
        return {'data':r}
    if 'divert' in status or 'partial' in status or raw.get('diverted') is True:
        return {'http':503}
    for idx, row in enumerate(stops):
        stop = dict(station_code=codes[idx],is_stopping=row.get('stops'),
                    platform_number=row.get('platform'),
                    scheduled_arrival=loko_time(row,'sch_arrival'),
                    scheduled_departure=loko_time(row,'sch_departure'))
        arr = loko_time(row,'actual_arrival')
        dep = loko_time(row,'actual_departure')
        if row.get('cancelled') is True:
            stop['timing_basis']='cancelled'
        else:
            limit = min(now,reported) if reported is not None else now
            passed = pos is not None and idx < pos
            here = pos is not None and idx == pos
            left = row.get('departed') is True and (passed or
                (here and raw.get('departedCurStn') is True))
            reached = passed or (here and (left or row.get('arrived') is True or
                        (idx==len(stops)-1 and status in {'end','completed','ended'})))
            if reached and arr and timestamp(arr)>limit and idx>0:
                stop['arrival_unverified']=arr
            if left and dep and timestamp(dep)>limit and idx<len(stops)-1:
                stop['departure_unverified']=dep
            if reached and arr and timestamp(arr)<=limit and idx>0:
                stop['actual_arrival']=arr
            if left and dep and timestamp(dep)<=limit and idx<len(stops)-1:
                stop['actual_departure']=dep
            if not left and dep and timestamp(dep)>now:
                stop.update(etd=dep,timing_basis='predicted')
            else:
                stop['timing_basis']='reported' if reached else 'scheduled'
            if reached and idx>0: stop['has_arrived']=True
            if left and idx<len(stops)-1: stop['has_departed']=True
        r['stations'].append(stop)
    return {'data':r}


def check_loko(bodies,runs,route,clock,extra=0,revised=None,*,previous_state=None):
    now = clock.timestamp()/60
    snapshots = [loko_snapshot(body,run,now) for body,run in zip(bodies,runs)]
    result = detect(snapshots,runs,route,now,extra,revised,previous_state=previous_state)
    result.pop('refresh_train2',None)  # one on-demand check only
    result['source']='Loko / WIMT (provider fallback possible)'
    result['checked_ist']=clock.astimezone(IST).isoformat(timespec='seconds')
    if result['state'] in {'RUN_MISMATCH','ROUTE_UNVERIFIED','DISRUPTED'}:
        return result
    at_b = []
    for snap in snapshots:
        r=snap.get('data') or {}
        at_b.append(next((s for s in r.get('stations',[]) if s['station_code']==route[1]),{}))
    first, second = at_b
    arr, dep = first.get('actual_arrival'),second.get('actual_departure')
    result.update(interchange=route[1],arrival_reported=arr,departure_reported=dep,
                  departure_estimated=second.get('etd'),departure_booked=second.get('scheduled_departure'))
    result['last_report_ist']=[(s.get('data') or {}).get('last_reported_at') for s in snapshots]
    if first.get('arrival_unverified') or second.get('departure_unverified'):
        result.update(state='UNKNOWN',reason='A listed time is later than its supporting report. Transfer unverified.')
        listed_a = arr or first.get('arrival_unverified')
        listed_d = dep or second.get('departure_unverified')
        result.update(listed_arrival=listed_a,listed_departure=listed_d)
        if listed_a and listed_d:
            result['gap_if_listed_times_correct_min']=round(timestamp(listed_d)-timestamp(listed_a),2)
    if arr and dep:
        result['gap_minutes']=round(timestamp(dep)-timestamp(arr),2)
    return result


def lookup_loko(runs,route,extra,revised,*,previous_state=None):
    """Desktop user action only. No polling, no automated retries or raw exports."""
    if any(not re.fullmatch('[0-9A-Z]{4,6}',n) for n,_ in runs):
        raise ValueError('Check train numbers')
    if any(date.fromisoformat(d)>datetime.now(IST).date() for _,d in runs):
        return dict(state='UNKNOWN',reason='Future origin date. Use an active or recent run.')
    try:
        first = loko_get(*runs[0])
        second = loko_get(*runs[1])
    except HTTPError as exc:
        return dict(state='UNKNOWN',reason=f'Loko HTTP {exc.code}. No automatic retries.')
    except (URLError, TimeoutError, ValueError, OSError):
        return dict(state='UNKNOWN',reason='Loko connection or response unavailable')
    return check_loko([first,second],runs,route,datetime.now(IST),extra,revised,previous_state=previous_state)


def get_run(run, key, refresh=False):
    num, day = run
    if not re.fullmatch('[A-Z0-9]{4,6}',num):
        raise ValueError('invalid train number')
    url = f'https://ir.railcore.tech/v1/trains/{num}/live?date={day}'
    if refresh: url += '&max_age=0'
    try:
        with urlopen(Request(url,headers={'X-RailCore-Key':key, 'User-Agent':'FogMode/5.1', 'Accept':'application/json'}),timeout=12) as response:
            return json.load(response)
    except HTTPError as exc:
        return {'http':exc.code}
    except (URLError, TimeoutError, ValueError):
        return {'http':503}


def evaluate(pair, runs, route, now, extra=0, revised=None, refresh=None, *, previous_state=None):
    """One optional fresh read if the stale second train changes the decision."""
    original = detect(pair, runs, route, now, extra, revised, previous_state=previous_state)
    if refresh is None or not original.get('refresh_train2'): return original
    new = refresh(runs[1])
    if not new.get('data') and new.get('http') != 404:
        return dict(original,refresh_train2=False,refresh_status='failed')
    prior = 'AT_RISK' if original['state']=='AT_RISK' else previous_state
    updated = detect([pair[0],new],runs,route,now,extra,revised,previous_state=prior)
    if updated.get('stale2') or updated.get('refresh_train2'):
        return dict(original,refresh_train2=False,refresh_status='still stale')
    return dict(updated,refresh_train2=False,refresh_status='rechecked')


def audit(bodies, train, anchor, target):
    """Evaluate one fixed upstream departure per unique held-out completed run.
    No historic forecasts or inferred passenger outcomes. Emit raw counts.
    """
    errors, seen, total = [], set(), 0
    by_trend = {'rising':[], 'other':[]}
    for body in bodies:
        total += 1
        r = body.get('data') or {}
        day, rows = r.get('journey_date'), r.get('stations') or []
        codes = [s.get('station_code') for s in rows]
        if (not day or day in seen or str(r.get('train_number'))!=train
            or codes.count(anchor)!=1 or codes.count(target)!=1
            or codes.index(anchor)>=codes.index(target)): continue
        points = []
        for row in rows[:codes.index(anchor)+1]:
            if row.get('is_stopping') is not True: continue
            pair = (timestamp(row.get('scheduled_departure')), timestamp(row.get('actual_departure')))
            if None not in pair: points.append(pair)
        a, b = rows[codes.index(anchor)], rows[codes.index(target)]
        if not (points and a.get('actual_departure') and a.get('scheduled_departure')
                and a.get('is_stopping') and b.get('actual_arrival') and b.get('scheduled_arrival')): continue
        arrival, sched = timestamp(b['actual_arrival']), timestamp(b['scheduled_arrival'])
        if arrival <= points[-1][1]: continue
        err = (arrival-sched)-(points[-1][1]-points[-1][0])
        errors.append(err)
        seen.add(day)
        if len(points)>=3:
            by_trend['rising' if trend_minutes(points,sched)>0 else 'other'].append(err)
    def summary(xs):
        return dict(n=len(xs), mean_extra_min=fsum(xs)/len(xs) if xs else None)
    return dict(train=train, anchor=anchor, target=target, skipped=total-len(errors),
                **summary(errors), below_p10=sum(e<QUANTILES[0] for e in errors),
                above_p90=sum(e>QUANTILES[2] for e in errors),
                by_recent_trend={k:summary(v) for k,v in by_trend.items()})


def self_test():
    from statistics import NormalDist
    from math import isclose
    def check(ok, label):
        if not ok: raise AssertionError(label)
    # Against independent normal CDF with fixed 8-minute walks.
    for gap in range(-30,65):
        threshold = gap-8
        sigma = (7 if threshold < 3 else 13)/NormalDist().inv_cdf(.9)
        exact = 1-NormalDist(3,sigma).cdf(threshold)
        check(isclose(risk(0,gap,fixed=8),exact,abs_tol=1e-13),'fixed transfer')
    for mode in BANDS:
        series = [risk(545,720,mode,before=545+t) for t in range(-15,181)]
        check(all(0<=p<=1 for p in series),'finite')
        check(all(a <= b+1e-13 for a,b in zip(series,series[1:])),'clock')
        by_gap = [risk(545,545+t,mode) for t in range(65)]
        check(all(a >= b for a,b in zip(by_gap,by_gap[1:])),'gap')
    check(risk(545,720,before=590) < .001 and risk(545,720,before=613)<.001,'overdue')
    check(risk(545,720,before=700)>.01,'extreme tail still responds')
    check(risk(0,20,arrived=12,fixed=8)==0,'tie at departure')
    check(risk(0,20,arrived=13,fixed=8)==1,'miss after departure')
    check(risk(545,570,'same')<risk(545,570)<risk(545,570,'unknown'),'platform')
    fresh = classify(600,610,640,570,before=565)
    stale = classify(600,610,640,570,before=565,stale2=True)
    check(fresh['p_last']==stale['p_last'] and stale['state']=='WATCH','stale flip')
    check(classify(600,610,611,570,before=565,stale2=True)['state']=='AT_RISK','no cap')
    silent = classify(545,570,570,550,before=515,stale1=True)
    check(silent['state']=='WATCH' and silent['p_last']<HIGH<silent['p_inbound'],'silence')
    check(classify(545,570,570,550,before=550)['state']=='AT_RISK','upstream')
    check(classify(545,570,570,580,departed=570)['state']=='UNKNOWN','uncertain order')
    check(classify(545,570,570,580,departed=570,arrived=575)['state']=='MISSED','order')
    check(classify(545,570,570,580,departed=570,arrived=550)['state']=='DEPARTED','boarding')
    check(classify(545,570,570,568,stale1=True,arrived=540)['p_last']==0,'lock arrival')
    check(classify(545,570,570,580)['state']=='UNKNOWN','unverified departure')
    flat = trend_minutes([(400,420),(420,440),(440,460)],480)
    growth = trend_minutes([(400,410),(420,435),(440,460)],480)
    check(flat==0 and growth==10,'growth')
    trend = classify(545,570,570,510,before=510,trend=growth)
    check(trend['p_trend']>trend['p_last'],'stress')
    day = '2026-12-24'
    runs = [('12548',origin(day,2)),('12280',origin(day,1))]
    check(runs==[('12548','2026-12-23'),('12280','2026-12-24')],'origin')
    def at(t): return day+'T'+t+':00+05:30'
    def snapshot(k,clock,rows):
        return {'data':dict(train_number=runs[k][0],journey_date=runs[k][1],
                last_reported_at=at(clock),stations=rows)}
    first = snapshot(0,'08:35',[
        dict(station_code='JP',scheduled_departure=at('02:30'),actual_departure=at('04:30')),
        dict(station_code='AGC',scheduled_arrival=at('07:05'),platform_number='5')])
    first['data']['current_station_code']='JP'
    def second(clock): return snapshot(1,clock,[
        dict(station_code='NDLS'),
        dict(station_code='AGC',scheduled_departure=at('09:15'),etd=at('09:45'),
             timing_basis='predicted',platform_number='2'),dict(station_code='GWL')])
    pair = [first,second('08:29')]
    args = (runs,['JP','AGC','GWL'],timestamp(at('08:35')))
    check(detect([{'http':404},pair[1]],*args)['state']=='RUN_NOT_FOUND','404')
    check(detect([pair[1],first],*args)['state']=='RUN_MISMATCH','run identity')
    check(evaluate(pair,*args,refresh=lambda run: {'http':503})['state']=='WATCH','failed refresh')
    check(evaluate(pair,*args,refresh=lambda run: second('08:29'))['state']=='WATCH','old refresh')
    check(evaluate(pair,*args,refresh=lambda run: second('08:34'))['state']=='LOW_RISK','fresh refresh')
    check(platform_band('2/3','2')=='unknown','ambiguous')
    complete = snapshot(0,'09:25',[dict(station_code='AH',is_stopping=True,
        scheduled_departure=at('05:48'),actual_departure=at('07:48')),
        dict(station_code='AGC',scheduled_arrival=at('07:05'),actual_arrival=at('09:25'))])
    heldout = audit([complete, complete, first],'12548','AH','AGC')
    check(heldout['n']==1 and heldout['above_p90']==1 and heldout['skipped']==2,'held-out audit')
    # Loko client tests. The field name actual_* alone is insufficient.
    def sec(t): return int(timestamp(at(t))*60)
    one = dict(start_date='23-12-2026',curStn='JP',lastUpdateIsoDate=at('08:34'),
               running_status='running',days_schedule=[
        dict(station_code='JP',stops=True,departed=True,sch_departure_tm=sec('02:30'),
             actual_departure_tm=sec('04:30')),
        dict(station_code='AGC',stops=True,platform='5',sch_arrival_tm=sec('07:05'),
             actual_arrival_tm=sec('09:05'))],departedCurStn=True)
    two = dict(start_date='24-12-2026',curStn='NDLS',lastUpdateIsoDate=at('08:33'),
               running_status='running',days_schedule=[dict(station_code='NDLS'),
        dict(station_code='AGC',stops=True,platform='2',sch_departure_tm=sec('09:30'),
             actual_departure_tm=sec('09:30')),dict(station_code='GWL',stops=True)])
    def lookup(t):
        return check_loko([one,two],runs,args[1],datetime.fromisoformat(at(t)))
    check(lookup('08:35')['state']=='WATCH' and lookup('08:35')['arrival_reported'] is None,
          'keyless forecasts')
    one.update(curStn='AGC',running_status='end')
    two.update(curStn='GWL',running_status='end',lastUpdateIsoDate=at('11:50'))
    two['days_schedule'][1]['departed']=True
    check(lookup('12:00')['state']=='UNKNOWN' and lookup('12:00')['gap_if_listed_times_correct_min']==25,
          'keyless unverified time')
    one.update(lastUpdateIsoDate=at('09:05'))
    check(lookup('12:00')['state']=='DEPARTED' and lookup('12:00')['gap_minutes']==25,'keyless gap')
    one.update(start_date='24-12-2026')
    check(lookup('12:00')['state']=='RUN_MISMATCH','keyless origin mismatch')
    print('All checks passed. Synthetic examples, no live requests.')
    print('45 / 68 minutes overdue, departure 12:00:',
          *(f'{risk(545,720,before=t):.2%}' for t in (590,613)))
    for name, result in [('Silent',silent),('Train 2 stale',stale),('Growing delay',trend)]:
        print(name,result['state'],{k:format(v,'.1%') for k,v in result.items()
                                     if k.startswith('p_') and v is not None})


def main():
    parser = argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('files',nargs='*')
    parser.add_argument('--audit',metavar='ANCHOR',help='Check P10 and P90 against completed leg 1 snapshots')
    parser.add_argument('--loko',action='store_true',help='Check both train runs once from this desktop. No API key.')
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--now',help='Snapshot evaluation time, ISO-8601 with offset')
    parser.add_argument('--date',help='Leg 1 boarding day in IST')
    parser.add_argument('--date2',help='Leg 2 boarding day in IST, defaults to leg 1')
    parser.add_argument('--train',nargs=2,default=['12548','12280'])
    parser.add_argument('--day',type=int,nargs=2,default=[2,1],help='Timetable day at each boarding point')
    parser.add_argument('--route',nargs=3,default=['JP','AGC','GWL'])
    parser.add_argument('--extra',type=float,default=0,help='Extra transfer minutes')
    parser.add_argument('--revised',help='Verified new departure at interchange, ISO with offset')
    parser.add_argument('--previous-state', choices=['AT_RISK','WATCH','LOW_RISK','UNKNOWN','DEPARTED','MISSED','DISRUPTED'],
                        help='Last result for the same journey, to retain warnings through stale reports')
    a = parser.parse_args()
    if a.loko:
        if not a.date or a.audit or a.live or a.now or a.files:
            parser.error('Use --loko with --date YYYY-MM-DD alone or with journey options')
        runs=[(n,origin(d,k)) for n,d,k in zip(a.train,[a.date,a.date2 or a.date],a.day)]
        result=lookup_loko(runs,a.route,a.extra,timestamp(a.revised),previous_state=a.previous_state)
        print(json.dumps(result,indent=2,allow_nan=False))
        return
    if a.audit:
        if not a.files or a.live: parser.error('Audit requires completed-run JSON files only')
        bodies = (json.loads(Path(f).read_text(encoding='utf-8-sig')) for f in a.files)
        print(json.dumps(audit(bodies,a.train[0],a.audit,a.route[1]),indent=2))
        return
    if not a.live and not a.files:
        self_test()
        return
    if a.live and (a.files or a.now or not a.date):
        parser.error('Use --live with --date and without files or --now')
    if not a.live and (len(a.files)!=2 or not a.now):
        parser.error('Supply two snapshots and --now')
    clock = datetime.now(IST) if a.live else datetime.fromtimestamp(timestamp(a.now)*60,IST)
    day = a.date or clock.date().isoformat()
    runs = [(n,origin(d,k)) for n,d,k in zip(a.train,[day,a.date2 or day],a.day)]
    refresh = None
    if a.live:
        key = os.environ.get('RAILCORE_KEY')
        if not key: parser.error('Set RAILCORE_KEY for live data')
        pair = [get_run(run,key) for run in runs]
        refresh = lambda run: get_run(run,key,True)
        clock = datetime.now(IST)
    else:
        pair = [json.loads(Path(f).read_text(encoding='utf-8-sig')) for f in a.files]
    answer = evaluate(pair,runs,a.route,clock.timestamp()/60,a.extra,timestamp(a.revised),refresh,
                      previous_state=a.previous_state)
    print(json.dumps(answer,indent=2,allow_nan=False))


if __name__=='__main__':
    try:
        main()
    except (KeyError,ValueError,TypeError,IndexError,AttributeError,OSError) as exc:
        print(json.dumps({'state':'UNKNOWN','reason':str(exc)}))
        raise SystemExit(1)
