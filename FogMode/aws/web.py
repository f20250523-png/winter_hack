"""Fog Mode web page on AWS, served by a Lambda Function URL.

Same page and API as serve.py on your computer, with three differences:
  - live checks and list lookups need the site's access code (X-FogMode-Code header),
    kept in SSM; the sample answers under /api/demo stay open to anyone,
  - every RailCore request is reserved in DynamoDB first, against the site's own daily
    cap and the month cap shared with the scheduled check; unused reservations are
    refunded, and a route can never make more requests than it reserved,
  - Loko is off: AGENTS.md does not allow server-side Loko requests.
The RailCore key and the access code are read from SSM on each request and are
never logged or returned.
"""
import os
os.environ.setdefault('FOGMODE_CACHE', '/tmp/fogmode-lookups.json')  # the package folder is read-only

import hmac
import json
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs
from urllib.request import urlopen as real_urlopen

import fog_keyless as f
import serve
from store import DynamoStore

HERE = Path(__file__).resolve().parent
PAGE = next((p for p in (HERE / 'page.html', HERE.parent / 'page.html') if p.exists()), HERE / 'page.html')
MOST = {'/api/check': 3, '/api/stations': 1, '/api/trains': 1, '/api/day': 1}
HEADERS = {'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
           'Referrer-Policy': 'no-referrer', 'Content-Security-Policy': "frame-ancestors 'none'"}


def reply(code, body, kind='application/json'):
    if not isinstance(body, str):
        body = json.dumps(body, allow_nan=False)
    return {'statusCode': code, 'headers': dict(HEADERS, **{'Content-Type': kind}), 'body': body}


def locked(path, why):
    if path == '/api/check':
        return reply(401, {'state': 'LOCKED', 'reason': why})
    empty = {'/api/stations': 'results', '/api/trains': 'trains'}.get(path)
    out = {'note': {'error': 'LOCKED'}}
    if empty:
        out[empty] = []
    return reply(401, out)


def run(event, store, get_param, opener=real_urlopen, now=None):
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

    code = get_param('CODE_PARAM')
    given = ((event.get('headers') or {}).get('x-fogmode-code') or '').strip()
    if not code:
        return locked(path, 'This site has no access code set, so live times are off.')
    if not given or not hmac.compare_digest(given.encode(), code.encode()):
        return locked(path, 'Live times on this site need its access code.')
    if path == '/api/check' and g('src') == 'loko':
        return reply(200, {'state': 'LOKO_OFF', 'reason': 'Loko is not available on the hosted site'})

    clock = now or datetime.now(f.IST)
    most = MOST[path]
    ok, why = store.reserve(clock, most)
    if not ok:
        if path == '/api/check':
            return reply(200, {'state': 'BUDGET', 'reason': why})
        empty = {'/api/stations': 'results', '/api/trains': 'trains'}.get(path)
        return reply(200, dict({empty: []} if empty else {}, note={'error': 'BUDGET'}))

    used = 0

    def counted(req, timeout=None):
        nonlocal used
        if used >= most:  # never more requests than were reserved
            raise HTTPError(getattr(req, 'full_url', ''), 429, 'Fog Mode site cap', {}, None)
        used += 1
        return opener(req, timeout=timeout)

    key = get_param('KEY_PARAM')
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
                        os.environ.get('SITE_DAILY_CAP', '20'), os.environ.get('MONTHLY_CAP', '150'),
                        day_prefix='SITEDAY#')
    ssm = boto3.client('ssm', region_name=region)

    def get_param(env_name):
        try:
            return ssm.get_parameter(Name=os.environ[env_name], WithDecryption=True)['Parameter']['Value']
        except ssm.exceptions.ParameterNotFound:
            return None

    out = run(event, store, get_param)
    print(json.dumps({'path': event.get('rawPath'), 'status': out['statusCode']}))  # never headers or keys
    return out
