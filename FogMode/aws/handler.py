"""Fog Mode on AWS: one scheduled connection check.

EventBridge Scheduler invokes this Lambda with the trip as input. Each run:
  1. skips if the trip already ended (DEPARTED or MISSED) or RailCore refused access,
  2. takes a short lock so two runs never overlap,
  3. reserves up to 3 RailCore calls against a daily and a monthly cap in DynamoDB,
  4. runs the same check as the local page (fog_keyless.evaluate, unchanged),
     passing the previous state of this journey (v5.2 previous_state),
  5. stores the answer in DynamoDB and emails through SNS only when the state changes.

The RailCore key is read at run time from an SSM SecureString and is never logged,
stored or sent anywhere except the RailCore request header. No Loko, no retries,
no alternative trains, and no claim about boarding.
"""
import json
import os
import re
import time
from datetime import datetime, timedelta

import fog_keyless as f
import serve
from store import DynamoStore
import keys
from urllib.request import urlopen as real_urlopen

TERMINAL = ('DEPARTED', 'MISSED')        # the 12280 has left: nothing more to detect
ACCESS_STOP = (401, 402, 403)            # AGENTS.md: 401/403 access stop, 402 monthly stop
QUIET = ('RUN_NOT_FOUND',)               # may only mean a train hasn't started yet: stored, not emailed
PER_CHECK = 3                            # two trains plus one optional refresh of the second
LOCK_SECONDS = 90
KEEP_DAYS = 30

HEAD = {
    'LOW_RISK': 'You should make the connection.',
    'WATCH': 'Keep an eye on your connection.',
    'AT_RISK': 'Your connection is at risk.',
    'UNKNOWN': "Fog Mode can't tell right now.",
    'RUN_NOT_FOUND': "RailCore doesn't list one of these trains for this date.",
    'RUN_MISMATCH': 'RailCore returned a different run than the one booked.',
    'ROUTE_UNVERIFIED': "The stations don't match these trains.",
    'DISRUPTED': 'One of the trains is cancelled or diverted around the change station.',
    'STOPPED': 'Fog Mode stopped checking.',
}


# ---------------------------------------------------------------- the trip

def parse_trip(event):
    t1, t2 = str(event.get('t1', '')).upper(), str(event.get('t2', '')).upper()
    if not re.fullmatch('[0-9A-Z]{4,6}', t1) or not re.fullmatch('[0-9A-Z]{4,6}', t2):
        raise ValueError('Check train numbers')
    route = str(event.get('route', 'JP,AGC,GWL')).upper().split(',')
    if len(route) != 3 or not all(re.fullmatch('[A-Z]{2,5}', x) for x in route):
        raise ValueError('Route needs three station codes')
    day = datetime.strptime(str(event.get('date', '')), '%Y-%m-%d').date().isoformat()
    n1, n2 = [int(x) for x in str(event.get('day', '2,1')).split(',')]
    extra = min(60., max(0., float(event.get('extra', 0) or 0)))
    runs = [(t1, f.origin(day, n1)), (t2, f.origin(day, n2))]
    return dict(t1=t1, t2=t2, route=route, date=day, runs=runs, extra=extra,
                id=f'{t1}-{t2}-{route[1]}-{day}')


# ---------------------------------------------------------------- wording

def hhmm(v):
    m = serve.ts(v)
    return None if m is None else datetime.fromtimestamp(m * 60, f.IST).strftime('%H:%M')


def chance(p):
    if p is None:
        return None
    n = round(p * 100)
    if n < 1:
        return 'less than 1 in 100'
    if n > 99:
        return 'more than 99 in 100'
    return f'about {n} in 100'


def message(trip, res, checked):
    state = res['state']
    t1, t2 = trip['t1'], trip['t2']
    stn = serve.KNOWN.get(trip['route'][1], (trip['route'][1],))[0]
    if state == 'MISSED':
        head = f'The {t2} left {stn} before the {t1} arrived.'
    elif state == 'DEPARTED':
        head = f"The {t2} has left {stn}. Fog Mode can't tell whether you were on it."
    else:
        head = HEAD.get(state, state)
    lines = [head]
    c = chance(res.get('p_last'))
    if c and state in ('LOW_RISK', 'WATCH', 'AT_RISK', 'UNKNOWN'):
        lines.append(f'Chance of missing the {t2}: {c}.')
    t = res.get('times') or {}
    arr = hhmm(t.get('arr_actual')) or hhmm(t.get('arr_expected'))
    if arr:
        word = 'Arrived' if t.get('arr_actual') else 'Expected to arrive about'
        pf = f" on platform {t['plat1']}" if t.get('plat1') else ''
        lines.append(f'{t1}: {word} {arr}{pf} at {stn}.')
    dep = hhmm(t.get('dep_actual')) or hhmm(t.get('dep_expected')) or hhmm(t.get('dep_booked'))
    if dep:
        word = 'Left' if t.get('dep_actual') else 'Leaves'
        pf = f" from platform {t['plat2']}" if t.get('plat2') else ''
        lines.append(f'{t2}: {word} {stn} at {dep}{pf}.')
    if res.get('data_delayed'):
        lines.append('The latest RailCore data is delayed, so the last warning still stands.')
    lines.append(f"Why: {res.get('reason', '')}")
    lines.append(f'Checked at {checked} IST.')
    lines.append('Fog Mode only estimates the connection. It does not know whether you boarded.')
    subject = f'Fog Mode {state.replace("_", " ").lower()}: {t1} to {t2} at {stn}'
    return subject[:99], '\n'.join(lines)


