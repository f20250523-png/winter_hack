"""RailCore key rotation (aws/keys.py) in the web page and the scheduled check.

A fake RailCore answers per key: it can refuse a key with 429, 402 or 403 and
otherwise serves the saved real 17-18 Dec run. No AWS, boto3 or network.
"""
import io
import sys
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'aws'))
import fog_keyless as f
import handler as h
import keys
import web
from store import DynamoStore
from test_aws_handler import FakeDynamo, TRIP
from test_aws_web import CHECK, REAL

K1, K2 = 'first-test-key', 'second-test-key'


class RailCore:
    def __init__(self, refuse=None):
        self.refuse = refuse or {}        # key -> (code, headers)
        self.sent = []                    # key used for each request that reached RailCore

    def __call__(self, req, timeout=None):
        key = req.get_header('X-railcore-key')
        self.sent.append(key)
        if key in self.refuse:
            code, hdrs = self.refuse[key]
            raise HTTPError(req.full_url, code, 'refused', hdrs, None)
        num = req.full_url.split('/trains/')[1].split('/')[0]
        day = req.full_url.split('date=')[1][:10]
        return io.BytesIO((REAL / f'{num}_{day}.json').read_bytes())


def site_get(db, rc, params, at=None, query=CHECK):
    store = DynamoStore(db, 'table', 20, 100, day_prefix='SITEDAY#', month_prefix='SITEMONTH#')
    event = {'rawPath': '/api/check', 'rawQueryString': query, 'requestContext': {'http': {'method': 'GET'}}}
    out = web.run(event, store, params.get, rc, now=at, key_names=['/k1', '/k2'])
    return __import__('json').loads(out['body']), store


def site_calls(db):
    return int(db.items.get(('BUDGET', 'SITEDAY#' + datetime.now(f.IST).date().isoformat()), {'calls': {'N': '0'}})['calls']['N'])


def test_used_up_key_switches_to_the_next_and_stays_parked():
    db, rc = FakeDynamo(), RailCore({K1: (429, {})})
    body, store = site_get(db, rc, {'/k1': K1, '/k2': K2})
    assert body['state'] == 'DEPARTED'
    assert rc.sent == [K1, K2, K2]               # first request switched, second went straight to key 2
    assert site_calls(db) == 2                   # one per request, the refusal is not counted
    assert store.parked_until('/k1') > int(datetime.now(f.IST).timestamp())
    rc.sent.clear()
    assert site_get(db, rc, {'/k1': K1, '/k2': K2})[0]['state'] == 'DEPARTED'
    assert rc.sent == [K2, K2]                    # parked key not tried again
    assert K1 not in repr(db.items) and K2 not in repr(db.items)


def test_parking_times():
    at = datetime.fromisoformat('2026-12-20T23:30:00+05:30')
    assert keys.parked_until(429, {}, at) == int(datetime.fromisoformat('2026-12-21T00:00:00+05:30').timestamp())
    assert keys.parked_until(429, {'Retry-After': '120'}, at) == int(at.timestamp()) + 120
    assert keys.parked_until(429, {'Retry-After': '5'}, at) == int(at.timestamp()) + 60
    assert keys.parked_until(402, {}, at) == int(datetime.fromisoformat('2027-01-01T00:00:00+05:30').timestamp())
    assert keys.parked_until(403, {}, at) == int(at.timestamp()) + 86400


def test_parked_key_comes_back_after_its_time():
    db = FakeDynamo()
    store = DynamoStore(db, 'table', 20, 100)
    store.park('/k1', int(datetime.fromisoformat('2026-12-21T00:00:00+05:30').timestamp()), 429)
    late = keys.KeyRing([('/k1', K1), ('/k2', K2)], store, datetime.fromisoformat('2026-12-20T23:59:00+05:30'))
    early = keys.KeyRing([('/k1', K1), ('/k2', K2)], store, datetime.fromisoformat('2026-12-21T00:01:00+05:30'))
    assert late.first() == K2 and early.first() == K1


def test_all_keys_used_up_then_site_spends_nothing():
    db, rc = FakeDynamo(), RailCore({K1: (429, {}), K2: (429, {})})
    first = site_get(db, rc, {'/k1': K1, '/k2': K2})[0]
    assert first['state'] == 'UNKNOWN'
    rc.sent.clear()
    again = site_get(db, rc, {'/k1': K1, '/k2': K2})[0]
    assert again['state'] == 'BUDGET' and rc.sent == []


def test_only_one_key_stored_still_works():
    db, rc = FakeDynamo(), RailCore()
    assert site_get(db, rc, {'/k1': K1})[0]['state'] == 'DEPARTED' and set(rc.sent) == {K1}


def scheduled(rc, params, at='2026-12-18T10:30:00+05:30'):
    db, sent = FakeDynamo(), []
    store = DynamoStore(db, 'table', 30, 150)
    clock = datetime.fromisoformat(at)
    ring = keys.KeyRing([(n, params.get(n)) for n in ('/k1', '/k2')], store, clock)
    with keys.routed(ring, rc):
        out = h.run(TRIP, store, lambda s, b: sent.append(b), ring.first, f.get_run, clock)
    return out, sent, db


def test_scheduled_check_switches_on_monthly_stop():
    rc = RailCore({K1: (402, {})})
    out, sent, db = scheduled(rc, {'/k1': K1, '/k2': K2})
    assert out['state'] == 'DEPARTED' and out['calls'] == 2 and rc.sent == [K1, K2, K2]


def test_scheduled_check_stops_only_when_every_key_is_refused():
    rc = RailCore({K1: (403, {}), K2: (403, {})})
    out, sent, db = scheduled(rc, {'/k1': K1, '/k2': K2})
    assert out['state'] == 'STOPPED' and 'HTTP 403' in sent[0]


def test_scheduled_check_with_no_key_requests_nothing():
    rc = RailCore()
    out, sent, db = scheduled(rc, {})
    assert out['state'] == 'UNKNOWN' and out['calls'] == 0 and rc.sent == []
    assert 'Nothing was requested' in sent[0]


def test_modules_restored():
    before = (f.urlopen, h.serve.urlopen)
    scheduled(RailCore(), {'/k1': K1})
    assert (f.urlopen, h.serve.urlopen) == before
