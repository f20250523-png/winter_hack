#!/usr/bin/env bash
# Fog Mode on AWS. Run from anywhere; uses profile aws-agent in ap-south-1 unless
# AWS_PROFILE / AWS_REGION say otherwise. The RailCore key is never handled here:
# you store it once yourself in SSM (see aws/README.md).
#
#   aws/deploy.sh deploy --date 2026-12-22 [--email you@example.com] [--every 20]
#                        [--from 5] [--to 9] [--cap 30] [--extra 0]
#                        [--site-cap 60] [--site-month 250]
#                        [--t1 12548 --t2 12280 --route JP,AGC,GWL --day 2,1]
#   aws/deploy.sh test      one check now (spends 2-3 RailCore calls)
#   aws/deploy.sh enable    turn the schedule on
#   aws/deploy.sh disable   turn the schedule off
#   aws/deploy.sh status    last state and today's RailCore calls
#   aws/deploy.sh site      print the web page address
#   aws/deploy.sh reset     forget this trip's last state so checks resume
#   aws/deploy.sh delete    remove everything this stack created
set -euo pipefail

export AWS_PROFILE="${AWS_PROFILE:-aws-agent}"
export AWS_REGION="${AWS_REGION:-ap-south-1}"
STACK="${FOGMODE_STACK:-fogmode}"
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"