# ---------------------------------------------------------------- one check

def run(event, store, notify, get_key, get_run=f.get_run, now=None):
    """Pure orchestration. store/notify/get_key are injected so tests need no AWS."""
    clock = now or datetime.now(f.IST)
    try:
        trip = parse_trip(event)
    except (ValueError, TypeError) as exc:
        return dict(skipped='bad trip', reason=str(exc))
    state = store.get_state(trip['id']) or {}
    if state.get('stopped'):
        return dict(skipped='stopped', reason=state['stopped'])
    if not store.lock(trip['id'], clock, LOCK_SECONDS):
        return dict(skipped='another check is running')
    try:
        ok, why = store.reserve(clock, PER_CHECK)
        if not ok:
            return dict(skipped='budget', reason=why)
        used = 0
        try:
            key = get_key()
            pair = []
            for r in (trip['runs'] if key else []):
                used += 1  # counted before the call, so an error mid-read is not refunded
                pair.append(get_run(r, key))
            latest = []

            def refresh(r):
                nonlocal used
                used += 1
                latest.append(get_run(r, key, True))
                return latest[-1]

            codes = [b.get('http') for b in pair if isinstance(b, dict) and b.get('http')]
            prev = state.get('state') if state.get('state') in ('LOW_RISK', 'WATCH', 'AT_RISK', 'UNKNOWN') else None
            if not key:
                res = dict(state='UNKNOWN', reason='No RailCore key is free right now: none is stored, '
                                                   'or every key is used up. Nothing was requested.')
            elif any(c in ACCESS_STOP for c in codes):
                res = dict(state='STOPPED', reason=f'RailCore refused access (HTTP {codes[0]}). '
                                                   'Check the key and plan, then reset this trip.')
            elif 429 in codes:
                res = dict(state='UNKNOWN', reason='RailCore rate limit (HTTP 429). Not retried.')
            else:
                minutes = clock.timestamp() / 60
                res = f.evaluate(pair, trip['runs'], trip['route'], minutes, trip['extra'], None,
                                 refresh, previous_state=prev)
                second = latest[-1] if latest and res.get('refresh_status') == 'rechecked' else pair[1]
                res['times'], _ = serve.trip_times(pair[0], second, trip['route'][1], minutes)
        finally:
            if used < PER_CHECK:
                store.refund(clock, PER_CHECK - used)
        checked = clock.strftime('%H:%M')
        store.save_check(trip['id'], clock, res, used, KEEP_DAYS)
        stopped = res['reason'] if res['state'] == 'STOPPED' else (
            f"Trip ended: {res['state']}" if res['state'] in TERMINAL else None)
        changed = res['state'] != state.get('state')
        store.save_state(trip['id'], clock, res['state'], stopped, KEEP_DAYS)
        if changed and res['state'] not in QUIET:
            subject, body = message(trip, res, checked)
            notify(subject, body)
        return dict(trip=trip['id'], state=res['state'], changed=changed, calls=used,
                    p_last=res.get('p_last'))
    finally:
        store.unlock(trip['id'])


# ---------------------------------------------------------------- AWS wiring

def handler(event, context):
    import boto3  # in the Lambda runtime; tests call run() with fakes instead
    region = os.environ.get('AWS_REGION')
    store = DynamoStore(boto3.client('dynamodb', region_name=region), os.environ['TABLE'],
                        os.environ.get('DAILY_CAP', '30'), os.environ.get('MONTHLY_CAP', '150'))
    sns = boto3.client('sns', region_name=region)

    ssm = boto3.client('ssm', region_name=region)

    def get_param(name):
        # Read every run, never cached, so a replaced key takes effect at once.
        try:
            return ssm.get_parameter(Name=name, WithDecryption=True)['Parameter']['Value']
        except ssm.exceptions.ParameterNotFound:
            return None

    def notify(subject, body):
        sns.publish(TopicArn=os.environ['TOPIC'], Subject=subject, Message=body)

    names = [n for n in os.environ.get('KEY_PARAMS', '').split(',') if n]
    ring = keys.KeyRing([(n, get_param(n)) for n in names], store, datetime.now(f.IST))
    with keys.routed(ring, real_urlopen):  # every RailCore request picks the first free key
        out = run(event, store, notify, ring.first)
    print(json.dumps(out, default=str))  # trip, state and call count only; never the key
    return out
