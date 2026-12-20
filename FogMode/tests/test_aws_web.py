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
KEY = 'test-key-not-real'
CHECK = 't1=12548&t2=12280&date=2026-12-18&day=2,1&route=JP,AGC,GWL&extra=0'


class Site:
    def __init__(self, cap=20, monthly=100, key=KEY, db=None):
        self.db = db or FakeDynamo()
        self.store = DynamoStore(self.db, 'table', cap, monthly, day_prefix='SITEDAY#', month_prefix='SITEMONTH#')
        self.params = {'/k1': key}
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
        if '/routes/trains' in url:
            return io.BytesIO(json.dumps({'data': {'trains': [
                {'train_number': '12280', 'train_name': 'TAJ EXPRESS', 'departure_time': '09:30',
                 'arrival_time': '11:50', 'running_days': ['MON'], 'duration_minutes': 140}]}}).encode())
        raise AssertionError(url)

    def get(self, path, query='', method='GET'):
        event = {'rawPath': path, 'rawQueryString': query,
                 'requestContext': {'http': {'method': method}}, 'headers': {}}
        out = web.run(event, self.store, self.params.get, self.opener, key_names=['/k1'])
        body = out['body']
        return out['statusCode'], (json.loads(body) if out['headers']['Content-Type'].startswith('application/json') else body), out

    def calls_today(self):
        return sum(int(v['calls']['N']) for (pk, sk), v in self.db.items.items() if sk.startswith('SITEDAY#'))


def test_page_and_samples():
    site = Site()
    code, body, out = site.get('/')
    assert code == 200 and '<title>' in body and 'acode' not in body
    assert out['headers']['X-Content-Type-Options'] == 'nosniff'
    for case in ('low', 'watch', 'risk', 'unknown', 'error', 'departed'):
        code, body, _ = site.get('/api/demo', 'case=' + case)
        assert code == 200 and body['demo'] is True
    assert site.urls == [] and site.db.items == {}


def test_site_monthly_cap_is_its_own():
    db = FakeDynamo()
    site = Site(monthly=4, db=db)
    site.get('/api/check', CHECK)                             # 2 of the site's 4 this month
    assert site.get('/api/check', CHECK)[1]['state'] == 'BUDGET'
    assert ('BUDGET', 'MONTH#2026-12') not in db.items       # the schedule's month count is untouched
    schedule = DynamoStore(db, 'table', 30, 150)
    assert schedule.reserve(__import__('datetime').datetime.now(f.IST), 3)[0]


def test_live_check_runs_the_detector_and_refunds():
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


def test_typing_a_station_name_costs_one_call():
    site = Site()
    for typed in ('agr', 'agra', 'agra c', 'agra cantt'):
        site.get('/api/stations', 'q=' + typed.replace(' ', '+'))
    assert len(site.urls) == 1 and 'q=agr&' in site.urls[0] and 'limit=50' in site.urls[0]
    best = site.get('/api/stations', 'q=agra+f')[1]['results']
    assert best[0]['code'] == 'AF' and len(site.urls) == 1


def test_lookups_survive_a_restart_and_are_shared():
    site = Site()
    site.get('/api/stations', 'q=agra')
    site.get('/api/trains', 'from=AGC&to=GWL&date=2026-12-22')
    again = Site(db=site.db)                      # new container, new /tmp, same table
    assert again.get('/api/stations', 'q=agra')[1]['results'][0]['code'] == 'AGC'
    assert again.get('/api/trains', 'from=AGC&to=GWL&date=2026-12-22')[1]['trains'][0]['number'] == '12280'
    assert again.urls == []


def test_no_match_in_the_first_three_letters_searches_the_full_text():
    site = Site()
    site.get('/api/stations', 'q=agrx')
    assert len(site.urls) == 2 and 'q=agrx&' in site.urls[1]
