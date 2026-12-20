"""One private Fog Mode demo. EventBridge and the local app invoke this Lambda."""
import os
import re
import time
import uuid
from datetime import datetime

import boto3
from botocore.exceptions import ClientError

import serve
from fog_keyless import IST

KEY = {'id': 'demo'}
ALERTS = {'AT_RISK': 'Connection at risk', 'MISSED': 'Connection missed',
          'DISRUPTED': 'Journey disrupted'}
STOP = {'MISSED', 'DEPARTED', 'DISRUPTED', 'RUN_NOT_FOUND', 'RUN_MISMATCH',
        'ROUTE_UNVERIFIED', 'SETUP', 'API_PAUSED'}


def journey(trip, now):
    """Only accept the same-day RailCore form fields. Never poll Loko."""
    if not isinstance(trip, dict) or trip.get('src') != 'railcore':
        raise ValueError('Select RailCore for background monitoring.')
    if trip.get('date') != datetime.fromtimestamp(now, IST).date().isoformat():
        raise ValueError('Start monitoring on your travel date in India.')
    for keys, pattern in [(('r0','ic','r2'), '[A-Z]{2,5}'), (('t1','t2'), '[0-9A-Z]{4,6}'),
                          (('d1','d2'), '[1-9]'), (('extra',), '[0-9]{1,2}')]:
        if any(not re.fullmatch(pattern, str(trip.get(k,''))) for k in keys):
            raise ValueError('Check your trip details and day of run.')
    if int(trip['extra']) > 60:
        raise ValueError('Extra walking time cannot exceed 60 minutes.')
    return {k:str(trip[k]) for k in ('r0','ic','r2','date','t1','t2','d1','d2','extra')}


def evaluate(trip, previous, sent):
    key = boto3.client('ssm').get_parameter(Name=os.environ['PARAMETER'], WithDecryption=True)
    os.environ['RAILCORE_KEY'] = key['Parameter']['Value']
    q = {k:[trip[k]] for k in ('date','t1','t2','extra')}
    q.update(route=[','.join(trip[k] for k in ('r0','ic','r2'))],
             day=[trip['d1']+','+trip['d2']], prev=[previous])
    try:
        return serve.check(q, already_sent=sent, background=True)
    finally:
        os.environ.pop('RAILCORE_KEY', None)


def stamp(value):
    return datetime.fromisoformat(value).astimezone(IST).strftime('%d %b %H:%M')


def message(trip, result, test=False):
    state = result['state']
    title = ('[TEST] ' if test else '') + 'Fog Mode - ' + ALERTS[state] + ' at ' + trip['ic']
    lines = ['Simulated journey for testing only.'] if test else []
    lines.append(f"{trip['t1']} to {trip['t2']} at {trip['ic']} on {trip['date']} (IST)")
    lines.append(ALERTS[state] + '.')
    times = result.get('times', {})
    for field, label in [('arr_actual','Arrived'), ('arr_expected','Expected arrival'),
                         ('dep_actual','Departed'), ('dep_expected','Expected departure'),
                         ('dep_booked','Scheduled departure')]:
        if field == 'arr_expected' and times.get('arr_actual'):
            continue
        if field in ('dep_expected','dep_booked') and times.get('dep_actual'):
            continue
        if times.get(field):
            lines.append(label + ' ' + stamp(times[field]))
    if result.get('stale1') or result.get('stale2') or result.get('data_delayed'):
        lines.append('Some reports are old. Confirm times at the station.')
    elif result.get('p_last') is not None:
        lines.append(f"Estimated miss risk {result['p_last']:.0%}.")
    options = result.get('alternatives', {}).get('options', [])
    if options:
        lines.append(f"Next options from {trip['ic']} to {trip['r2']}")
        for t in options:
            basis = 'live estimate' if t['live'] else 'timetable only'
            lines.append(f"{t['number']} {t['name']} leaves {stamp(t['departure'])} ({basis}).")
            if t['relies_on_delay']:
                lines.append('Only works if the delay holds.')
    else:
        lines.append('No alternative verified. Ask at the station for the next service.')
    lines.append('Recheck departures, platforms and seats before changing plans.')
    return title, '\n'.join(lines)


