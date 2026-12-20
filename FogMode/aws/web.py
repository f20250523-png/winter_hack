"""Fog Mode web page on AWS, served by a Lambda Function URL.

Same page and API as serve.py on your computer, open to anyone with the link, with
two differences:
  - every RailCore request is reserved in DynamoDB first, against the site's own daily
    and monthly caps (separate from the scheduled check's); unused reservations are
    refunded, and a route can never make more requests than it reserved,
  - Loko is off: AGENTS.md does not allow server-side Loko requests.
RailCore keys are read from SSM on each request, tried in order (keys.py), and are
never logged or returned.
"""
import os
os.environ.setdefault('FOGMODE_CACHE', '/tmp/fogmode-lookups.json')  # the package folder is read-only

import json
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs
from urllib.request import urlopen as real_urlopen

import fog_keyless as f
import serve
from store import DynamoStore
from keys import KeyRing, NoKey

HERE = Path(__file__).resolve().parent
PAGE = next((p for p in (HERE / 'page.html', HERE.parent / 'page.html') if p.exists()), HERE / 'page.html')
MOST = {'/api/check': 3, '/api/stations': 1, '/api/trains': 1, '/api/day': 1}
HEADERS = {'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
           'Referrer-Policy': 'no-referrer', 'Content-Security-Policy': "frame-ancestors 'none'"}


def reply(code, body, kind='application/json'):
    if not isinstance(body, str):
        body = json.dumps(body, allow_nan=False)
    return {'statusCode': code, 'headers': dict(HEADERS, **{'Content-Type': kind}), 'body': body}


def run(event, store, get_param, opener=real_urlopen, now=None, key_names=None):
    """One request. store, get_param and opener are injected so tests need no AWS."""
    http = (event.get('requestContext') or {}).get('http') or {}
    if http.get('method', 'GET') != 'GET':
        return reply(405, {'error': 'GET only'})
    path = event.get('rawPath') or '/'
    q = parse_qs(event.get('rawQueryString') or '')
    g = lambda k: q.get(k, [''])[0]

    if path == '/':
        return reply(200, PAGE.read_text(encoding='utf-8'), 'text/html; charset=utf-8')
    if path == '/api/demo':
        return reply(200, serve.demo(g('case') or 'watch'))
    if path not in MOST:
        return reply(404, {'error': 'not found'})

    if path == '/api/check' and g('src') == 'loko':
        return reply(200, {'state': 'LOKO_OFF', 'reason': 'Loko is not available on the hosted site'})

    clock = now or datetime.now(f.IST)
    names = key_names if key_names is not None else [n for n in os.environ.get('KEY_PARAMS', '').split(',') if n]
    ring = KeyRing([(n, get_param(n)) for n in names], store, clock)
    if ring.status() == 'used':  # keys stored but all used up: say so, spend nothing
        why = 'Every RailCore key this site has is used up for now'
        if path == '/api/check':
            return reply(200, {'state': 'BUDGET', 'reason': why})
        empty = {'/api/stations': 'results', '/api/trains': 'trains'}.get(path)
        return reply(200, dict({empty: []} if empty else {}, note={'error': 'BUDGET'}))
    most = MOST[path]
    ok, why = store.reserve(clock, most)
    if not ok:
        if path == '/api/check':
            return reply(200, {'state': 'BUDGET', 'reason': why})
        empty = {'/api/stations': 'results', '/api/trains': 'trains'}.get(path)
        return reply(200, dict({empty: []} if empty else {}, note={'error': 'BUDGET'}))

    used = 0

    send = ring.opener(opener)

    def counted(req, timeout=None):
        nonlocal used
        if used >= most:  # never more requests than were reserved
            raise HTTPError(getattr(req, 'full_url', ''), 429, 'Fog Mode site cap', {}, None)
        used += 1  # one per request, even if it switches keys: RailCore does not count refusals
        try:
            return send(req, timeout=timeout)
        except NoKey:
            used -= 1  # nothing was sent
            raise

    key = ring.first()
    saved = serve.urlopen, f.urlopen
    serve.urlopen = f.urlopen = counted
    if key:
        os.environ['RAILCORE_KEY'] = key
    try:
        try:
            if path == '/api/check':
                out = serve.check(q)
            elif path == '/api/stations':
                out = serve.stations(g('q'))
            elif path == '/api/trains':
                out = serve.trains_between(g('from').upper(), g('to').upper(), g('date'))
            else:
                out = serve.run_day(g('train').upper(), g('station').upper())
        except (ValueError, TypeError, KeyError, IndexError, OSError) as exc:
            out = (dict(state='UNKNOWN', reason=str(exc)) if path == '/api/check'
                   else dict(note={'error': 'INPUT', 'detail': str(exc)}))
    finally:
        serve.urlopen, f.urlopen = saved
        os.environ.pop('RAILCORE_KEY', None)
        if used < most:
            store.refund(clock, most - used)
    return reply(200, out)


def handler(event, context):
    import boto3  # in the Lambda runtime; tests call run() with fakes instead
    region = os.environ.get('AWS_REGION')
    store = DynamoStore(boto3.client('dynamodb', region_name=region), os.environ['TABLE'],
                        os.environ.get('SITE_DAILY_CAP', '20'), os.environ.get('SITE_MONTHLY_CAP', '100'),
                        day_prefix='SITEDAY#', month_prefix='SITEMONTH#')
    ssm = boto3.client('ssm', region_name=region)

    def get_param(name):
        try:
            return ssm.get_parameter(Name=name, WithDecryption=True)['Parameter']['Value']
        except ssm.exceptions.ParameterNotFound:
            return None

    out = run(event, store, get_param)
    print(json.dumps({'path': event.get('rawPath'), 'status': out['statusCode']}))  # never headers or keys
    return out
