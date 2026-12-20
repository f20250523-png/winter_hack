"""Deploy the private demo, run the local control panel or send a test alert."""
import argparse
import hashlib
import io
import json
import os
import re
import zipfile
from pathlib import Path

import boto3
from botocore.exceptions import BotoCoreError, ClientError, WaiterError

ROOT = Path(__file__).resolve().parent
STACK = 'fogmode-demo'
REGION = 'ap-south-1'
PARAMETER = '/fogmode/demo/railcore'


def bundle():
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as archive:
        for name in ('monitor.py', 'serve.py', 'fog_keyless.py'):
            archive.writestr(zipfile.ZipInfo(name), (ROOT / name).read_bytes(), zipfile.ZIP_DEFLATED)
    return data.getvalue()


def deploy(session, email):
    if not re.fullmatch(r'[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+', email):
        raise ValueError('Enter one valid email address.')
    key = os.environ.get('RAILCORE_KEY')
    if not key:
        raise ValueError('Open a new terminal with RAILCORE_KEY set.')
    account = session.client('sts').get_caller_identity()['Account']
    cf = session.client('cloudformation')
    template = (ROOT / 'alerts.yaml').read_text(encoding='utf-8')
    cf.validate_template(TemplateBody=template)
    try:
        cf.describe_stacks(StackName=STACK)
        exists = True
    except ClientError as e:
        if 'does not exist' not in e.response['Error']['Message']:
            raise
        exists = False
    s3 = session.client('s3')
    bucket = f'fogmode-demo-{account}-{REGION}'
    try:
        s3.create_bucket(Bucket=bucket, CreateBucketConfiguration={'LocationConstraint': REGION})
    except s3.exceptions.BucketAlreadyOwnedByYou:
        pass
    package = bundle()
    path = 'monitor-' + hashlib.sha256(package).hexdigest() + '.zip'
    s3.put_object(Bucket=bucket, Key=path, Body=package, ExpectedBucketOwner=account)
    session.client('ssm').put_parameter(Name=PARAMETER, Type='SecureString', Value=key, Overwrite=True)
    args = dict(StackName=STACK, TemplateBody=template, Capabilities=['CAPABILITY_IAM'],
                Parameters=[dict(ParameterKey=k, ParameterValue=v)
                            for k,v in [('Bucket',bucket),('ObjectKey',path),('Email',email)]])
    op = 'update' if exists else 'create'
    try:
        (cf.update_stack if exists else cf.create_stack)(**args)
    except ClientError as e:
        if 'No updates are to be performed' not in e.response['Error']['Message']:
            raise
    else:
        print('Waiting for CloudFormation. Check your inbox for the SNS confirmation.')
        cf.get_waiter('stack_'+op+'_complete').wait(StackName=STACK)
    print('Stack ready. Confirm the SNS subscription before testing.')


def invoke(client, event):
    response = client.invoke(FunctionName='fogmode-demo-monitor', InvocationType='RequestResponse',
                             Payload=json.dumps(event).encode())
    if response.get('FunctionError'):
        raise RuntimeError('Monitor invocation failed. Check the Lambda logs.')
    return json.loads(response['Payload'].read())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['deploy','serve','status','stop','test','preview'])
    action = parser.parse_args().action
    if action == 'preview':
        from monitor import example
        import time
        print(*example(time.time()), sep='\n\n')
        return
    session = boto3.Session(profile_name='fogmode', region_name=REGION)
    if action == 'deploy':
        deploy(session, input('One demo email address: ').strip())
        return
    client = session.client('lambda')
    if action == 'serve':
        import serve
        serve.H.monitor = staticmethod(lambda event: invoke(client, event))
        print('Fog Mode with AWS alerts at http://127.0.0.1:8765', flush=True)
        serve.HTTPServer(('127.0.0.1',8765), serve.H).serve_forever()
    else:
        print(invoke(client, {'action':action})['message'])


if __name__ == '__main__':
    try:
        main()
    except ClientError as e:
        raise SystemExit('AWS error ' + e.response['Error']['Code'] + ' during ' + e.operation_name)
    except WaiterError:
        raise SystemExit('Check the fogmode-demo stack Events tab in CloudFormation.')
    except BotoCoreError as e:
        raise SystemExit(type(e).__name__ + '. Check your connection and aws login --profile fogmode.')
    except (RuntimeError, ValueError) as e:
        raise SystemExit(str(e))
