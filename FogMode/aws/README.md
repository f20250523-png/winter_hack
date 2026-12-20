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

## A second RailCore key (optional)

Store it the same way under `/fogmode/railcore-key-2`. Both Lambdas try the
first key and switch to the second when RailCore turns the first away. A key
that hit its daily limit (HTTP 429) is set aside until midnight India time, or
for as long as RailCore's Retry-After says. One that hit its monthly limit (402)
is set aside until the 1st of next month, and one that is refused (401 or 403)
for a day. A refused request isn't counted by RailCore, so switching costs
nothing extra. DynamoDB records which key is set aside, by its SSM name only.
The site and schedule caps above still apply.

```sh
read -s "K?Second RailCore key: "; echo
aws ssm put-parameter --profile aws-agent --region ap-south-1 \
  --name /fogmode/railcore-key-2 --type SecureString --value "$K" --overwrite >/dev/null \
  && echo stored; unset K
```

## The web page

`aws/deploy.sh site` prints its address, a Lambda Function URL in ap-south-1.
It is open to anyone with the link, with no sign-in or code. Because every live
check or lookup spends your RailCore calls, the site has its own caps of 60
calls a day and 250 a month (`SiteDailyCallCap`, `SiteMonthlyCallCap`; change them
with `--site-cap` and `--site-month`). List lookups are cached in DynamoDB for every
visitor. Station search asks RailCore once per 3-letter start, for example "agr",
and matches longer text against those 50 stations, so typing a name costs about
one call. They are
separate from the schedule's caps, so visitors can never use up a trip's checks.
When a cap is reached, the page says so and suggests trying again later. Loko
is off on the hosted site.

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
