"""Fog Mode on AWS: the scheduled check, with an in-memory stand-in for DynamoDB.

No AWS, boto3 or network. The stand-in implements only the item operations
handler.DynamoStore uses, with the same condition semantics, so the lock, the
RailCore call budget and the refunds are exercised as they run in Lambda.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'aws'))
import fog_keyless as f
import handler as h

REAL = Path(__file__).parent / 'fixtures' / 'real'
TRIP = dict(t1='12548', t2='12280', route='JP,AGC,GWL', date='2026-12-18', day='2,1', extra=0)
KEY = 'test-key-not-real'


class Cond(Exception):
    pass


class Cancelled(Exception):
    pass


class FakeDynamo:
    class exceptions:
        ConditionalCheckFailedException = Cond
        TransactionCanceledException = Cancelled

    def __init__(self):
        self.items = {}

    @staticmethod
    def _k(key):
        return key['pk']['S'], key['sk']['S']

    def get_item(self, TableName, Key, ConsistentRead=False):
        item = self.items.get(self._k(Key))
        return {'Item': dict(item)} if item else {}

    def put_item(self, TableName, Item, ConditionExpression=None, **kw):
        k = (Item['pk']['S'], Item['sk']['S'])
        old = self.items.get(k)
        if ConditionExpression:  # only the lock uses one
            now = int(kw['ExpressionAttributeValues'][':now']['N'])
            if old and int(old['until']['N']) >= now:
                raise Cond()
        self.items[k] = dict(Item)

    def delete_item(self, TableName, Key):
        self.items.pop(self._k(Key), None)

    def _add(self, key, n):
        k = self._k(key)
        item = self.items.setdefault(k, {'pk': key['pk'], 'sk': key['sk']})
        item['calls'] = {'N': str(int(item.get('calls', {'N': '0'})['N']) + n)}

    def update_item(self, TableName, Key, UpdateExpression, ExpressionAttributeValues, **kw):
        self._add(Key, int(ExpressionAttributeValues[':n']['N']))

    def transact_write_items(self, TransactItems):
        for t in TransactItems:  # all conditions first, then all writes
            u = t['Update']
            item = self.items.get(self._k(u['Key']))
            room = int(u['ExpressionAttributeValues'][':room']['N'])
            if item and 'calls' in item and int(item['calls']['N']) > room:
                raise Cancelled()
        for t in TransactItems:
            self._add(t['Update']['Key'], int(t['Update']['ExpressionAttributeValues'][':n']['N']))

    def calls_on(self, day):
        return int(self.items.get(('BUDGET', 'DAY#' + day), {'calls': {'N': '0'}})['calls']['N'])


def real(num, day, refresh=False):
    return json.loads((REAL / f'{num}_{day}.json').read_text())


class Rig:
    def __init__(self, daily=30, monthly=150, bodies=None):
        self.db = FakeDynamo()
        self.store = h.DynamoStore(self.db, 'table', daily, monthly)
        self.sent, self.calls = [], []
        self.bodies = bodies

    def get_run(self, run, key, refresh=False):
        assert key == KEY
        self.calls.append((run, refresh))
        return self.bodies if self.bodies is not None else real(*run)

    def check(self, at='2026-12-18T10:30:00+05:30'):
        return h.run(TRIP, self.store, lambda s, b: self.sent.append((s, b)), lambda: KEY,
                     self.get_run, datetime.fromisoformat(at))


def test_departed_trip_emails_once_then_stops_calling():
    rig = Rig()
    out = rig.check()
    assert out['state'] == 'DEPARTED' and out['changed'] and out['calls'] == 2
    assert len(rig.sent) == 1
    subject, body = rig.sent[0]
    assert "can't tell whether you were on it" in body and 'does not know whether you boarded' in body
    assert '09:53' in body and 'platform 1' in body and '06:43' in body and 'platform 5' in body
    assert rig.db.calls_on('2026-12-18') == 2          # 3 reserved, 1 refunded
    again = rig.check('2026-12-18T10:50:00+05:30')
    assert again['skipped'] == 'stopped' and len(rig.calls) == 2 and len(rig.sent) == 1


def test_daily_cap_stops_before_calling_railcore():
    rig = Rig(daily=6, bodies={'http': 429})
    assert rig.check('2026-12-21T06:00:00+05:30')['calls'] == 2
    assert rig.check('2026-12-21T06:20:00+05:30')['calls'] == 2
    third = rig.check('2026-12-21T06:40:00+05:30')    # 4 used, 3 more would pass 6
    assert third['skipped'] == 'budget' and len(rig.calls) == 4
    assert rig.db.calls_on('2026-12-21') == 4


def test_monthly_cap_also_binds():
    rig = Rig(daily=30, monthly=4, bodies={'http': 429})
    rig.check('2026-12-21T06:00:00+05:30')        # 2 used; 3 more would pass 4
    assert rig.check('2026-12-22T06:00:00+05:30')['skipped'] == 'budget'


def test_email_only_when_state_changes_and_429_is_not_retried():
    rig = Rig(bodies={'http': 429})
    rig.check('2026-12-21T06:00:00+05:30')
    rig.check('2026-12-21T06:20:00+05:30')
    assert len(rig.sent) == 1 and 'rate limit' in rig.sent[0][1]
    assert len(rig.calls) == 4 and not any(r for _, r in rig.calls)


def test_access_refusal_stops_the_trip():
    rig = Rig(bodies={'http': 403})
    out = rig.check('2026-12-21T06:00:00+05:30')
    assert out['state'] == 'STOPPED' and 'HTTP 403' in rig.sent[0][1]
    assert rig.check('2026-12-21T06:20:00+05:30')['skipped'] == 'stopped' and len(rig.calls) == 2


def test_previous_state_reaches_the_detector():
    seen, states = [], iter(['AT_RISK', 'AT_RISK', 'WATCH'])
    real_evaluate, real_times = h.f.evaluate, h.serve.trip_times

    def fake(pair, runs, route, now, extra, revised, refresh, *, previous_state=None):
        seen.append(previous_state)
        return dict(state=next(states), reason='test', p_last=.5)
    h.f.evaluate, h.serve.trip_times = fake, lambda *a: ({}, {})
    try:
        rig = Rig()
        for t in ('06:00', '06:20', '06:40'):
            rig.check(f'2026-12-21T{t}:00+05:30')
    finally:
        h.f.evaluate, h.serve.trip_times = real_evaluate, real_times
    assert seen == [None, 'AT_RISK', 'AT_RISK']
    assert [s for s, _ in rig.sent] == ['Fog Mode at risk: 12548 to 12280 at Agra Cantt',
                                        'Fog Mode watch: 12548 to 12280 at Agra Cantt']
    assert 'about 50 in 100' in rig.sent[0][1]


def test_refresh_call_is_counted():
    real_evaluate = h.f.evaluate

    def fake(pair, runs, route, now, extra, revised, refresh, *, previous_state=None):
        refresh(runs[1])
        return dict(state='WATCH', reason='test', refresh_status='rechecked')
    h.f.evaluate = fake
    try:
        rig = Rig()
        out = rig.check('2026-12-18T06:00:00+05:30')
    finally:
        h.f.evaluate = real_evaluate
    assert out['calls'] == 3 and rig.calls[-1][1] is True
    assert rig.db.calls_on('2026-12-18') == 3


def test_overlapping_run_is_skipped_without_calls():
    rig = Rig()
    now = datetime.fromisoformat('2026-12-18T10:30:00+05:30')
    assert rig.store.lock('12548-12280-AGC-2026-12-18', now, 90)
    assert rig.check('2026-12-18T10:30:30+05:30')['skipped'] == 'another check is running'
    assert rig.calls == []
    assert rig.check('2026-12-18T10:32:00+05:30')['state'] == 'DEPARTED'  # lease expired


def test_key_is_never_stored():
    rig = Rig()
    rig.check()
    assert KEY not in repr(rig.db.items) and KEY not in json.dumps(rig.sent)


def test_bad_trip_spends_nothing():
    rig = Rig()
    out = h.run(dict(TRIP, t1='12 548'), rig.store, None, None, rig.get_run)
    assert out['skipped'] == 'bad trip' and rig.calls == [] and rig.db.items == {}


def test_failure_refunds_the_reservation():
    rig = Rig()

    def broken():
        raise RuntimeError('ssm unavailable')
    try:
        h.run(TRIP, rig.store, rig.sent.append, broken, rig.get_run,
              datetime.fromisoformat('2026-12-21T06:00:00+05:30'))
    except RuntimeError:
        pass
    assert rig.db.calls_on('2026-12-21') == 0
    assert ('12548-12280-AGC-2026-12-18', 'LOCK') not in rig.db.items


def test_run_not_found_is_quiet_until_a_real_state():
    rig = Rig(bodies={'http': 404})
    assert rig.check('2026-12-21T05:00:00+05:30')['state'] == 'RUN_NOT_FOUND'
    assert rig.sent == []
    rig.bodies = {'http': 429}
    rig.check('2026-12-21T05:20:00+05:30')
    assert len(rig.sent) == 1 and 'rate limit' in rig.sent[0][1]
