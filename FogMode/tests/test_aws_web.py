"""Fog Mode web page on AWS (aws/web.py), with no AWS, boto3 or network.

RailCore is replaced by an opener that serves the saved real 17-18 Dec run, and
DynamoDB by the same in-memory stand-in the scheduled-check tests use.
"""
import io
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'aws'))
import fog_keyless as f
import serve
import web
from store import DynamoStore
from test_aws_handler import FakeDynamo

REAL = Path(__file__).parent / 'fixtures' / 'real'
KEY, CODE = 'test-key-not-real', 'test-code-not-real'
CHECK = 't1=12548&t2=12280&date=2026-12-18&day=2,1&route=JP,AGC,GWL&extra=0'


class Site:
    def __init__(self, cap=20, monthly=150, code=CODE, key=KEY):
        self.db = FakeDynamo()
        self.store = DynamoStore(self.db, 'table', cap, monthly, day_prefix='SITEDAY#')
        self.params = {'CODE_PARAM': code, 'KEY_PARAM': key}
        self.urls = []
        serve.CACHE = Path(tempfile.mkdtemp()) / 'lookups.json'

    def opener(self, req, timeout=None):
        url = req.full_url
        assert req.get_header('X-railcore-key') == KEY
        self.urls.append(url)
        if '/live?' in url:
            num = url.split('/trains/')[1].split('/')[0]
            day = url.split('date=')[1][:10]
            return io.BytesIO((REAL / f'{num}_{day}.json').read_bytes())
        if '/stations/search' in url:
            return io.BytesIO(json.dumps({'data': {'results': [
                {'station_code': 'AGC', 'display_name': 'Agra Cantt', 'city': 'Agra'},
                {'station_code': 'AF', 'display_name': 'Agra Fort', 'city': 'Agra'}]}}).encode())
        raise AssertionError(url)

    def get(self, path, query='', code=CODE, method='GET'):
        event = {'rawPath': path, 'rawQueryString': query,
                 'requestContext': {'http': {'method': method}},
                 'headers': {'x-fogmode-code': code} if code else {}}
        out = web.run(event, self.store, self.params.get, self.opener)
        body = out['body']
        return out['statusCode'], (json.loads(body) if out['headers']['Content-Type'].startswith('application/json') else body), out

    def calls_today(self):
        return sum(int(v['calls']['N']) for (pk, sk), v in self.db.items.items() if sk.startswith('SITEDAY#'))


def test_page_and_samples_are_open():
    site = Site()
    code, body, out = site.get('/', code=None)
    assert code == 200 and '<title>' in body and 'X-FogMode-Code' in body
    assert out['headers']['X-Content-Type-Options'] == 'nosniff'
    for case in ('low', 'watch', 'risk', 'unknown', 'error', 'departed'):
        code, body, _ = site.get('/api/demo', 'case=' + case, code=None)
        assert code == 200 and body['demo'] is True
    assert site.urls == [] and site.db.items == {}


def test_live_check_needs_the_code_and_spends_nothing_without_it():
    site = Site()
    for given in (None, 'wrong-code'):
        code, body, _ = site.get('/api/check', CHECK, code=given)
        assert code == 401 and body['state'] == 'LOCKED'
    code, body, _ = site.get('/api/stations', 'q=agra', code='wrong')
    assert code == 401 and body == {'results': [], 'note': {'error': 'LOCKED'}}
    assert site.urls == [] and site.db.items == {}


def test_no_code_set_means_live_times_are_off():
    site = Site(code=None)
    code, body, _ = site.get('/api/check', CHECK, code='anything')
    assert code == 401 and 'no access code' in body['reason'] and site.urls == []


def test_live_check_with_code_runs_the_detector_and_refunds():
    site = Site()
    code, body, out = site.get('/api/check', CHECK)
    assert code == 200 and body['state'] == 'DEPARTED'
    assert body['times']['plat1'] == '5' and body['times']['plat2'] == '1'
    assert len(site.urls) == 2 and site.calls_today() == 2   # 3 reserved, 1 refunded
    assert KEY not in out['body'] and 'RAILCORE_KEY' not in __import__('os').environ


def test_site_cap_blocks_before_any_request():
    site = Site(cap=4)
    site.get('/api/check', CHECK)                             # 2 used
    code, body, _ = site.get('/api/check', CHECK)             # 2 + 3 would pass 4
    assert body['state'] == 'BUDGET' and len(site.urls) == 2
    code, body, _ = site.get('/api/stations', 'q=agra')       # 2 + 1 fits
    assert len(site.urls) == 3


def test_lookup_cache_hit_is_refunded():
    site = Site()
    first = site.get('/api/stations', 'q=agra')[1]
    again = site.get('/api/stations', 'q=agra')[1]
    assert [r['code'] for r in first['results']] == ['AGC', 'AF'] == [r['code'] for r in again['results']]
    assert len(site.urls) == 1 and site.calls_today() == 1


def test_loko_is_off_and_other_methods_refused():
    site = Site()
    assert site.get('/api/check', CHECK + '&src=loko')[1]['state'] == 'LOKO_OFF'
    assert site.get('/api/check', CHECK, method='POST')[0] == 405
    assert site.get('/nope')[0] == 404
    assert site.urls == []


def test_missing_key_is_setup_and_costs_nothing():
    site = Site(key=None)
    assert site.get('/api/check', CHECK)[1]['state'] == 'SETUP'
    assert site.urls == [] and site.calls_today() == 0


def test_modules_restored_after_each_request():
    site = Site()
    before = (serve.urlopen, f.urlopen)
    site.get('/api/check', CHECK)
    assert (serve.urlopen, f.urlopen) == before
