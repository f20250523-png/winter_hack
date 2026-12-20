"""Offline AWS integration tests. No AWS sign-in, outbound email or train requests."""
import io
import json
import os
from pathlib import Path
import threading
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import zipfile

import pytest

pytest.importorskip('moto')
import boto3
from moto import mock_aws
from moto.sns import sns_backends
import aws_setup
import monitor as m
import serve

NOW = int(serve.ts('2026-12-20T13:00:00+05:30') * 60)
TRIP = dict(t1='11078', t2='99999', date='2026-12-20', d1='2', d2='1',
            r0='FDB', ic='AGC', r2='GWL', extra='0', src='railcore')


@pytest.fixture
def aws(monkeypatch):
    monkeypatch.setenv('AWS_DEFAULT_REGION', 'ap-south-1')
    monkeypatch.delenv('AWS_PROFILE', raising=False)
    monkeypatch.delenv('RAILCORE_KEY', raising=False)
    monkeypatch.setattr(serve, 'urlopen', lambda *a, **kw: pytest.fail('outbound route call'))
    monkeypatch.setattr(serve.f, 'urlopen', lambda *a, **kw: pytest.fail('outbound live call'))
    with mock_aws():
        table = boto3.resource('dynamodb').create_table(TableName='Journeys',
            KeySchema=[dict(AttributeName='id',KeyType='HASH')],
            AttributeDefinitions=[dict(AttributeName='id',AttributeType='S')],
            BillingMode='PAY_PER_REQUEST')
        sns = boto3.client('sns')
        topic = sns.create_topic(Name='Alerts')['TopicArn']
        sns.subscribe(TopicArn=topic, Protocol='email', Endpoint='demo@example.org')
        boto3.client('ssm').put_parameter(Name='/demo/key', Type='SecureString', Value='offline')
        monkeypatch.setenv('TOPIC', topic)
        monkeypatch.setenv('JOURNEYS', table.name)
        monkeypatch.setenv('PARAMETER', '/demo/key')
        sent = sns_backends[topic.split(':')[4]]['ap-south-1'].topics[topic].sent_notifications
        def call(action, tick=0, trip=TRIP):
            return m.handle(dict(action=action, trip=trip), table, sns, topic, NOW+tick*600)
        yield call, sent, table, sns