out() { aws cloudformation describe-stacks --stack-name "$STACK" \
          --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
param() { aws cloudformation describe-stacks --stack-name "$STACK" \
          --query "Stacks[0].Parameters[?ParameterKey=='$1'].ParameterValue" --output text; }
trip_id() { echo "$(param Train1)-$(param Train2)-$(param Route | cut -d, -f2)-$(param TravelDate)"; }

set_state() {
  # Redeploy with every parameter as it is now, except the schedule state.
  local name k v; name="$(out ScheduleName)"; KEEP=()
  for k in NotifyEmail Train1 Train2 Route TravelDate DayOfRun ExtraMinutes ScheduleExpression DailyCallCap MonthlyCallCap KeyParameterName SecondKeyParameterName SiteDailyCallCap SiteMonthlyCallCap; do
    v="$(param "$k")"; [ "$v" = "None" ] && v=""; KEEP+=("$k=$v")
  done
  aws cloudformation deploy --stack-name "$STACK" --template-file "$HERE/template.yaml" \
    --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset \
    --parameter-overrides ScheduleState="$1" \
    "${KEEP[@]}"
  aws scheduler get-schedule --name "$name" --query '{schedule:Name,state:State,when:ScheduleExpression}' --output table
}

cmd="${1:-}"; shift || true
case "$cmd" in
  deploy)
    DATE=""; EMAIL=""; EVERY=20; FROM=5; TO=9; CAP=30; EXTRA=0; SITECAP=60; SITEMONTH=250
    T1=12548; T2=12280; ROUTE=JP,AGC,GWL; DAY=2,1
    while [ $# -gt 0 ]; do
      case "$1" in
        --date) DATE="$2";; --email) EMAIL="$2";; --every) EVERY="$2";; --from) FROM="$2";;
        --to) TO="$2";; --cap) CAP="$2";; --extra) EXTRA="$2";; --t1) T1="$2";; --t2) T2="$2";;
        --route) ROUTE="$2";; --day) DAY="$2";; --site-cap) SITECAP="$2";; --site-month) SITEMONTH="$2";; *) echo "unknown option $1" >&2; exit 2;;
      esac; shift 2
    done
    [[ "$DATE" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || { echo "--date YYYY-MM-DD is required" >&2; exit 2; }
    [[ "$EVERY" =~ ^(5|10|15|20|30)$ ]] || { echo "--every must be 5, 10, 15, 20 or 30" >&2; exit 2; }
    [[ "$FROM" =~ ^[0-9]+$ && "$TO" =~ ^[0-9]+$ && "$FROM" -le "$TO" && "$TO" -le 23 ]] || { echo "bad --from/--to" >&2; exit 2; }
    Y="${DATE:0:4}"; M="$((10#${DATE:5:2}))"; D="$((10#${DATE:8:2}))"
    CRON="cron(0/$EVERY $FROM-$TO $D $M ? $Y)"
    RUNS=$(( (TO - FROM + 1) * 60 / EVERY ))
    echo "Schedule: $CRON Asia/Kolkata, $RUNS checks, worst case $((RUNS * 3)) RailCore calls; cap $CAP a day."
    if [ $((RUNS * 3)) -gt "$CAP" ]; then
      echo "That window can need $((RUNS * 3)) calls but the cap is $CAP, so the last checks (nearest departure)" >&2
      echo "would be skipped. Shorten --from/--to, raise --every, or raise --cap (max 90)." >&2
      exit 2
    fi

    BUILD="$(mktemp -d)"; trap 'rm -rf "$BUILD"' EXIT
    cp "$HERE/handler.py" "$BUILD/index.py"; cp "$HERE/store.py" "$HERE/web.py" "$HERE/keys.py" "$ROOT/fog_keyless.py" "$ROOT/serve.py" "$ROOT/page.html" "$BUILD/"
    mkdir -p "$BUILD/tests/fixtures/real"   # the "departed" sample answer replays the real 17-18 Dec run
    cp "$ROOT"/tests/fixtures/real/12548_2026-12-17.json "$ROOT"/tests/fixtures/real/12280_2026-12-18.json "$BUILD/tests/fixtures/real/"
    (cd "$BUILD" && python3 -I -m zipfile -c code.zip index.py store.py web.py keys.py fog_keyless.py serve.py page.html tests)

    aws cloudformation validate-template --template-body "file://$HERE/template.yaml" >/dev/null
    aws cloudformation deploy --stack-name "$STACK" --template-file "$HERE/template.yaml" \
      --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset \
      --parameter-overrides NotifyEmail="$EMAIL" Train1="$T1" Train2="$T2" Route="$ROUTE" \
        TravelDate="$DATE" DayOfRun="$DAY" ExtraMinutes="$EXTRA" ScheduleExpression="$CRON" \
        ScheduleState=DISABLED DailyCallCap="$CAP" SiteDailyCallCap="$SITECAP" SiteMonthlyCallCap="$SITEMONTH"
    for FN in "$(out FunctionName)" "$(out SiteFunctionName)"; do
      aws lambda update-function-code --function-name "$FN" --zip-file "fileb://$BUILD/code.zip" \
        --query '{function:FunctionName,size:CodeSize}' --output table
      aws lambda wait function-updated-v2 --function-name "$FN"
    done
    echo "Deployed with the schedule OFF. Next: aws/deploy.sh test, then aws/deploy.sh enable."
    echo "Web page: $(out SiteUrl)"
    if [ -n "$EMAIL" ]; then echo "Confirm the SNS subscription from the email AWS just sent to $EMAIL."; fi
    ;;
  test)
    FN="$(out FunctionName)"; SCHED="$(out ScheduleName)"
    INPUT="$(aws scheduler get-schedule --name "$SCHED" --query 'Target.Input' --output text)"
    RESP="$(mktemp)"
    aws lambda invoke --function-name "$FN" --cli-binary-format raw-in-base64-out \
      --payload "$INPUT" "$RESP" --query '{status:StatusCode,error:FunctionError}' --output table
    cat "$RESP"; echo; rm -f "$RESP"
    ;;
  site)    out SiteUrl ;;
  enable)  set_state ENABLED ;;
  disable) set_state DISABLED ;;
  status)
    T="$(out TableName)"; ID="$(trip_id)"; DAYKEY="DAY#$(TZ=Asia/Kolkata date +%F)"
    echo "Trip $ID"
    aws dynamodb get-item --table-name "$T" --key "{\"pk\":{\"S\":\"$ID\"},\"sk\":{\"S\":\"STATE\"}}" \
      --query 'Item.{state:state.S,at:at.S,stopped:stopped.S}' --output table
    aws dynamodb get-item --table-name "$T" --key "{\"pk\":{\"S\":\"BUDGET\"},\"sk\":{\"S\":\"$DAYKEY\"}}" \
      --query 'Item.{calls_today:calls.N}' --output table
    aws scheduler get-schedule --name "$(out ScheduleName)" --query '{state:State,when:ScheduleExpression}' --output table
    ;;
  reset)
    T="$(out TableName)"; ID="$(trip_id)"
    aws dynamodb delete-item --table-name "$T" --key "{\"pk\":{\"S\":\"$ID\"},\"sk\":{\"S\":\"STATE\"}}"
    echo "Cleared the last state of $ID."
    ;;
  delete)
    aws cloudformation delete-stack --stack-name "$STACK"
    aws cloudformation wait stack-delete-complete --stack-name "$STACK"
    echo "Stack $STACK deleted. The SSM key parameter is yours and was left in place."
    ;;
  *) sed -n '2,15p' "$0"; exit 2 ;;
esac
