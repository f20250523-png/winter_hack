# Fog Mode on AWS

On the morning of a trip, EventBridge Scheduler runs a Lambda every few minutes.
The Lambda runs the same check as the local page (`fog_keyless.py`, unchanged),
stores each answer in DynamoDB, and emails you through SNS when the state changes
(for example LOW_RISK to WATCH). It stops calling RailCore once the second train
has left, or if RailCore refuses the key.

Everything is in ap-south-1 under the `aws-agent` profile, in one CloudFormation
stack called `fogmode`.

## RailCore calls

RailCore's free plan allows 100 calls a day and 500 a month, shared with
everything else that uses the key. Each check uses 2 calls, or 3 when it
re-reads the second train. The Lambda reserves 3 calls in DynamoDB before
calling and refunds what it did not use. It stops at `--cap` a day
(default 30) and 150 a month. Failed runs are never retried.

## One-time: store the key (you do this, not Claude)

Run this in your own terminal. It asks for the key without showing it and keeps it
encrypted in SSM Parameter Store. It never goes into the template, the Lambda
settings or a log.

```sh
read -s "K?RailCore key: "; echo
aws ssm put-parameter --profile aws-agent --region ap-south-1 \
  --name /fogmode/railcore-key --type SecureString --value "$K" --overwrite >/dev/null \
  && echo stored; unset K
```

## The web page

`aws/deploy.sh site` prints its address, a Lambda Function URL in ap-south-1.
Anyone with the link can load the page and the sample answers. Live checks and
station or train lookups need the site's access code. The code is kept in SSM, and the
page asks for it once and remembers it in that browser. Each lookup or check is
reserved against its own cap of 20 RailCore calls a day, separate from the
schedule's cap. The schedule and the site share the 150-a-month cap. Loko is off
on the hosted site.

Set or change the code yourself. Use something long, because the page is public:

```sh
read -s "C?Site access code: "; echo
aws ssm put-parameter --profile aws-agent --region ap-south-1 \
  --name /fogmode/site-code --type SecureString --value "$C" --overwrite >/dev/null \
  && echo stored; unset C
```

## Use

```sh
aws/deploy.sh deploy --date 2026-12-22 --email you@example.com --every 20 --from 6 --to 10 --cap 45
aws/deploy.sh test      # one check now, 2-3 RailCore calls
aws/deploy.sh enable    # start the schedule
aws/deploy.sh status    # last state and today's calls
aws/deploy.sh site      # web page address
aws/deploy.sh disable   # stop the schedule
aws/deploy.sh reset     # clear the last state, so a stopped trip is checked again
aws/deploy.sh delete    # remove the stack (the SSM key stays)
```

`--date` is the day you change trains at the change station. The schedule
only fires on that date, between `--from` and `--to` o'clock IST.
Deploying always leaves the schedule off.

## Tests

`python -m pytest -q tests/test_aws_handler.py tests/test_aws_web.py` uses an in-memory stand-in
for DynamoDB and the saved 17 and 18 Dec run. It covers:

- the daily and monthly caps
- refunds
- the lock that stops two checks overlapping
- emails only on a change of state
- stopping after a 401, 402 or 403
- passing the previous state to the detector
- that the key is never stored