def test_real_engine_sns_and_ssm(aws, monkeypatch):
    call, sent, table, _ = aws
    snapshots = json.loads((Path(__file__).parent/'fixtures/real/agc_predictions_2026-12-20.json').read_text())
    class Clock(m.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromtimestamp(NOW, tz)
    monkeypatch.setattr(serve, 'datetime', Clock)
    # Tight original booking is artificial. Inbound and replacements are RailCore captures.
    second = dict(data=dict(train_number='99999',journey_date=TRIP['date'],
                  last_reported_at=serve.iso(NOW/60-1),stations=[
                      dict(station_code='AGC',scheduled_departure=serve.iso(NOW/60+95)),
                      dict(station_code='GWL')]))
    def run(pair,key):
        assert key == 'offline'
        return snapshots['11078'] if pair[0]=='11078' else second
    monkeypatch.setattr(serve.f,'get_run',run)
    monkeypatch.setattr(serve,'live_reader',lambda *args:lambda n,d:snapshots[n])
    monkeypatch.setattr(serve,'trains_between',lambda a,b,d:dict(trains=[
        dict(number='19326',dep='14:00'),dict(number='20424',dep='14:20')] if d==TRIP['date'] else []))
    assert call('start')['active']
    assert 'AT_RISK' in call('tick')['message']
    assert len(sent)==1
    _, body, title, *_ = sent[0]
    assert 'at risk' in title and '14:33' in body
    assert body.index('20424') < body.index('19326') and '15:40' in body and 'delay holds' in body
    assert 'offline' not in body and 'RAILCORE_KEY' not in os.environ
    assert table.get_item(Key=m.KEY)['Item']['sent']==['AT_RISK']


def test_schedule_retries_and_terminal_alert(aws, monkeypatch):
    call, sent, _, _ = aws
    previous = []
    states = iter(['LOW_RISK','WATCH','AT_RISK','AT_RISK','MISSED'])
    def evaluate(trip, prev, alerts):
        previous.append(prev)
        return dict(state=next(states))
    monkeypatch.setattr(m,'evaluate', evaluate)
    call('start')
    for tick in range(6):
        call('tick',tick)
        call('tick',tick)
    assert previous == ['Awaiting first check','LOW_RISK','WATCH','AT_RISK','AT_RISK']
    assert len(sent)==2 and 'missed' in sent[1][2]
    assert not call('status',6)['active']


def test_invalid_or_unconfirmed(aws):
    call, sent, _, sns = aws
    assert 'RailCore' in call('start',trip=dict(TRIP,src='loko'))['message']
    assert 'travel date' in call('start',trip=dict(TRIP,date='2026-12-21'))['message']
    sns.subscribe(TopicArn=os.environ['TOPIC'],Protocol='email',Endpoint='second@example.org')
    assert 'Confirm' in call('start')['message']
    assert 'Confirm' in call('test')['message'] and not sent
    class Pending:
        def list_subscriptions_by_topic(self, **kwargs):
            return dict(Subscriptions=[dict(Protocol='email',SubscriptionArn='PendingConfirmation')])
    assert not m.confirmed(Pending(), 'topic')


def test_stop_and_expiry(aws):
    call, sent, _, _ = aws
    call('start')
    assert not call('stop')['active']
    assert not call('tick')['active']
    call('start')
    assert not call('tick',12)['active'] and not sent


def test_api_limit_pauses_after_one_call(aws, monkeypatch):
    call, sent, _, _ = aws
    hits = []
    def deny(run,key):
        hits.append(run)
        return {'http':402}
    monkeypatch.setattr(serve.f,'get_run',deny)
    call('start')
    assert 'API_PAUSED' in call('tick')['message']
    assert not call('tick',1)['active'] and len(hits)==1 and not sent


def test_lambda_handler_test_message(aws):
    _,sent,table,_ = aws
    assert 'accepted' in m.handler({'action':'test'},None)['message']
    assert '[TEST]' in sent[0][2] and 'Simulated' in sent[0][1]
    assert 'Item' not in table.get_item(Key=m.KEY)


def test_local_monitor_route(monkeypatch):
    monkeypatch.setattr(serve.H,'monitor',staticmethod(lambda e: {'active':e['action']=='start'}))
    with serve.HTTPServer(('127.0.0.1',0),serve.H) as server:
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        root = f'http://127.0.0.1:{server.server_port}'
        try:
            assert b'data-monitor="on"' in urlopen(root,timeout=3).read()
            def submit(origin,action):
                req = Request(root+'/api/monitor',json.dumps(dict(action=action)).encode(),
                              {'Origin':origin,'Content-Type':'application/json'})
                return json.load(urlopen(req, timeout=3))
            assert submit(root,'start')['active']
            for origin,action in [('http://example.org','start'),(root,'tick'),(root,'test')]:
                with pytest.raises(HTTPError):
                    submit(origin,action)
        finally:
            server.shutdown()
            thread.join()


def test_bundle_allowlist():
    with zipfile.ZipFile(io.BytesIO(aws_setup.bundle())) as z:
        assert set(z.namelist()) == {'monitor.py','serve.py','fog_keyless.py'}
        assert z.testzip() is None


def test_start_does_not_replace_an_active_journey(aws):
    _, _, table, _ = aws
    trip = dict(TRIP,date=m.datetime.now(m.IST).date().isoformat())
    assert m.handler(dict(action='start',trip=trip),None)['active']
    first = table.get_item(Key=m.KEY)['Item']
    m.handler(dict(action='start',trip=dict(trip,t2='12345')),None)
    assert first == table.get_item(Key=m.KEY)['Item']


def test_stop_during_a_check(aws, monkeypatch):
    call, sent, _, _ = aws
    def late(*args):
        call('stop')
        return dict(state='AT_RISK')
    monkeypatch.setattr(m,'evaluate',late)
    call('start')
    assert not call('tick')['active'] and not sent


def test_check_limit(aws, monkeypatch):
    call, sent, _, _ = aws
    monkeypatch.setattr(m,'evaluate',lambda *args:dict(state='UNKNOWN'))
    call('start')
    for i in range(12):
        result=call('tick',i)
    assert not result['active'] and not sent