def example(now):
    trip = dict(t1='12548', t2='12280', ic='AGC', r2='GWL',
                date=datetime.fromtimestamp(now, IST).date().isoformat())
    return message(trip, serve.demo('risk'), True)


def confirmed(sns, topic):
    page = sns.list_subscriptions_by_topic(TopicArn=topic)
    subs = page['Subscriptions']
    return (not page.get('NextToken') and len(subs) == 1 and subs[0]['Protocol'] == 'email'
            and subs[0]['SubscriptionArn'].startswith('arn:'))


def status(item, now):
    if not item:
        return {'active':False, 'message':'Email monitoring is off.'}
    t = item['trip']
    active = now < item['until'] and item['active']
    until = datetime.fromtimestamp(int(item['until']), IST).strftime('%d %b %H:%M')
    label = f"Monitoring until {until} IST" if active else 'Monitoring stopped'
    return dict(active=active, message=f"{label} · {t['t1']} to {t['t2']} at {t['ic']} · {item['last']}")


def handle(event, table, sns, topic, now):
    action = event.get('action')
    if action == 'test':
        if not confirmed(sns, topic):
            return {'message':'Confirm exactly one SNS email subscription first.'}
        subject, body = example(now)
        sns.publish(TopicArn=topic, Subject=subject, Message=body)
        return {'message':'SNS accepted the simulated alert. Check your inbox.'}
    item = table.get_item(Key=KEY, ConsistentRead=True).get('Item')
    if action == 'status':
        return status(item, now)
    if action == 'stop':
        table.delete_item(Key=KEY)
        return status(None, now)
    if action == 'start':
        try:
            trip = journey(event.get('trip'), now)
        except ValueError as exc:
            return {'message':str(exc)}
        if not confirmed(sns, topic):
            return {'message':'Confirm exactly one SNS email subscription first.'}
        new = dict(KEY, trip=trip, active=True, token=uuid.uuid4().hex, until=now+7200,
                   expires=now+86400, due=now, checks=0, sent=[], last='Awaiting first check')
        table.put_item(Item=new, ConditionExpression='attribute_not_exists(#id) OR #a = :off OR #u <= :now',
                       ExpressionAttributeNames={'#id':'id','#a':'active','#u':'until'},
                       ExpressionAttributeValues={':off':False, ':now':now})
        return status(new, now)
    if action != 'tick' or not status(item, now)['active'] or item['due'] > now or item['checks'] >= 12:
        return status(item, now)

    # A conditional claim stops duplicate EventBridge invocations. A stopped or
    # replaced journey cannot be resurrected by a late result.
    old = item['token']
    item.update(token=uuid.uuid4().hex, due=now+540, checks=item['checks']+1)
    def save(expected):
        table.put_item(Item=item, ConditionExpression='#token = :expected',
                       ExpressionAttributeNames={'#token':'token'}, ExpressionAttributeValues={':expected':expected})
    save(old)
    result = evaluate(item['trip'], item['last'], item['sent'])
    state = result['state']
    if state in ALERTS and state not in item['sent']:
        if not confirmed(sns, topic):
            item.update(active=False, last='Email subscription unavailable')
            save(item['token'])
            return status(item, now)
        subject, body = message(item['trip'], result)
        current = table.get_item(Key=KEY, ConsistentRead=True).get('Item', {})
        if current.get('token') != item['token']:
            return status(current, now)
        sns.publish(TopicArn=topic, Subject=subject, Message=body)
        item['sent'].append(state)
    item.update(last=state, active=state not in STOP and item['checks'] < 12)
    save(item['token'])
    return status(item, now)


def handler(event, context):
    table = boto3.resource('dynamodb').Table(os.environ['JOURNEYS'])
    try:
        return handle(event, table, boto3.client('sns'), os.environ['TOPIC'], int(time.time()))
    except ClientError as exc:
        if exc.response['Error']['Code'] != 'ConditionalCheckFailedException':
            raise
        return status(table.get_item(Key=KEY, ConsistentRead=True).get('Item'), int(time.time()))
