"""DynamoDB storage shared by the scheduled check and the web page."""
import json

from fog_keyless import IST


class DynamoStore:
    """One table, pk/sk strings. Items:
    trip id / STATE         last state, stopped reason
    trip id / LOCK          lease while a check runs
    trip id / CHECK#<iso>   each answer (expires after KEEP_DAYS)
    BUDGET / DAY#<date>     RailCore calls the schedule reserved that IST day
    BUDGET / SITEDAY#<date> RailCore calls the web page reserved that IST day
    BUDGET / MONTH#<yyyy-mm> RailCore calls the schedule reserved that month
    BUDGET / SITEMONTH#<yyyy-mm> RailCore calls the web page reserved that month
    KEY / <ssm name>        a RailCore key parked until a time (no key values)
    CACHE / <lookup name>   a RailCore list lookup (stations, trains, day of run)
    """

    def __init__(self, client, table, daily_cap, monthly_cap, day_prefix='DAY#', month_prefix='MONTH#'):
        self.c, self.t = client, table
        self.daily, self.monthly = int(daily_cap), int(monthly_cap)
        self.day_prefix = day_prefix      # DAY# for the schedule, SITEDAY# for the web page
        self.month_prefix = month_prefix  # MONTH# for the schedule, SITEMONTH# for the web page

    def _key(self, pk, sk):
        return {'pk': {'S': pk}, 'sk': {'S': sk}}

    def get_state(self, trip):
        item = self.c.get_item(TableName=self.t, Key=self._key(trip, 'STATE'),
                               ConsistentRead=True).get('Item')
        if not item:
            return None
        return {k: v.get('S') for k, v in item.items() if 'S' in v}

    def lock(self, trip, clock, seconds):
        err = self.c.exceptions.ConditionalCheckFailedException
        now = int(clock.timestamp())
        try:
            self.c.put_item(TableName=self.t,
                            Item=dict(self._key(trip, 'LOCK'), until={'N': str(now + seconds)},
                                      expires={'N': str(now + 3600)}),
                            ConditionExpression='attribute_not_exists(pk) OR #u < :now',
                            ExpressionAttributeNames={'#u': 'until'},
                            ExpressionAttributeValues={':now': {'N': str(now)}})
            return True
        except err:
            return False

    def unlock(self, trip):
        self.c.delete_item(TableName=self.t, Key=self._key(trip, 'LOCK'))

    def _periods(self, clock):
        ist = clock.astimezone(IST)
        return ((f'{self.day_prefix}{ist.date().isoformat()}', self.daily, 3),
                (f'{self.month_prefix}{ist.strftime("%Y-%m")}', self.monthly, 40))

    def reserve(self, clock, n):
        err = self.c.exceptions.TransactionCanceledException
        items = []
        for sk, cap, keep in self._periods(clock):
            expires = int(clock.timestamp()) + keep * 86400
            items.append({'Update': {
                'TableName': self.t, 'Key': self._key('BUDGET', sk),
                'UpdateExpression': 'ADD calls :n SET expires = :e',
                'ConditionExpression': 'attribute_not_exists(calls) OR calls <= :room',
                'ExpressionAttributeValues': {':n': {'N': str(n)}, ':e': {'N': str(expires)},
                                              ':room': {'N': str(cap - n)}}}})
        try:
            self.c.transact_write_items(TransactItems=items)
            return True, None
        except err:
            return False, f'RailCore call cap reached ({self.daily} a day, {self.monthly} a month)'

    def refund(self, clock, n):
        for sk, _, _ in self._periods(clock):
            self.c.update_item(TableName=self.t, Key=self._key('BUDGET', sk),
                               UpdateExpression='ADD calls :n',
                               ExpressionAttributeValues={':n': {'N': str(-n)}})

    def save_check(self, trip, clock, res, used, keep_days):
        body = json.dumps(res, default=str)[:300000]
        self.c.put_item(TableName=self.t, Item=dict(
            self._key(trip, 'CHECK#' + clock.isoformat()),
            state={'S': res['state']}, calls={'N': str(used)}, result={'S': body},
            expires={'N': str(int(clock.timestamp()) + keep_days * 86400)}))

    def save_state(self, trip, clock, state, stopped, keep_days):
        item = dict(self._key(trip, 'STATE'), state={'S': state}, at={'S': clock.isoformat()},
                    expires={'N': str(int(clock.timestamp()) + keep_days * 86400)})
        if stopped:
            item['stopped'] = {'S': stopped}
        self.c.put_item(TableName=self.t, Item=item)

    def parked_until(self, name):
        item = self.c.get_item(TableName=self.t, Key=self._key('KEY', name), ConsistentRead=True).get('Item')
        return int(item['until']['N']) if item else 0

    def park(self, name, until, code):
        self.c.put_item(TableName=self.t, Item=dict(
            self._key('KEY', name), until={'N': str(int(until))}, code={'N': str(int(code))},
            expires={'N': str(int(until) + 7 * 86400)}))

    def cache_get(self, name, now):
        item = self.c.get_item(TableName=self.t, Key=self._key('CACHE', name)).get('Item')
        if not item or int(item['expires']['N']) <= int(now.timestamp()):
            return None
        return json.loads(item['data']['S'])

    def cache_put(self, name, data, now, days):
        body = json.dumps(data)
        if len(body) < 350000:  # DynamoDB items stop at 400 KB
            self.c.put_item(TableName=self.t, Item=dict(
                self._key('CACHE', name), data={'S': body},
                expires={'N': str(int(now.timestamp()) + int(days * 86400))}))
