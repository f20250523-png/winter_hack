# Fog Mode email demo

One active journey at a time. One confirmed SNS email address. The existing web page runs on your laptop. AWS runs the monitor after you close the page.

## Preview without AWS

In PowerShell, open the FogMode project directory. On this laptop the AWS CLI, the fogmode profile region and an isolated Python environment are already set up. Run these commands in the same window.

```powershell
$py = "$HOME\.venvs\fogmode\Scripts\python.exe"
$aws = "$env:LOCALAPPDATA\Programs\Amazon\AWSCLIV2\aws.exe"
& $py aws_setup.py preview
```

This prints a synthetic example. It does not connect to AWS or RailCore. For a different Windows PC, install AWS CLI v2.32 or newer and create the environment first.

```powershell
python -m venv "$HOME\.venvs\fogmode"
& "$HOME\.venvs\fogmode\Scripts\python.exe" -m pip install "boto3[crt]>=1.42,<2"
```

## After recovering your AWS account

1. Open a fresh PowerShell window in this folder and set the two variables above. Use your own AWS user or role for the demo account. The deployment needs access to CloudFormation, S3, Systems Manager Parameter Store, IAM role creation and passing, Lambda, EventBridge, DynamoDB, CloudWatch Logs and SNS. Use the Mumbai region. Check that your normal RailCore environment variable is available without displaying it.

   ```powershell
   Test-Path Env:RAILCORE_KEY
   & $aws login --profile fogmode --region ap-south-1
   & $aws sts get-caller-identity --profile fogmode --query Account --output text
   ```

   Expect True and the intended AWS account number. Keep the number private. Complete sign-in and MFA in the browser. If login access is denied, see the [AWS CLI login prerequisites](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html). Do not create long-lived access keys for this demo.

2. Deploy only when ready for real AWS usage and a subscription confirmation email. Charges may apply. Use a dedicated account or check the resource names below first.

   ```powershell
   & $py aws_setup.py deploy
   ```

   Enter one address you control at the prompt. This creates or updates the fogmode-demo stack in ap-south-1, uploads a three-file Lambda ZIP to the private bucket fogmode-demo-ACCOUNT-ap-south-1, and writes the local RAILCORE_KEY to /fogmode/demo/railcore as a SecureString. Re-deploying replaces that parameter. The Lambda role can read this parameter and use the demo table, topic and logs. The package excludes credentials, trip caches, reports and fixtures.

3. Confirm the Amazon SNS subscription in your inbox. Then run the following commands. The first sends one clearly marked sample email with no RailCore requests. Check your actual inbox, including spam. SNS acceptance only verifies publication. The second starts the local page with AWS controls.

   ```powershell
   & $py aws_setup.py test
   & $py aws_setup.py serve
   ```

4. Open [Fog Mode](http://127.0.0.1:8765). Pick a real RailCore journey for today in India, save it and press **Start alerts for this trip**. Expect the first background check within about 10 minutes. **Refresh status** reads the monitor state. Manual train checks and demo pages do not start monitoring. Stop the old journey before switching. Starting the server with plain python serve.py retains the local-only mode.

5. For an independent check from another PowerShell window, set the same variables and run the status command. Run stop when finished.

   ```powershell
   & $py aws_setup.py status
   & $py aws_setup.py stop
   ```

## What happens in AWS

EventBridge invokes Lambda every 10 minutes. A conditional DynamoDB write claims each check. At most 12 checks run over two hours. Idle invocations read the table without contacting RailCore. The monitor uses two train reports per check and can refresh a stale departure once. It looks for alternatives only for a new at-risk or missed email. A normal two-hour run uses at most 48 RailCore requests including two alternative searches. Local usage and retries are separate. Do not rely on the Lambda cache to enforce an account-wide quota.

Fog Mode sends one warning per state for AT_RISK, MISSED and DISRUPTED. It suppresses repeat warnings during the same monitor session. A crash between SNS publication and saving the result or an SNS redelivery can still cause a duplicate. LOW_RISK, WATCH and UNKNOWN stay silent. Confirmed departure, missed connection, disruption, invalid journey, hard errors from the main train feed or expiry end monitoring. A missed connection can trigger a second email after an earlier warning. Delivery and live predictions are not guaranteed. Check the rail operator before changing plans.

Stop deletes the journey record. Otherwise it becomes eligible for DynamoDB expiry after one day. The schedule continues invoking Lambda when idle. For cleanup, delete the fogmode-demo CloudFormation stack, then remove its dedicated S3 objects and bucket and the /fogmode/demo/railcore parameter in the same account and region. Check for those resources even if deployment failed. Do not delete unrelated resources.

## Offline tests

The AWS tests use Moto, synthetic bookings and saved RailCore reports. They do not require AWS credentials. Install the optional test tools in a separate environment.

```powershell
python -m pip install pytest "moto[dynamodb,sns,ssm]" cfn-lint
python -B -m pytest -q tests/test_monitor.py
cfn-lint alerts.yaml
```

The tests simulate AWS service responses. Live deployment, EventBridge delivery and receiving the email still need the signed-in account.
