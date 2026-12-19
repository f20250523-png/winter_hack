# Fog Mode validation

## Evidence and limits

1 complete paired dates from 2026-12-18 through 2026-12-18, 27 station records. December 2025 probe — 12548 not fetched, 12280 not fetched. 3348 replay rows. Training dates none. Evaluation dates ['2026-12-18']. Real production false alarms for T=13 were 0/1. A single date is a demonstration only. Ticks are repeated observations, never independent journeys. No passenger outcomes were observed.

History attempts 5/64, 59 left. Daily 5/90, 85 left as of 2026-12-19 IST. Local month 5/500, conservative headroom 495. Prior five attempts include one 403 and one pair without retained payloads. No account-wide balance check. See data/calls.sqlite for exact status. Live cap 60 per journey.

## Offline tests and issues

Across runs 23 passed and 3 expected failures. Seven offline API tests cover cache reuse, redaction, request headers, daily limits and HTTP 401/402/403/404/429. No new RailCore calls were made during this validation. The required environment variable was absent.

Seed 418, 2,000 cases with 1,000,000 independent arrival/transfer draws each, common random numbers across cases. Worst absolute difference **0.143991 percentage points** versus 0.5 allowed. Gaussian support is unbounded. Exact zero at enormous gaps reflects underflow. Tests in tests/test_detector.py and tests/test_validation.py.

1. Not reproduced (test_p1_tail). Conditional log survival remains finite at +45 and +68 minutes. Production integrates transfer quantiles, using the latest proven upstream event. Now is a separate sensitivity.
2. Forced switch not reproduced (test_p2_sequence). Last risk 1.6%, scheduled sensitivity 88.2%, stale WATCH. No All Clear or hysteresis in v5.1. Three strict expected failures in test_hysteresis. test_p2_refresh_gap confirms no refresh for a WATCH-only crossing.
3. Not reproduced (test_p3_feed). No replay function in production. Five-minute report TTL and evidence checks are separate. test_out_of_order_events exposes a real chronology gap.
4. Fixed residual assumption confirmed (test_p4_p5_real). 18 Dec 2026 AH–AGC 24 km, 77 scheduled vs 49m34s actual. Repeated slack and weather effects require more dates.
5. Historical proxy tested (test_p5_causal, test_p5_proxy). True earlier vendor forecasts cannot be recovered from completed runs. No live validation yet.

## Ranked recommendations

1. Validate stretch-specific runtimes before changing the delay model. On 18 Dec the AH residual was -27.43 min vs assumed P10 -4. AH median observed slack fog 27.43 min (1/1 positive). No two-season comparison. Calendar labels cannot establish a weather effect. fog AGC delay correlation NA (n=1). 12280 recovered from its last upstream stopping departure on 1/1 dates. Positive recovery P10/50/90 0.62/0.62/0.62 min.
2. Test recovery-aware departure forecasts on independent dates. For 13-minute shifted transfers the current Brier score is 0.14185 vs naive 0.12409 over 411 scored ticks. Do not infer a better Train 2 rule from this alone.
3. Check reported event chronology before classification. One reversed-timestamp test still returned DEPARTED. Test state memory separately before adopting the three missing downgrade protections.

## Fixed-transfer comparison

No earlier training dates. Segment rows reproduce production by fallback. They provide no evidence of improvement. No alternate departure model fitted. Candidate conditions on still inbound at the replay time, which can be false during report loss. Candidate rows use production for locked arrivals and unavailable segments.


|Set|Poll|Drop|T|Model|n|Brier|Naive|Schedule|
|---|---|---|---|---|---|---|---|---|
|control|5|0.0|13|production|339|0.42884|0.43363|0.43068|
|control|5|0.0|13|segment|339|0.42884|0.43363|0.43068|
|real|5|0.0|13|production|69|0.0|0.0|0.0|
|real|5|0.0|13|segment|69|0.0|0.0|0.0|
|shift|5|0.0|13|production|411|0.14185|0.12409|0.20195|
|shift|5|0.0|13|segment|411|0.14185|0.12409|0.20195|

## Track and recovery
Minutes. Scheduled, actual and slack are medians. Compare extra-delay percentiles to -4/+3/+16. Each tail target is 10%. At n=30 the standard error near 10% is about 5.5 percentage points. Smaller groups are less precise.

|Station|Season|n|Scheduled|Actual|Slack|P10/50/90|Below%|Above%|
|---|---|---|---|---|---|---|---|---|
|ABR|fog|1|680.0|653.98|26.02|-26.02/-26.02/-26.02|100.0|0.0|
|AH|fog|1|77.0|49.57|27.43|-27.43/-27.43/-27.43|100.0|0.0|
|AII|fog|1|395.0|367.62|27.38|-27.38/-27.38/-27.38|100.0|0.0|
|BER|fog|1|463.0|440.3|22.7|-22.70/-22.70/-22.70|100.0|0.0|
|BTE|fog|1|110.0|84.13|25.87|-25.87/-25.87/-25.87|100.0|0.0|
|CDK|fog|1|841.0|807.38|33.62|-33.62/-33.62/-33.62|100.0|0.0|
|FA|fog|1|593.0|569.95|23.05|-23.05/-23.05/-23.05|100.0|0.0|
|GG|fog|1|865.0|837.72|27.28|-27.28/-27.28/-27.28|100.0|0.0|
|JP|fog|1|275.0|242.93|32.07|-32.07/-32.07/-32.07|100.0|0.0|
|MJ|fog|1|530.0|504.38|25.62|-25.62/-25.62/-25.62|100.0|0.0|
|MSH|fog|1|796.0|766.27|29.73|-29.73/-29.73/-29.73|100.0|0.0|
|PDWA|fog|1|645.0|626.07|18.93|-18.93/-18.93/-18.93|100.0|0.0|
|PNU|fog|1|726.0|703.32|22.68|-22.68/-22.68/-22.68|100.0|0.0|
|RANI|fog|1|578.0|554.62|23.38|-23.38/-23.38/-23.38|100.0|0.0|
|SJWB|fog|1|611.0|586.72|24.28|-24.28/-24.28/-24.28|100.0|0.0|

Trend uses net change over up to three reports, by sign. Cells show count / median subsequent delay change.

|Station|Season|n|Pearson|Growing|Flat|Shrinking|
|---|---|---|---|---|---|---|
|ABR|fog|1|NA|0 / NA|0 / NA|1 / -26.02|
|AH|fog|1|NA|0 / NA|0 / NA|1 / -27.43|
|AII|fog|1|NA|1 / -27.38|0 / NA|0 / NA|
|BER|fog|1|NA|0 / NA|0 / NA|1 / -22.70|
|BTE|fog|1|NA|0 / NA|0 / NA|1 / -25.87|
|CDK|fog|1|NA|1 / -33.62|0 / NA|0 / NA|
|FA|fog|1|NA|1 / -23.05|0 / NA|0 / NA|
|JP|fog|1|NA|1 / -32.07|0 / NA|0 / NA|
|MJ|fog|1|NA|1 / -25.62|0 / NA|0 / NA|
|MSH|fog|1|NA|1 / -29.73|0 / NA|0 / NA|
|PDWA|fog|1|NA|0 / NA|0 / NA|1 / -18.93|
|PNU|fog|1|NA|0 / NA|0 / NA|1 / -22.68|
|RANI|fog|1|NA|0 / NA|0 / NA|1 / -23.38|
|SJWB|fog|1|NA|0 / NA|0 / NA|1 / -24.28|

AH median observed slack fog 27.43 min (1/1 positive). No two-season comparison. Calendar labels cannot establish a weather effect. fog AGC delay correlation NA (n=1). 12280 recovered from its last upstream stopping departure on 1/1 dates. Positive recovery P10/50/90 0.62/0.62/0.62 min.

## Train 2 reconstructions

Schedule plus latest observed signed delay, floored at schedule. Positive error means predicted later. All dates at 5-minute polling, no dropout. Empirical alerts cannot establish exact historical feed behavior.


|Lead_min|n|Predicted_minus_actual_P10/50/90|
|---|---|---|
|0-30|6|-7.28/-2.33/-0.51|
|120+|46|-23.68/-23.68/-16.69|
|30-60|6|-4.58/-1.63/-1.63|
|60-120|12|-3.33/-3.33/-3.33|

## Replay and scoring

Shared clock from scheduled arrival minus 180 minutes through actual departure. Five-minute steps plus departure tick. Poll 5/15/30/60 minutes or independently remove 20/40% of stations using deterministic masks. Last reports age naturally. Assumes instantaneous reporting and final platform assignments known. Production classify() receives reconstructed inputs. Historical identity, cancellation and live API ingestion are separate checks.

Shift moves both schedule and actual Train 2 events by the same offset for 5/10/15/20/25/30/40/50/60-minute scheduled gaps. Control sets a fresh departure relative to realized arrival. Control leaks the outcome by design, so set differences cannot isolate causality. Real dates, shifts and controls are scored separately.

Fixed risk uses actual arrival if revealed, otherwise the production distribution conditioned on the latest observed event. Strict miss if arrival plus T exceeds actual departure. Naive uses point ETA and forecast departure. Schedule uses both booked times. Exclude post-departure ticks and unavailable probabilities from Brier and calibration. Warnings count once per trip. PIT measures realized arrival CDF under the conditional forecast before actual arrival. No 0/0 rate is interpreted as zero.

Pre-departure ticks 3279, usable risk forecasts 3237. Candidate eligible inbound ticks 0.

Arrival PIT (real runs, n=32). Below P10 100.0%, above P90 0.0%, central coverage 0.0%. Uniform bins expected.

~~~
 0- 10%    32 ########################################
10- 20%     0
20- 30%     0
30- 40%     0
40- 50%     0
50- 60%     0
60- 70%     0
70- 80%     0
80- 90%     0
90-100%     0
~~~

Stale-only AT_RISK to LOW_RISK switches / eligible transitions 0/15. No All Clear state exists.

### Brier scores (lower is better)

|Set|Poll|Drop|T|Model|n|Brier|Naive|Schedule|
|---|---|---|---|---|---|---|---|---|
|control|5|0.0|6|production|339|0.44866|0.44248|0.41888|
|control|5|0.0|6|segment|339|0.44866|0.44248|0.41888|
|control|5|0.0|13|production|339|0.42884|0.43363|0.43068|
|control|5|0.0|13|segment|339|0.42884|0.43363|0.43068|
|control|5|0.0|20|production|339|0.40371|0.40413|0.44543|
|control|5|0.0|20|segment|339|0.40371|0.40413|0.44543|
|real|5|0.0|6|production|69|0.0|0.0|0.0|
|real|5|0.0|6|segment|69|0.0|0.0|0.0|
|real|5|0.0|13|production|69|0.0|0.0|0.0|
|real|5|0.0|13|segment|69|0.0|0.0|0.0|
|real|5|0.0|20|production|69|0.0|0.0|0.0|
|real|5|0.0|20|segment|69|0.0|0.0|0.0|
|real|5|0.2|6|production|69|0.0|0.0|0.0|
|real|5|0.2|6|segment|69|0.0|0.0|0.0|
|real|5|0.2|13|production|69|0.0|0.0|0.0|
|real|5|0.2|13|segment|69|0.0|0.0|0.0|
|real|5|0.2|20|production|69|0.0|0.0|0.0|
|real|5|0.2|20|segment|69|0.0|0.0|0.0|
|real|5|0.4|6|production|69|0.0|0.0|0.0|
|real|5|0.4|6|segment|69|0.0|0.0|0.0|
|real|5|0.4|13|production|69|0.0|0.0|0.0|
|real|5|0.4|13|segment|69|0.0|0.0|0.0|
|real|5|0.4|20|production|69|0.0|0.0|0.0|
|real|5|0.4|20|segment|69|0.0|0.0|0.0|
|real|15|0.0|6|production|69|0.0|0.0|0.0|
|real|15|0.0|6|segment|69|0.0|0.0|0.0|
|real|15|0.0|13|production|69|0.0|0.0|0.0|
|real|15|0.0|13|segment|69|0.0|0.0|0.0|
|real|15|0.0|20|production|69|0.0|0.0|0.0|
|real|15|0.0|20|segment|69|0.0|0.0|0.0|
|real|30|0.0|6|production|70|0.0|0.0|0.0|
|real|30|0.0|6|segment|70|0.0|0.0|0.0|
|real|30|0.0|13|production|70|0.0|0.0|0.0|
|real|30|0.0|13|segment|70|0.0|0.0|0.0|
|real|30|0.0|20|production|70|0.0|0.0|0.0|
|real|30|0.0|20|segment|70|0.0|0.0|0.0|
|real|60|0.0|6|production|70|0.0|0.0|0.0|
|real|60|0.0|6|segment|70|0.0|0.0|0.0|
|real|60|0.0|13|production|70|0.0|0.0|0.0|
|real|60|0.0|13|segment|70|0.0|0.0|0.0|
|real|60|0.0|20|production|70|0.0|0.0|0.0|
|real|60|0.0|20|segment|70|0.0|0.0|0.0|
|shift|5|0.0|6|production|411|0.0871|0.08516|0.09976|
|shift|5|0.0|6|segment|411|0.0871|0.08516|0.09976|
|shift|5|0.0|13|production|411|0.14185|0.12409|0.20195|
|shift|5|0.0|13|segment|411|0.14185|0.12409|0.20195|
|shift|5|0.0|20|production|411|0.21548|0.21898|0.30657|
|shift|5|0.0|20|segment|411|0.21548|0.21898|0.30657|
|shift|5|0.2|6|production|411|0.05841|0.05109|0.09976|
|shift|5|0.2|6|segment|411|0.05841|0.05109|0.09976|
|shift|5|0.2|13|production|411|0.11441|0.09489|0.20195|
|shift|5|0.2|13|segment|411|0.11441|0.09489|0.20195|
|shift|5|0.2|20|production|411|0.19203|0.18978|0.30657|
|shift|5|0.2|20|segment|411|0.19203|0.18978|0.30657|
|shift|5|0.4|6|production|411|0.04908|0.02433|0.09976|
|shift|5|0.4|6|segment|411|0.04908|0.02433|0.09976|
|shift|5|0.4|13|production|411|0.1347|0.12895|0.20195|
|shift|5|0.4|13|segment|411|0.1347|0.12895|0.20195|
|shift|5|0.4|20|production|411|0.24417|0.24088|0.30657|
|shift|5|0.4|20|segment|411|0.24417|0.24088|0.30657|
|shift|15|0.0|6|production|414|0.0916|0.08696|0.10145|
|shift|15|0.0|6|segment|414|0.0916|0.08696|0.10145|
|shift|15|0.0|13|production|414|0.14664|0.13043|0.2029|
|shift|15|0.0|13|segment|414|0.14664|0.13043|0.2029|
|shift|15|0.0|20|production|414|0.21881|0.21981|0.30676|
|shift|15|0.0|20|segment|414|0.21881|0.21981|0.30676|
|shift|30|0.0|6|production|417|0.08921|0.08633|0.10072|
|shift|30|0.0|6|segment|417|0.08921|0.08633|0.10072|
|shift|30|0.0|13|production|417|0.14605|0.1223|0.20144|
|shift|30|0.0|13|segment|417|0.14605|0.1223|0.20144|
|shift|30|0.0|20|production|417|0.22806|0.23022|0.30456|
|shift|30|0.0|20|segment|417|0.22806|0.23022|0.30456|
|shift|60|0.0|6|production|418|0.09584|0.08612|0.10048|
|shift|60|0.0|6|segment|418|0.09584|0.08612|0.10048|
|shift|60|0.0|13|production|418|0.16839|0.14115|0.20335|
|shift|60|0.0|13|segment|418|0.16839|0.14115|0.20335|
|shift|60|0.0|20|production|418|0.2656|0.2799|0.30861|
|shift|60|0.0|20|segment|418|0.2656|0.2799|0.30861|

### Warning quality by trip
False positives / safe trips, unwarned / missed trips, median minutes before departure on true positives. 0/0 means unavailable. State uses production triangular transfer, fixed applies 45% to constant T.

|Set|Poll|Drop|T|Trigger|Trips|False|Unwarned|Lead|
|---|---|---|---|---|---|---|---|---|
|control|5|0.0|6|state|9|7/8|0/1|163.72|
|control|5|0.0|6|fixed|9|6/8|0/1|163.72|
|control|5|0.0|13|state|9|6/7|0/2|166.22|
|control|5|0.0|13|fixed|9|5/7|0/2|166.22|
|control|5|0.0|20|state|9|5/6|0/3|168.72|
|control|5|0.0|20|fixed|9|5/6|0/3|168.72|
|real|5|0.0|6|state|1|0/1|0/0|NA|
|real|5|0.0|6|fixed|1|0/1|0/0|NA|
|real|5|0.0|13|state|1|0/1|0/0|NA|
|real|5|0.0|13|fixed|1|0/1|0/0|NA|
|real|5|0.0|20|state|1|0/1|0/0|NA|
|real|5|0.0|20|fixed|1|0/1|0/0|NA|
|real|5|0.2|6|state|1|0/1|0/0|NA|
|real|5|0.2|6|fixed|1|0/1|0/0|NA|
|real|5|0.2|13|state|1|0/1|0/0|NA|
|real|5|0.2|13|fixed|1|0/1|0/0|NA|
|real|5|0.2|20|state|1|0/1|0/0|NA|
|real|5|0.2|20|fixed|1|0/1|0/0|NA|
|real|5|0.4|6|state|1|0/1|0/0|NA|
|real|5|0.4|6|fixed|1|0/1|0/0|NA|
|real|5|0.4|13|state|1|0/1|0/0|NA|
|real|5|0.4|13|fixed|1|0/1|0/0|NA|
|real|5|0.4|20|state|1|0/1|0/0|NA|
|real|5|0.4|20|fixed|1|0/1|0/0|NA|
|real|15|0.0|6|state|1|0/1|0/0|NA|
|real|15|0.0|6|fixed|1|0/1|0/0|NA|
|real|15|0.0|13|state|1|0/1|0/0|NA|
|real|15|0.0|13|fixed|1|0/1|0/0|NA|
|real|15|0.0|20|state|1|0/1|0/0|NA|
|real|15|0.0|20|fixed|1|0/1|0/0|NA|
|real|30|0.0|6|state|1|0/1|0/0|NA|
|real|30|0.0|6|fixed|1|0/1|0/0|NA|
|real|30|0.0|13|state|1|0/1|0/0|NA|
|real|30|0.0|13|fixed|1|0/1|0/0|NA|
|real|30|0.0|20|state|1|0/1|0/0|NA|
|real|30|0.0|20|fixed|1|0/1|0/0|NA|
|real|60|0.0|6|state|1|0/1|0/0|NA|
|real|60|0.0|6|fixed|1|0/1|0/0|NA|
|real|60|0.0|13|state|1|0/1|0/0|NA|
|real|60|0.0|13|fixed|1|0/1|0/0|NA|
|real|60|0.0|20|state|1|0/1|0/0|NA|
|real|60|0.0|20|fixed|1|0/1|0/0|NA|
|shift|5|0.0|6|state|9|5/9|0/0|NA|
|shift|5|0.0|6|fixed|9|4/9|0/0|NA|
|shift|5|0.0|13|state|9|5/9|0/0|NA|
|shift|5|0.0|13|fixed|9|5/9|0/0|NA|
|shift|5|0.0|20|state|9|5/9|0/0|NA|
|shift|5|0.0|20|fixed|9|6/9|0/0|NA|
|shift|5|0.2|6|state|9|5/9|0/0|NA|
|shift|5|0.2|6|fixed|9|3/9|0/0|NA|
|shift|5|0.2|13|state|9|5/9|0/0|NA|
|shift|5|0.2|13|fixed|9|4/9|0/0|NA|
|shift|5|0.2|20|state|9|5/9|0/0|NA|
|shift|5|0.2|20|fixed|9|6/9|0/0|NA|
|shift|5|0.4|6|state|9|4/9|0/0|NA|
|shift|5|0.4|6|fixed|9|2/9|0/0|NA|
|shift|5|0.4|13|state|9|4/9|0/0|NA|
|shift|5|0.4|13|fixed|9|3/9|0/0|NA|
|shift|5|0.4|20|state|9|4/9|0/0|NA|
|shift|5|0.4|20|fixed|9|5/9|0/0|NA|
|shift|15|0.0|6|state|9|5/9|0/0|NA|
|shift|15|0.0|6|fixed|9|4/9|0/0|NA|
|shift|15|0.0|13|state|9|5/9|0/0|NA|
|shift|15|0.0|13|fixed|9|5/9|0/0|NA|
|shift|15|0.0|20|state|9|5/9|0/0|NA|
|shift|15|0.0|20|fixed|9|6/9|0/0|NA|
|shift|30|0.0|6|state|9|5/9|0/0|NA|
|shift|30|0.0|6|fixed|9|4/9|0/0|NA|
|shift|30|0.0|13|state|9|5/9|0/0|NA|
|shift|30|0.0|13|fixed|9|5/9|0/0|NA|
|shift|30|0.0|20|state|9|5/9|0/0|NA|
|shift|30|0.0|20|fixed|9|6/9|0/0|NA|
|shift|60|0.0|6|state|9|5/9|0/0|NA|
|shift|60|0.0|6|fixed|9|4/9|0/0|NA|
|shift|60|0.0|13|state|9|5/9|0/0|NA|
|shift|60|0.0|13|fixed|9|5/9|0/0|NA|
|shift|60|0.0|20|state|9|5/9|0/0|NA|
|shift|60|0.0|20|fixed|9|6/9|0/0|NA|

### Calibration

|Set|Poll|Drop|T|Model|Bin%|n|Mean|Observed|
|---|---|---|---|---|---|---|---|---|
|control|5|0.0|6|production|0-10|105|0.0189|0.0|
|control|5|0.0|6|production|10-20|12|0.1893|0.0|
|control|5|0.0|6|production|20-30|4|0.2121|0.0|
|control|5|0.0|6|production|30-40|19|0.348|0.0|
|control|5|0.0|6|production|40-50|0|-|-|
|control|5|0.0|6|production|50-60|12|0.5774|0.0|
|control|5|0.0|6|production|60-70|4|0.6354|0.0|
|control|5|0.0|6|production|70-80|0|-|-|
|control|5|0.0|6|production|80-90|20|0.8636|0.0|
|control|5|0.0|6|production|90-100|163|0.9953|0.2025|
|control|5|0.0|6|segment|0-10|105|0.0189|0.0|
|control|5|0.0|6|segment|10-20|12|0.1893|0.0|
|control|5|0.0|6|segment|20-30|4|0.2121|0.0|
|control|5|0.0|6|segment|30-40|19|0.348|0.0|
|control|5|0.0|6|segment|40-50|0|-|-|
|control|5|0.0|6|segment|50-60|12|0.5774|0.0|
|control|5|0.0|6|segment|60-70|4|0.6354|0.0|
|control|5|0.0|6|segment|70-80|0|-|-|
|control|5|0.0|6|segment|80-90|20|0.8636|0.0|
|control|5|0.0|6|segment|90-100|163|0.9953|0.2025|
|control|5|0.0|13|production|0-10|71|0.0114|0.0|
|control|5|0.0|13|production|10-20|16|0.124|0.0|
|control|5|0.0|13|production|20-30|16|0.2409|0.0|
|control|5|0.0|13|production|30-40|0|-|-|
|control|5|0.0|13|production|40-50|16|0.4324|0.0|
|control|5|0.0|13|production|50-60|0|-|-|
|control|5|0.0|13|production|60-70|6|0.6337|0.0|
|control|5|0.0|13|production|70-80|13|0.7423|0.0|
|control|5|0.0|13|production|80-90|0|-|-|
|control|5|0.0|13|production|90-100|201|0.9938|0.3333|
|control|5|0.0|13|segment|0-10|71|0.0114|0.0|
|control|5|0.0|13|segment|10-20|16|0.124|0.0|
|control|5|0.0|13|segment|20-30|16|0.2409|0.0|
|control|5|0.0|13|segment|30-40|0|-|-|
|control|5|0.0|13|segment|40-50|16|0.4324|0.0|
|control|5|0.0|13|segment|50-60|0|-|-|
|control|5|0.0|13|segment|60-70|6|0.6337|0.0|
|control|5|0.0|13|segment|70-80|13|0.7423|0.0|
|control|5|0.0|13|segment|80-90|0|-|-|
|control|5|0.0|13|segment|90-100|201|0.9938|0.3333|
|control|5|0.0|20|production|0-10|52|0.0068|0.0|
|control|5|0.0|20|production|10-20|16|0.1591|0.0|
|control|5|0.0|20|production|20-30|0|-|-|
|control|5|0.0|20|production|30-40|16|0.3207|0.0|
|control|5|0.0|20|production|40-50|6|0.4555|0.0|
|control|5|0.0|20|production|50-60|10|0.5316|0.0|
|control|5|0.0|20|production|60-70|0|-|-|
|control|5|0.0|20|production|70-80|0|-|-|
|control|5|0.0|20|production|80-90|16|0.8323|0.0|
|control|5|0.0|20|production|90-100|223|0.9968|0.4574|
|control|5|0.0|20|segment|0-10|52|0.0068|0.0|
|control|5|0.0|20|segment|10-20|16|0.1591|0.0|
|control|5|0.0|20|segment|20-30|0|-|-|
|control|5|0.0|20|segment|30-40|16|0.3207|0.0|
|control|5|0.0|20|segment|40-50|6|0.4555|0.0|
|control|5|0.0|20|segment|50-60|10|0.5316|0.0|
|control|5|0.0|20|segment|60-70|0|-|-|
|control|5|0.0|20|segment|70-80|0|-|-|
|control|5|0.0|20|segment|80-90|16|0.8323|0.0|
|control|5|0.0|20|segment|90-100|223|0.9968|0.4574|
|real|5|0.0|6|production|0-10|69|0.0|0.0|
|real|5|0.0|6|production|10-20|0|-|-|
|real|5|0.0|6|production|20-30|0|-|-|
|real|5|0.0|6|production|30-40|0|-|-|
|real|5|0.0|6|production|40-50|0|-|-|
|real|5|0.0|6|production|50-60|0|-|-|
|real|5|0.0|6|production|60-70|0|-|-|
|real|5|0.0|6|production|70-80|0|-|-|
|real|5|0.0|6|production|80-90|0|-|-|
|real|5|0.0|6|production|90-100|0|-|-|
|real|5|0.0|6|segment|0-10|69|0.0|0.0|
|real|5|0.0|6|segment|10-20|0|-|-|
|real|5|0.0|6|segment|20-30|0|-|-|
|real|5|0.0|6|segment|30-40|0|-|-|
|real|5|0.0|6|segment|40-50|0|-|-|
|real|5|0.0|6|segment|50-60|0|-|-|
|real|5|0.0|6|segment|60-70|0|-|-|
|real|5|0.0|6|segment|70-80|0|-|-|
|real|5|0.0|6|segment|80-90|0|-|-|
|real|5|0.0|6|segment|90-100|0|-|-|
|real|5|0.0|13|production|0-10|69|0.0|0.0|
|real|5|0.0|13|production|10-20|0|-|-|
|real|5|0.0|13|production|20-30|0|-|-|
|real|5|0.0|13|production|30-40|0|-|-|
|real|5|0.0|13|production|40-50|0|-|-|
|real|5|0.0|13|production|50-60|0|-|-|
|real|5|0.0|13|production|60-70|0|-|-|
|real|5|0.0|13|production|70-80|0|-|-|
|real|5|0.0|13|production|80-90|0|-|-|
|real|5|0.0|13|production|90-100|0|-|-|
|real|5|0.0|13|segment|0-10|69|0.0|0.0|
|real|5|0.0|13|segment|10-20|0|-|-|
|real|5|0.0|13|segment|20-30|0|-|-|
|real|5|0.0|13|segment|30-40|0|-|-|
|real|5|0.0|13|segment|40-50|0|-|-|
|real|5|0.0|13|segment|50-60|0|-|-|
|real|5|0.0|13|segment|60-70|0|-|-|
|real|5|0.0|13|segment|70-80|0|-|-|
|real|5|0.0|13|segment|80-90|0|-|-|
|real|5|0.0|13|segment|90-100|0|-|-|
|real|5|0.0|20|production|0-10|69|0.0|0.0|
|real|5|0.0|20|production|10-20|0|-|-|
|real|5|0.0|20|production|20-30|0|-|-|
|real|5|0.0|20|production|30-40|0|-|-|
|real|5|0.0|20|production|40-50|0|-|-|
|real|5|0.0|20|production|50-60|0|-|-|
|real|5|0.0|20|production|60-70|0|-|-|
|real|5|0.0|20|production|70-80|0|-|-|
|real|5|0.0|20|production|80-90|0|-|-|
|real|5|0.0|20|production|90-100|0|-|-|
|real|5|0.0|20|segment|0-10|69|0.0|0.0|
|real|5|0.0|20|segment|10-20|0|-|-|
|real|5|0.0|20|segment|20-30|0|-|-|
|real|5|0.0|20|segment|30-40|0|-|-|
|real|5|0.0|20|segment|40-50|0|-|-|
|real|5|0.0|20|segment|50-60|0|-|-|
|real|5|0.0|20|segment|60-70|0|-|-|
|real|5|0.0|20|segment|70-80|0|-|-|
|real|5|0.0|20|segment|80-90|0|-|-|
|real|5|0.0|20|segment|90-100|0|-|-|
|real|5|0.2|6|production|0-10|69|0.0|0.0|
|real|5|0.2|6|production|10-20|0|-|-|
|real|5|0.2|6|production|20-30|0|-|-|
|real|5|0.2|6|production|30-40|0|-|-|
|real|5|0.2|6|production|40-50|0|-|-|
|real|5|0.2|6|production|50-60|0|-|-|
|real|5|0.2|6|production|60-70|0|-|-|
|real|5|0.2|6|production|70-80|0|-|-|
|real|5|0.2|6|production|80-90|0|-|-|
|real|5|0.2|6|production|90-100|0|-|-|
|real|5|0.2|6|segment|0-10|69|0.0|0.0|
|real|5|0.2|6|segment|10-20|0|-|-|
|real|5|0.2|6|segment|20-30|0|-|-|
|real|5|0.2|6|segment|30-40|0|-|-|
|real|5|0.2|6|segment|40-50|0|-|-|
|real|5|0.2|6|segment|50-60|0|-|-|
|real|5|0.2|6|segment|60-70|0|-|-|
|real|5|0.2|6|segment|70-80|0|-|-|
|real|5|0.2|6|segment|80-90|0|-|-|
|real|5|0.2|6|segment|90-100|0|-|-|
|real|5|0.2|13|production|0-10|69|0.0|0.0|
|real|5|0.2|13|production|10-20|0|-|-|
|real|5|0.2|13|production|20-30|0|-|-|
|real|5|0.2|13|production|30-40|0|-|-|
|real|5|0.2|13|production|40-50|0|-|-|
|real|5|0.2|13|production|50-60|0|-|-|
|real|5|0.2|13|production|60-70|0|-|-|
|real|5|0.2|13|production|70-80|0|-|-|
|real|5|0.2|13|production|80-90|0|-|-|
|real|5|0.2|13|production|90-100|0|-|-|
|real|5|0.2|13|segment|0-10|69|0.0|0.0|
|real|5|0.2|13|segment|10-20|0|-|-|
|real|5|0.2|13|segment|20-30|0|-|-|
|real|5|0.2|13|segment|30-40|0|-|-|
|real|5|0.2|13|segment|40-50|0|-|-|
|real|5|0.2|13|segment|50-60|0|-|-|
|real|5|0.2|13|segment|60-70|0|-|-|
|real|5|0.2|13|segment|70-80|0|-|-|
|real|5|0.2|13|segment|80-90|0|-|-|
|real|5|0.2|13|segment|90-100|0|-|-|
|real|5|0.2|20|production|0-10|69|0.0|0.0|
|real|5|0.2|20|production|10-20|0|-|-|
|real|5|0.2|20|production|20-30|0|-|-|
|real|5|0.2|20|production|30-40|0|-|-|
|real|5|0.2|20|production|40-50|0|-|-|
|real|5|0.2|20|production|50-60|0|-|-|
|real|5|0.2|20|production|60-70|0|-|-|
|real|5|0.2|20|production|70-80|0|-|-|
|real|5|0.2|20|production|80-90|0|-|-|
|real|5|0.2|20|production|90-100|0|-|-|
|real|5|0.2|20|segment|0-10|69|0.0|0.0|
|real|5|0.2|20|segment|10-20|0|-|-|
|real|5|0.2|20|segment|20-30|0|-|-|
|real|5|0.2|20|segment|30-40|0|-|-|
|real|5|0.2|20|segment|40-50|0|-|-|
|real|5|0.2|20|segment|50-60|0|-|-|
|real|5|0.2|20|segment|60-70|0|-|-|
|real|5|0.2|20|segment|70-80|0|-|-|
|real|5|0.2|20|segment|80-90|0|-|-|
|real|5|0.2|20|segment|90-100|0|-|-|
|real|5|0.4|6|production|0-10|69|0.0|0.0|
|real|5|0.4|6|production|10-20|0|-|-|
|real|5|0.4|6|production|20-30|0|-|-|
|real|5|0.4|6|production|30-40|0|-|-|
|real|5|0.4|6|production|40-50|0|-|-|
|real|5|0.4|6|production|50-60|0|-|-|
|real|5|0.4|6|production|60-70|0|-|-|
|real|5|0.4|6|production|70-80|0|-|-|
|real|5|0.4|6|production|80-90|0|-|-|
|real|5|0.4|6|production|90-100|0|-|-|
|real|5|0.4|6|segment|0-10|69|0.0|0.0|
|real|5|0.4|6|segment|10-20|0|-|-|
|real|5|0.4|6|segment|20-30|0|-|-|
|real|5|0.4|6|segment|30-40|0|-|-|
|real|5|0.4|6|segment|40-50|0|-|-|
|real|5|0.4|6|segment|50-60|0|-|-|
|real|5|0.4|6|segment|60-70|0|-|-|
|real|5|0.4|6|segment|70-80|0|-|-|
|real|5|0.4|6|segment|80-90|0|-|-|
|real|5|0.4|6|segment|90-100|0|-|-|
|real|5|0.4|13|production|0-10|69|0.0|0.0|
|real|5|0.4|13|production|10-20|0|-|-|
|real|5|0.4|13|production|20-30|0|-|-|
|real|5|0.4|13|production|30-40|0|-|-|
|real|5|0.4|13|production|40-50|0|-|-|
|real|5|0.4|13|production|50-60|0|-|-|
|real|5|0.4|13|production|60-70|0|-|-|
|real|5|0.4|13|production|70-80|0|-|-|
|real|5|0.4|13|production|80-90|0|-|-|
|real|5|0.4|13|production|90-100|0|-|-|
|real|5|0.4|13|segment|0-10|69|0.0|0.0|
|real|5|0.4|13|segment|10-20|0|-|-|
|real|5|0.4|13|segment|20-30|0|-|-|
|real|5|0.4|13|segment|30-40|0|-|-|
|real|5|0.4|13|segment|40-50|0|-|-|
|real|5|0.4|13|segment|50-60|0|-|-|
|real|5|0.4|13|segment|60-70|0|-|-|
|real|5|0.4|13|segment|70-80|0|-|-|
|real|5|0.4|13|segment|80-90|0|-|-|
|real|5|0.4|13|segment|90-100|0|-|-|
|real|5|0.4|20|production|0-10|69|0.0|0.0|
|real|5|0.4|20|production|10-20|0|-|-|
|real|5|0.4|20|production|20-30|0|-|-|
|real|5|0.4|20|production|30-40|0|-|-|
|real|5|0.4|20|production|40-50|0|-|-|
|real|5|0.4|20|production|50-60|0|-|-|
|real|5|0.4|20|production|60-70|0|-|-|
|real|5|0.4|20|production|70-80|0|-|-|
|real|5|0.4|20|production|80-90|0|-|-|
|real|5|0.4|20|production|90-100|0|-|-|
|real|5|0.4|20|segment|0-10|69|0.0|0.0|
|real|5|0.4|20|segment|10-20|0|-|-|
|real|5|0.4|20|segment|20-30|0|-|-|
|real|5|0.4|20|segment|30-40|0|-|-|
|real|5|0.4|20|segment|40-50|0|-|-|
|real|5|0.4|20|segment|50-60|0|-|-|
|real|5|0.4|20|segment|60-70|0|-|-|
|real|5|0.4|20|segment|70-80|0|-|-|
|real|5|0.4|20|segment|80-90|0|-|-|
|real|5|0.4|20|segment|90-100|0|-|-|
|real|15|0.0|6|production|0-10|69|0.0|0.0|
|real|15|0.0|6|production|10-20|0|-|-|
|real|15|0.0|6|production|20-30|0|-|-|
|real|15|0.0|6|production|30-40|0|-|-|
|real|15|0.0|6|production|40-50|0|-|-|
|real|15|0.0|6|production|50-60|0|-|-|
|real|15|0.0|6|production|60-70|0|-|-|
|real|15|0.0|6|production|70-80|0|-|-|
|real|15|0.0|6|production|80-90|0|-|-|
|real|15|0.0|6|production|90-100|0|-|-|
|real|15|0.0|6|segment|0-10|69|0.0|0.0|
|real|15|0.0|6|segment|10-20|0|-|-|
|real|15|0.0|6|segment|20-30|0|-|-|
|real|15|0.0|6|segment|30-40|0|-|-|
|real|15|0.0|6|segment|40-50|0|-|-|
|real|15|0.0|6|segment|50-60|0|-|-|
|real|15|0.0|6|segment|60-70|0|-|-|
|real|15|0.0|6|segment|70-80|0|-|-|
|real|15|0.0|6|segment|80-90|0|-|-|
|real|15|0.0|6|segment|90-100|0|-|-|
|real|15|0.0|13|production|0-10|69|0.0|0.0|
|real|15|0.0|13|production|10-20|0|-|-|
|real|15|0.0|13|production|20-30|0|-|-|
|real|15|0.0|13|production|30-40|0|-|-|
|real|15|0.0|13|production|40-50|0|-|-|
|real|15|0.0|13|production|50-60|0|-|-|
|real|15|0.0|13|production|60-70|0|-|-|
|real|15|0.0|13|production|70-80|0|-|-|
|real|15|0.0|13|production|80-90|0|-|-|
|real|15|0.0|13|production|90-100|0|-|-|
|real|15|0.0|13|segment|0-10|69|0.0|0.0|
|real|15|0.0|13|segment|10-20|0|-|-|
|real|15|0.0|13|segment|20-30|0|-|-|
|real|15|0.0|13|segment|30-40|0|-|-|
|real|15|0.0|13|segment|40-50|0|-|-|
|real|15|0.0|13|segment|50-60|0|-|-|
|real|15|0.0|13|segment|60-70|0|-|-|
|real|15|0.0|13|segment|70-80|0|-|-|
|real|15|0.0|13|segment|80-90|0|-|-|
|real|15|0.0|13|segment|90-100|0|-|-|
|real|15|0.0|20|production|0-10|69|0.0|0.0|
|real|15|0.0|20|production|10-20|0|-|-|
|real|15|0.0|20|production|20-30|0|-|-|
|real|15|0.0|20|production|30-40|0|-|-|
|real|15|0.0|20|production|40-50|0|-|-|
|real|15|0.0|20|production|50-60|0|-|-|
|real|15|0.0|20|production|60-70|0|-|-|
|real|15|0.0|20|production|70-80|0|-|-|
|real|15|0.0|20|production|80-90|0|-|-|
|real|15|0.0|20|production|90-100|0|-|-|
|real|15|0.0|20|segment|0-10|69|0.0|0.0|
|real|15|0.0|20|segment|10-20|0|-|-|
|real|15|0.0|20|segment|20-30|0|-|-|
|real|15|0.0|20|segment|30-40|0|-|-|
|real|15|0.0|20|segment|40-50|0|-|-|
|real|15|0.0|20|segment|50-60|0|-|-|
|real|15|0.0|20|segment|60-70|0|-|-|
|real|15|0.0|20|segment|70-80|0|-|-|
|real|15|0.0|20|segment|80-90|0|-|-|
|real|15|0.0|20|segment|90-100|0|-|-|
|real|30|0.0|6|production|0-10|70|0.0|0.0|
|real|30|0.0|6|production|10-20|0|-|-|
|real|30|0.0|6|production|20-30|0|-|-|
|real|30|0.0|6|production|30-40|0|-|-|
|real|30|0.0|6|production|40-50|0|-|-|
|real|30|0.0|6|production|50-60|0|-|-|
|real|30|0.0|6|production|60-70|0|-|-|
|real|30|0.0|6|production|70-80|0|-|-|
|real|30|0.0|6|production|80-90|0|-|-|
|real|30|0.0|6|production|90-100|0|-|-|
|real|30|0.0|6|segment|0-10|70|0.0|0.0|
|real|30|0.0|6|segment|10-20|0|-|-|
|real|30|0.0|6|segment|20-30|0|-|-|
|real|30|0.0|6|segment|30-40|0|-|-|
|real|30|0.0|6|segment|40-50|0|-|-|
|real|30|0.0|6|segment|50-60|0|-|-|
|real|30|0.0|6|segment|60-70|0|-|-|
|real|30|0.0|6|segment|70-80|0|-|-|
|real|30|0.0|6|segment|80-90|0|-|-|
|real|30|0.0|6|segment|90-100|0|-|-|
|real|30|0.0|13|production|0-10|70|0.0|0.0|
|real|30|0.0|13|production|10-20|0|-|-|
|real|30|0.0|13|production|20-30|0|-|-|
|real|30|0.0|13|production|30-40|0|-|-|
|real|30|0.0|13|production|40-50|0|-|-|
|real|30|0.0|13|production|50-60|0|-|-|
|real|30|0.0|13|production|60-70|0|-|-|
|real|30|0.0|13|production|70-80|0|-|-|
|real|30|0.0|13|production|80-90|0|-|-|
|real|30|0.0|13|production|90-100|0|-|-|
|real|30|0.0|13|segment|0-10|70|0.0|0.0|
|real|30|0.0|13|segment|10-20|0|-|-|
|real|30|0.0|13|segment|20-30|0|-|-|
|real|30|0.0|13|segment|30-40|0|-|-|
|real|30|0.0|13|segment|40-50|0|-|-|
|real|30|0.0|13|segment|50-60|0|-|-|
|real|30|0.0|13|segment|60-70|0|-|-|
|real|30|0.0|13|segment|70-80|0|-|-|
|real|30|0.0|13|segment|80-90|0|-|-|
|real|30|0.0|13|segment|90-100|0|-|-|
|real|30|0.0|20|production|0-10|70|0.0|0.0|
|real|30|0.0|20|production|10-20|0|-|-|
|real|30|0.0|20|production|20-30|0|-|-|
|real|30|0.0|20|production|30-40|0|-|-|
|real|30|0.0|20|production|40-50|0|-|-|
|real|30|0.0|20|production|50-60|0|-|-|
|real|30|0.0|20|production|60-70|0|-|-|
|real|30|0.0|20|production|70-80|0|-|-|
|real|30|0.0|20|production|80-90|0|-|-|
|real|30|0.0|20|production|90-100|0|-|-|
|real|30|0.0|20|segment|0-10|70|0.0|0.0|
|real|30|0.0|20|segment|10-20|0|-|-|
|real|30|0.0|20|segment|20-30|0|-|-|
|real|30|0.0|20|segment|30-40|0|-|-|
|real|30|0.0|20|segment|40-50|0|-|-|
|real|30|0.0|20|segment|50-60|0|-|-|
|real|30|0.0|20|segment|60-70|0|-|-|
|real|30|0.0|20|segment|70-80|0|-|-|
|real|30|0.0|20|segment|80-90|0|-|-|
|real|30|0.0|20|segment|90-100|0|-|-|
|real|60|0.0|6|production|0-10|70|0.0|0.0|
|real|60|0.0|6|production|10-20|0|-|-|
|real|60|0.0|6|production|20-30|0|-|-|
|real|60|0.0|6|production|30-40|0|-|-|
|real|60|0.0|6|production|40-50|0|-|-|
|real|60|0.0|6|production|50-60|0|-|-|
|real|60|0.0|6|production|60-70|0|-|-|
|real|60|0.0|6|production|70-80|0|-|-|
|real|60|0.0|6|production|80-90|0|-|-|
|real|60|0.0|6|production|90-100|0|-|-|
|real|60|0.0|6|segment|0-10|70|0.0|0.0|
|real|60|0.0|6|segment|10-20|0|-|-|
|real|60|0.0|6|segment|20-30|0|-|-|
|real|60|0.0|6|segment|30-40|0|-|-|
|real|60|0.0|6|segment|40-50|0|-|-|
|real|60|0.0|6|segment|50-60|0|-|-|
|real|60|0.0|6|segment|60-70|0|-|-|
|real|60|0.0|6|segment|70-80|0|-|-|
|real|60|0.0|6|segment|80-90|0|-|-|
|real|60|0.0|6|segment|90-100|0|-|-|
|real|60|0.0|13|production|0-10|70|0.0|0.0|
|real|60|0.0|13|production|10-20|0|-|-|
|real|60|0.0|13|production|20-30|0|-|-|
|real|60|0.0|13|production|30-40|0|-|-|
|real|60|0.0|13|production|40-50|0|-|-|
|real|60|0.0|13|production|50-60|0|-|-|
|real|60|0.0|13|production|60-70|0|-|-|
|real|60|0.0|13|production|70-80|0|-|-|
|real|60|0.0|13|production|80-90|0|-|-|
|real|60|0.0|13|production|90-100|0|-|-|
|real|60|0.0|13|segment|0-10|70|0.0|0.0|
|real|60|0.0|13|segment|10-20|0|-|-|
|real|60|0.0|13|segment|20-30|0|-|-|
|real|60|0.0|13|segment|30-40|0|-|-|
|real|60|0.0|13|segment|40-50|0|-|-|
|real|60|0.0|13|segment|50-60|0|-|-|
|real|60|0.0|13|segment|60-70|0|-|-|
|real|60|0.0|13|segment|70-80|0|-|-|
|real|60|0.0|13|segment|80-90|0|-|-|
|real|60|0.0|13|segment|90-100|0|-|-|
|real|60|0.0|20|production|0-10|70|0.0|0.0|
|real|60|0.0|20|production|10-20|0|-|-|
|real|60|0.0|20|production|20-30|0|-|-|
|real|60|0.0|20|production|30-40|0|-|-|
|real|60|0.0|20|production|40-50|0|-|-|
|real|60|0.0|20|production|50-60|0|-|-|
|real|60|0.0|20|production|60-70|0|-|-|
|real|60|0.0|20|production|70-80|0|-|-|
|real|60|0.0|20|production|80-90|0|-|-|
|real|60|0.0|20|production|90-100|0|-|-|
|real|60|0.0|20|segment|0-10|70|0.0|0.0|
|real|60|0.0|20|segment|10-20|0|-|-|
|real|60|0.0|20|segment|20-30|0|-|-|
|real|60|0.0|20|segment|30-40|0|-|-|
|real|60|0.0|20|segment|40-50|0|-|-|
|real|60|0.0|20|segment|50-60|0|-|-|
|real|60|0.0|20|segment|60-70|0|-|-|
|real|60|0.0|20|segment|70-80|0|-|-|
|real|60|0.0|20|segment|80-90|0|-|-|
|real|60|0.0|20|segment|90-100|0|-|-|
|shift|5|0.0|6|production|0-10|312|0.0072|0.0|
|shift|5|0.0|6|production|10-20|33|0.1492|0.0|
|shift|5|0.0|6|production|20-30|3|0.2446|0.0|
|shift|5|0.0|6|production|30-40|12|0.3035|0.0|
|shift|5|0.0|6|production|40-50|14|0.4814|0.0|
|shift|5|0.0|6|production|50-60|0|-|-|
|shift|5|0.0|6|production|60-70|1|0.6011|0.0|
|shift|5|0.0|6|production|70-80|1|0.7075|0.0|
|shift|5|0.0|6|production|80-90|14|0.8194|0.0|
|shift|5|0.0|6|production|90-100|21|0.9792|0.0|
|shift|5|0.0|6|segment|0-10|312|0.0072|0.0|
|shift|5|0.0|6|segment|10-20|33|0.1492|0.0|
|shift|5|0.0|6|segment|20-30|3|0.2446|0.0|
|shift|5|0.0|6|segment|30-40|12|0.3035|0.0|
|shift|5|0.0|6|segment|40-50|14|0.4814|0.0|
|shift|5|0.0|6|segment|50-60|0|-|-|
|shift|5|0.0|6|segment|60-70|1|0.6011|0.0|
|shift|5|0.0|6|segment|70-80|1|0.7075|0.0|
|shift|5|0.0|6|segment|80-90|14|0.8194|0.0|
|shift|5|0.0|6|segment|90-100|21|0.9792|0.0|
|shift|5|0.0|13|production|0-10|286|0.0136|0.0|
|shift|5|0.0|13|production|10-20|13|0.1437|0.0|
|shift|5|0.0|13|production|20-30|14|0.2195|0.0|
|shift|5|0.0|13|production|30-40|30|0.3606|0.0|
|shift|5|0.0|13|production|40-50|5|0.4691|0.0|
|shift|5|0.0|13|production|50-60|0|-|-|
|shift|5|0.0|13|production|60-70|12|0.628|0.0|
|shift|5|0.0|13|production|70-80|0|-|-|
|shift|5|0.0|13|production|80-90|14|0.8823|0.0|
|shift|5|0.0|13|production|90-100|37|0.9917|0.0|
|shift|5|0.0|13|segment|0-10|286|0.0136|0.0|
|shift|5|0.0|13|segment|10-20|13|0.1437|0.0|
|shift|5|0.0|13|segment|20-30|14|0.2195|0.0|
|shift|5|0.0|13|segment|30-40|30|0.3606|0.0|
|shift|5|0.0|13|segment|40-50|5|0.4691|0.0|
|shift|5|0.0|13|segment|50-60|0|-|-|
|shift|5|0.0|13|segment|60-70|12|0.628|0.0|
|shift|5|0.0|13|segment|70-80|0|-|-|
|shift|5|0.0|13|segment|80-90|14|0.8823|0.0|
|shift|5|0.0|13|segment|90-100|37|0.9917|0.0|
|shift|5|0.0|20|production|0-10|235|0.0096|0.0|
|shift|5|0.0|20|production|10-20|23|0.141|0.0|
|shift|5|0.0|20|production|20-30|31|0.2613|0.0|
|shift|5|0.0|20|production|30-40|10|0.3735|0.0|
|shift|5|0.0|20|production|40-50|12|0.4559|0.0|
|shift|5|0.0|20|production|50-60|2|0.5489|0.0|
|shift|5|0.0|20|production|60-70|8|0.6523|0.0|
|shift|5|0.0|20|production|70-80|22|0.7576|0.0|
|shift|5|0.0|20|production|80-90|5|0.8686|0.0|
|shift|5|0.0|20|production|90-100|63|0.9881|0.0|
|shift|5|0.0|20|segment|0-10|235|0.0096|0.0|
|shift|5|0.0|20|segment|10-20|23|0.141|0.0|
|shift|5|0.0|20|segment|20-30|31|0.2613|0.0|
|shift|5|0.0|20|segment|30-40|10|0.3735|0.0|
|shift|5|0.0|20|segment|40-50|12|0.4559|0.0|
|shift|5|0.0|20|segment|50-60|2|0.5489|0.0|
|shift|5|0.0|20|segment|60-70|8|0.6523|0.0|
|shift|5|0.0|20|segment|70-80|22|0.7576|0.0|
|shift|5|0.0|20|segment|80-90|5|0.8686|0.0|
|shift|5|0.0|20|segment|90-100|63|0.9881|0.0|
|shift|5|0.2|6|production|0-10|324|0.0089|0.0|
|shift|5|0.2|6|production|10-20|33|0.1519|0.0|
|shift|5|0.2|6|production|20-30|3|0.2446|0.0|
|shift|5|0.2|6|production|30-40|13|0.319|0.0|
|shift|5|0.2|6|production|40-50|2|0.4212|0.0|
|shift|5|0.2|6|production|50-60|12|0.5073|0.0|
|shift|5|0.2|6|production|60-70|2|0.6233|0.0|
|shift|5|0.2|6|production|70-80|1|0.7075|0.0|
|shift|5|0.2|6|production|80-90|11|0.8248|0.0|
|shift|5|0.2|6|production|90-100|10|0.9678|0.0|
|shift|5|0.2|6|segment|0-10|324|0.0089|0.0|
|shift|5|0.2|6|segment|10-20|33|0.1519|0.0|
|shift|5|0.2|6|segment|20-30|3|0.2446|0.0|
|shift|5|0.2|6|segment|30-40|13|0.319|0.0|
|shift|5|0.2|6|segment|40-50|2|0.4212|0.0|
|shift|5|0.2|6|segment|50-60|12|0.5073|0.0|
|shift|5|0.2|6|segment|60-70|2|0.6233|0.0|
|shift|5|0.2|6|segment|70-80|1|0.7075|0.0|
|shift|5|0.2|6|segment|80-90|11|0.8248|0.0|
|shift|5|0.2|6|segment|90-100|10|0.9678|0.0|
|shift|5|0.2|13|production|0-10|286|0.0108|0.0|
|shift|5|0.2|13|production|10-20|13|0.1437|0.0|
|shift|5|0.2|13|production|20-30|26|0.2188|0.0|
|shift|5|0.2|13|production|30-40|30|0.3654|0.0|
|shift|5|0.2|13|production|40-50|5|0.4691|0.0|
|shift|5|0.2|13|production|50-60|0|-|-|
|shift|5|0.2|13|production|60-70|12|0.6497|0.0|
|shift|5|0.2|13|production|70-80|1|0.7519|0.0|
|shift|5|0.2|13|production|80-90|2|0.8192|0.0|
|shift|5|0.2|13|production|90-100|36|0.9594|0.0|
|shift|5|0.2|13|segment|0-10|286|0.0108|0.0|
|shift|5|0.2|13|segment|10-20|13|0.1437|0.0|
|shift|5|0.2|13|segment|20-30|26|0.2188|0.0|
|shift|5|0.2|13|segment|30-40|30|0.3654|0.0|
|shift|5|0.2|13|segment|40-50|5|0.4691|0.0|
|shift|5|0.2|13|segment|50-60|0|-|-|
|shift|5|0.2|13|segment|60-70|12|0.6497|0.0|
|shift|5|0.2|13|segment|70-80|1|0.7519|0.0|
|shift|5|0.2|13|segment|80-90|2|0.8192|0.0|
|shift|5|0.2|13|segment|90-100|36|0.9594|0.0|
|shift|5|0.2|20|production|0-10|235|0.0076|0.0|
|shift|5|0.2|20|production|10-20|35|0.1411|0.0|
|shift|5|0.2|20|production|20-30|19|0.2558|0.0|
|shift|5|0.2|20|production|30-40|10|0.3735|0.0|
|shift|5|0.2|20|production|40-50|24|0.4603|0.0|
|shift|5|0.2|20|production|50-60|2|0.5489|0.0|
|shift|5|0.2|20|production|60-70|8|0.6523|0.0|
|shift|5|0.2|20|production|70-80|22|0.7673|0.0|
|shift|5|0.2|20|production|80-90|5|0.8686|0.0|
|shift|5|0.2|20|production|90-100|51|0.9864|0.0|
|shift|5|0.2|20|segment|0-10|235|0.0076|0.0|
|shift|5|0.2|20|segment|10-20|35|0.1411|0.0|
|shift|5|0.2|20|segment|20-30|19|0.2558|0.0|
|shift|5|0.2|20|segment|30-40|10|0.3735|0.0|
|shift|5|0.2|20|segment|40-50|24|0.4603|0.0|
|shift|5|0.2|20|segment|50-60|2|0.5489|0.0|
|shift|5|0.2|20|segment|60-70|8|0.6523|0.0|
|shift|5|0.2|20|segment|70-80|22|0.7673|0.0|
|shift|5|0.2|20|segment|80-90|5|0.8686|0.0|
|shift|5|0.2|20|segment|90-100|51|0.9864|0.0|
|shift|5|0.4|6|production|0-10|302|0.0112|0.0|
|shift|5|0.4|6|production|10-20|23|0.1411|0.0|
|shift|5|0.4|6|production|20-30|21|0.2124|0.0|
|shift|5|0.4|6|production|30-40|34|0.3611|0.0|
|shift|5|0.4|6|production|40-50|0|-|-|
|shift|5|0.4|6|production|50-60|11|0.5304|0.0|
|shift|5|0.4|6|production|60-70|10|0.6268|0.0|
|shift|5|0.4|6|production|70-80|0|-|-|
|shift|5|0.4|6|production|80-90|10|0.8393|0.0|
|shift|5|0.4|6|production|90-100|0|-|-|
|shift|5|0.4|6|segment|0-10|302|0.0112|0.0|
|shift|5|0.4|6|segment|10-20|23|0.1411|0.0|
|shift|5|0.4|6|segment|20-30|21|0.2124|0.0|
|shift|5|0.4|6|segment|30-40|34|0.3611|0.0|
|shift|5|0.4|6|segment|40-50|0|-|-|
|shift|5|0.4|6|segment|50-60|11|0.5304|0.0|
|shift|5|0.4|6|segment|60-70|10|0.6268|0.0|
|shift|5|0.4|6|segment|70-80|0|-|-|
|shift|5|0.4|6|segment|80-90|10|0.8393|0.0|
|shift|5|0.4|6|segment|90-100|0|-|-|
|shift|5|0.4|13|production|0-10|244|0.0059|0.0|
|shift|5|0.4|13|production|10-20|34|0.1238|0.0|
|shift|5|0.4|13|production|20-30|34|0.2547|0.0|
|shift|5|0.4|13|production|30-40|13|0.3995|0.0|
|shift|5|0.4|13|production|40-50|21|0.457|0.0|
|shift|5|0.4|13|production|50-60|0|-|-|
|shift|5|0.4|13|production|60-70|12|0.6709|0.0|
|shift|5|0.4|13|production|70-80|22|0.7629|0.0|
|shift|5|0.4|13|production|80-90|0|-|-|
|shift|5|0.4|13|production|90-100|31|0.9478|0.0|
|shift|5|0.4|13|segment|0-10|244|0.0059|0.0|
|shift|5|0.4|13|segment|10-20|34|0.1238|0.0|
|shift|5|0.4|13|segment|20-30|34|0.2547|0.0|
|shift|5|0.4|13|segment|30-40|13|0.3995|0.0|
|shift|5|0.4|13|segment|40-50|21|0.457|0.0|
|shift|5|0.4|13|segment|50-60|0|-|-|
|shift|5|0.4|13|segment|60-70|12|0.6709|0.0|
|shift|5|0.4|13|segment|70-80|22|0.7629|0.0|
|shift|5|0.4|13|segment|80-90|0|-|-|
|shift|5|0.4|13|segment|90-100|31|0.9478|0.0|
|shift|5|0.4|20|production|0-10|226|0.0094|0.0|
|shift|5|0.4|20|production|10-20|18|0.1844|0.0|
|shift|5|0.4|20|production|20-30|15|0.291|0.0|
|shift|5|0.4|20|production|30-40|19|0.3427|0.0|
|shift|5|0.4|20|production|40-50|14|0.4771|0.0|
|shift|5|0.4|20|production|50-60|20|0.5653|0.0|
|shift|5|0.4|20|production|60-70|0|-|-|
|shift|5|0.4|20|production|70-80|13|0.7906|0.0|
|shift|5|0.4|20|production|80-90|21|0.8601|0.0|
|shift|5|0.4|20|production|90-100|65|0.9834|0.0|
|shift|5|0.4|20|segment|0-10|226|0.0094|0.0|
|shift|5|0.4|20|segment|10-20|18|0.1844|0.0|
|shift|5|0.4|20|segment|20-30|15|0.291|0.0|
|shift|5|0.4|20|segment|30-40|19|0.3427|0.0|
|shift|5|0.4|20|segment|40-50|14|0.4771|0.0|
|shift|5|0.4|20|segment|50-60|20|0.5653|0.0|
|shift|5|0.4|20|segment|60-70|0|-|-|
|shift|5|0.4|20|segment|70-80|13|0.7906|0.0|
|shift|5|0.4|20|segment|80-90|21|0.8601|0.0|
|shift|5|0.4|20|segment|90-100|65|0.9834|0.0|
|shift|15|0.0|6|production|0-10|314|0.0076|0.0|
|shift|15|0.0|6|production|10-20|31|0.147|0.0|
|shift|15|0.0|6|production|20-30|3|0.2446|0.0|
|shift|15|0.0|6|production|30-40|12|0.3035|0.0|
|shift|15|0.0|6|production|40-50|15|0.4774|0.0|
|shift|15|0.0|6|production|50-60|0|-|-|
|shift|15|0.0|6|production|60-70|0|-|-|
|shift|15|0.0|6|production|70-80|3|0.7075|0.0|
|shift|15|0.0|6|production|80-90|12|0.8094|0.0|
|shift|15|0.0|6|production|90-100|24|0.98|0.0|
|shift|15|0.0|6|segment|0-10|314|0.0076|0.0|
|shift|15|0.0|6|segment|10-20|31|0.147|0.0|
|shift|15|0.0|6|segment|20-30|3|0.2446|0.0|
|shift|15|0.0|6|segment|30-40|12|0.3035|0.0|
|shift|15|0.0|6|segment|40-50|15|0.4774|0.0|
|shift|15|0.0|6|segment|50-60|0|-|-|
|shift|15|0.0|6|segment|60-70|0|-|-|
|shift|15|0.0|6|segment|70-80|3|0.7075|0.0|
|shift|15|0.0|6|segment|80-90|12|0.8094|0.0|
|shift|15|0.0|6|segment|90-100|24|0.98|0.0|
|shift|15|0.0|13|production|0-10|284|0.0136|0.0|
|shift|15|0.0|13|production|10-20|16|0.1359|0.0|
|shift|15|0.0|13|production|20-30|17|0.2256|0.0|
|shift|15|0.0|13|production|30-40|26|0.3618|0.0|
|shift|15|0.0|13|production|40-50|5|0.4691|0.0|
|shift|15|0.0|13|production|50-60|0|-|-|
|shift|15|0.0|13|production|60-70|12|0.628|0.0|
|shift|15|0.0|13|production|70-80|0|-|-|
|shift|15|0.0|13|production|80-90|15|0.8781|0.0|
|shift|15|0.0|13|production|90-100|39|0.9923|0.0|
|shift|15|0.0|13|segment|0-10|284|0.0136|0.0|
|shift|15|0.0|13|segment|10-20|16|0.1359|0.0|
|shift|15|0.0|13|segment|20-30|17|0.2256|0.0|
|shift|15|0.0|13|segment|30-40|26|0.3618|0.0|
|shift|15|0.0|13|segment|40-50|5|0.4691|0.0|
|shift|15|0.0|13|segment|50-60|0|-|-|
|shift|15|0.0|13|segment|60-70|12|0.628|0.0|
|shift|15|0.0|13|segment|70-80|0|-|-|
|shift|15|0.0|13|segment|80-90|15|0.8781|0.0|
|shift|15|0.0|13|segment|90-100|39|0.9923|0.0|
|shift|15|0.0|20|production|0-10|233|0.0088|0.0|
|shift|15|0.0|20|production|10-20|23|0.1435|0.0|
|shift|15|0.0|20|production|20-30|32|0.262|0.0|
|shift|15|0.0|20|production|30-40|12|0.3583|0.0|
|shift|15|0.0|20|production|40-50|14|0.4569|0.0|
|shift|15|0.0|20|production|50-60|3|0.5941|0.0|
|shift|15|0.0|20|production|60-70|6|0.6502|0.0|
|shift|15|0.0|20|production|70-80|20|0.7561|0.0|
|shift|15|0.0|20|production|80-90|5|0.8686|0.0|
|shift|15|0.0|20|production|90-100|66|0.9884|0.0|
|shift|15|0.0|20|segment|0-10|233|0.0088|0.0|
|shift|15|0.0|20|segment|10-20|23|0.1435|0.0|
|shift|15|0.0|20|segment|20-30|32|0.262|0.0|
|shift|15|0.0|20|segment|30-40|12|0.3583|0.0|
|shift|15|0.0|20|segment|40-50|14|0.4569|0.0|
|shift|15|0.0|20|segment|50-60|3|0.5941|0.0|
|shift|15|0.0|20|segment|60-70|6|0.6502|0.0|
|shift|15|0.0|20|segment|70-80|20|0.7561|0.0|
|shift|15|0.0|20|segment|80-90|5|0.8686|0.0|
|shift|15|0.0|20|segment|90-100|66|0.9884|0.0|
|shift|30|0.0|6|production|0-10|309|0.008|0.0|
|shift|30|0.0|6|production|10-20|39|0.1475|0.0|
|shift|30|0.0|6|production|20-30|3|0.2635|0.0|
|shift|30|0.0|6|production|30-40|15|0.3064|0.0|
|shift|30|0.0|6|production|40-50|12|0.4915|0.0|
|shift|30|0.0|6|production|50-60|3|0.5146|0.0|
|shift|30|0.0|6|production|60-70|0|-|-|
|shift|30|0.0|6|production|70-80|0|-|-|
|shift|30|0.0|6|production|80-90|12|0.8094|0.0|
|shift|30|0.0|6|production|90-100|24|0.98|0.0|
|shift|30|0.0|6|segment|0-10|309|0.008|0.0|
|shift|30|0.0|6|segment|10-20|39|0.1475|0.0|
|shift|30|0.0|6|segment|20-30|3|0.2635|0.0|
|shift|30|0.0|6|segment|30-40|15|0.3064|0.0|
|shift|30|0.0|6|segment|40-50|12|0.4915|0.0|
|shift|30|0.0|6|segment|50-60|3|0.5146|0.0|
|shift|30|0.0|6|segment|60-70|0|-|-|
|shift|30|0.0|6|segment|70-80|0|-|-|
|shift|30|0.0|6|segment|80-90|12|0.8094|0.0|
|shift|30|0.0|6|segment|90-100|24|0.98|0.0|
|shift|30|0.0|13|production|0-10|279|0.0141|0.0|
|shift|30|0.0|13|production|10-20|16|0.1496|0.0|
|shift|30|0.0|13|production|20-30|17|0.2227|0.0|
|shift|30|0.0|13|production|30-40|34|0.362|0.0|
|shift|30|0.0|13|production|40-50|2|0.4238|0.0|
|shift|30|0.0|13|production|50-60|3|0.5425|0.0|
|shift|30|0.0|13|production|60-70|15|0.6337|0.0|
|shift|30|0.0|13|production|70-80|0|-|-|
|shift|30|0.0|13|production|80-90|12|0.8929|0.0|
|shift|30|0.0|13|production|90-100|39|0.9877|0.0|
|shift|30|0.0|13|segment|0-10|279|0.0141|0.0|
|shift|30|0.0|13|segment|10-20|16|0.1496|0.0|
|shift|30|0.0|13|segment|20-30|17|0.2227|0.0|
|shift|30|0.0|13|segment|30-40|34|0.362|0.0|
|shift|30|0.0|13|segment|40-50|2|0.4238|0.0|
|shift|30|0.0|13|segment|50-60|3|0.5425|0.0|
|shift|30|0.0|13|segment|60-70|15|0.6337|0.0|
|shift|30|0.0|13|segment|70-80|0|-|-|
|shift|30|0.0|13|segment|80-90|12|0.8929|0.0|
|shift|30|0.0|13|segment|90-100|39|0.9877|0.0|
|shift|30|0.0|20|production|0-10|229|0.0079|0.0|
|shift|30|0.0|20|production|10-20|19|0.1439|0.0|
|shift|30|0.0|20|production|20-30|32|0.2603|0.0|
|shift|30|0.0|20|production|30-40|12|0.3583|0.0|
|shift|30|0.0|20|production|40-50|17|0.444|0.0|
|shift|30|0.0|20|production|50-60|3|0.5941|0.0|
|shift|30|0.0|20|production|60-70|9|0.6608|0.0|
|shift|30|0.0|20|production|70-80|25|0.7577|0.0|
|shift|30|0.0|20|production|80-90|2|0.8224|0.0|
|shift|30|0.0|20|production|90-100|69|0.9838|0.0|
|shift|30|0.0|20|segment|0-10|229|0.0079|0.0|
|shift|30|0.0|20|segment|10-20|19|0.1439|0.0|
|shift|30|0.0|20|segment|20-30|32|0.2603|0.0|
|shift|30|0.0|20|segment|30-40|12|0.3583|0.0|
|shift|30|0.0|20|segment|40-50|17|0.444|0.0|
|shift|30|0.0|20|segment|50-60|3|0.5941|0.0|
|shift|30|0.0|20|segment|60-70|9|0.6608|0.0|
|shift|30|0.0|20|segment|70-80|25|0.7577|0.0|
|shift|30|0.0|20|segment|80-90|2|0.8224|0.0|
|shift|30|0.0|20|segment|90-100|69|0.9838|0.0|
|shift|60|0.0|6|production|0-10|291|0.0068|0.0|
|shift|60|0.0|6|production|10-20|39|0.1498|0.0|
|shift|60|0.0|6|production|20-30|9|0.2459|0.0|
|shift|60|0.0|6|production|30-40|23|0.3181|0.0|
|shift|60|0.0|6|production|40-50|12|0.4915|0.0|
|shift|60|0.0|6|production|50-60|6|0.5146|0.0|
|shift|60|0.0|6|production|60-70|2|0.6268|0.0|
|shift|60|0.0|6|production|70-80|0|-|-|
|shift|60|0.0|6|production|80-90|12|0.8094|0.0|
|shift|60|0.0|6|production|90-100|24|0.98|0.0|
|shift|60|0.0|6|segment|0-10|291|0.0068|0.0|
|shift|60|0.0|6|segment|10-20|39|0.1498|0.0|
|shift|60|0.0|6|segment|20-30|9|0.2459|0.0|
|shift|60|0.0|6|segment|30-40|23|0.3181|0.0|
|shift|60|0.0|6|segment|40-50|12|0.4915|0.0|
|shift|60|0.0|6|segment|50-60|6|0.5146|0.0|
|shift|60|0.0|6|segment|60-70|2|0.6268|0.0|
|shift|60|0.0|6|segment|70-80|0|-|-|
|shift|60|0.0|6|segment|80-90|12|0.8094|0.0|
|shift|60|0.0|6|segment|90-100|24|0.98|0.0|
|shift|60|0.0|13|production|0-10|267|0.0116|0.0|
|shift|60|0.0|13|production|10-20|13|0.1493|0.0|
|shift|60|0.0|13|production|20-30|15|0.232|0.0|
|shift|60|0.0|13|production|30-40|35|0.3723|0.0|
|shift|60|0.0|13|production|40-50|3|0.4547|0.0|
|shift|60|0.0|13|production|50-60|6|0.5425|0.0|
|shift|60|0.0|13|production|60-70|20|0.639|0.0|
|shift|60|0.0|13|production|70-80|3|0.7592|0.0|
|shift|60|0.0|13|production|80-90|12|0.8929|0.0|
|shift|60|0.0|13|production|90-100|44|0.9802|0.0|
|shift|60|0.0|13|segment|0-10|267|0.0116|0.0|
|shift|60|0.0|13|segment|10-20|13|0.1493|0.0|
|shift|60|0.0|13|segment|20-30|15|0.232|0.0|
|shift|60|0.0|13|segment|30-40|35|0.3723|0.0|
|shift|60|0.0|13|segment|40-50|3|0.4547|0.0|
|shift|60|0.0|13|segment|50-60|6|0.5425|0.0|
|shift|60|0.0|13|segment|60-70|20|0.639|0.0|
|shift|60|0.0|13|segment|70-80|3|0.7592|0.0|
|shift|60|0.0|13|segment|80-90|12|0.8929|0.0|
|shift|60|0.0|13|segment|90-100|44|0.9802|0.0|
|shift|60|0.0|20|production|0-10|225|0.0078|0.0|
|shift|60|0.0|20|production|10-20|22|0.1398|0.0|
|shift|60|0.0|20|production|20-30|21|0.2711|0.0|
|shift|60|0.0|20|production|30-40|6|0.3289|0.0|
|shift|60|0.0|20|production|40-50|17|0.4393|0.0|
|shift|60|0.0|20|production|50-60|4|0.5887|0.0|
|shift|60|0.0|20|production|60-70|6|0.6819|0.0|
|shift|60|0.0|20|production|70-80|29|0.7634|0.0|
|shift|60|0.0|20|production|80-90|3|0.8576|0.0|
|shift|60|0.0|20|production|90-100|85|0.9801|0.0|
|shift|60|0.0|20|segment|0-10|225|0.0078|0.0|
|shift|60|0.0|20|segment|10-20|22|0.1398|0.0|
|shift|60|0.0|20|segment|20-30|21|0.2711|0.0|
|shift|60|0.0|20|segment|30-40|6|0.3289|0.0|
|shift|60|0.0|20|segment|40-50|17|0.4393|0.0|
|shift|60|0.0|20|segment|50-60|4|0.5887|0.0|
|shift|60|0.0|20|segment|60-70|6|0.6819|0.0|
|shift|60|0.0|20|segment|70-80|29|0.7634|0.0|
|shift|60|0.0|20|segment|80-90|3|0.8576|0.0|
|shift|60|0.0|20|segment|90-100|85|0.9801|0.0|

## Reproduction

From project root run python -m pytest -q, then python validate.py. For new history first run python collect.py --fetch with the required environment variable. The ledger reserves every attempt. See AGENTS.md for the live commands.

[RailCore live endpoint and response semantics](https://railcore.tech/docs/api/live-train)


## 2025 seasonal collection update — 19 December 2026

One of 25 pairs accepted. The 1 January 12548 origin run reached AGC on 2 January at 11:25:35 IST against 07:15 (+250 min 35 s). Train 12002 departed 09:41:03 against 07:55. Scheduled gap 40 minutes. The connection was missed by 104 min 32 s before transfer time. Treat as a fog-season example, weather unverified. Timestamps present 26/28 and 19/20. Missing events retained as blank.

12004 eligible on 3 February at CNB, scheduled arrival 11:23. Skip 3 March SBC (12007 had only one upstream station with actuals), and 2 December NDLS (12013 missing origin departure). July pending. Sample too small for seasonal scoring. Earlier validation tables refer to December 2026 only.

RailCore route discovery rejected historical date 2025-02-03 (400) and returned 403 SCOPE_MISSING for CNB–PRYJ on 2026-12-21. Enable journeys:read. Use another future service date to discover candidates, then verify every 2025 timetable from its own run. Task ledger journey seasons2025 has 7/80 requests including probe, day total 35/90. Resume using season_fetch.py and data/processed/seasons2025/plan.json. python season_data.py regenerates runs.csv, connections.csv and availability.csv there. The original CSVs remain available for the earlier study.

## Seasonal data checkpoint — 19 December 2026, daily cap reached

This supersedes the earlier one-pair checkpoint. 21/25 usable 2025 connections, 42 accepted runs, 634 station rows. Today 90/90 attempts including 28 before this task. Task seasons2025 used 62/80 including discovery and probe. 18 calls remain after midnight IST. The next collection must read data/calls.sqlite, data/processed/seasons2025/plan.json and availability.csv, and reuse all cached responses. Never repeat an attempted train/date. No scoring at this checkpoint.

RailCore granted journeys:read. Route discovery requires present/future dates so candidates came from 22 Dec 2026 route searches. Each scheduled gap below comes from that pair's own historical responses. Source https://railcore.tech/docs/api/live-train defines started_at as actual departure at the first station. Count it only at that station, including upstream evidence for 12007 at MAS. Preserve missing station actuals in runs.csv, keep started_at separately, record departure_source in connections.csv. This resolves the earlier rejection of 3 March and 2 December. Season labels describe calendar periods. Routes and seasons are confounded.

- AGC 12548 to 12002, Jan 2/9/16/23/30, terminating, requested pair, 40 min. 1 Jan origin arrived on 2 Jan 11:25:35 vs 07:15, +250m35s. 12002 left 09:41:03. Missed by 104m32s.
- CNB 12004 to 12308, Feb 5/19, passing, 107 min. 12308 runs four days per week, enters CNB on day 2. Feb 9/13 had no second run (404), Feb 26 missing second departure. Feb 3 had only an inbound probe. Feb 12 outgoing is cached and eligible (Feb 11 origin). Fetch 12004 Feb 12 first. For two more pairs try Fri origins Feb 7/21 for 12308 and next-day 12004, verifying availability before spending both calls. Alternatives include Feb 14 origin, other verified running days. Keep one train pair per site.
- SBC 12007 to 20660, Mar 3/10/15/21/29, passing, avoids Thursdays, daily Mysuru departure, 60 min.
- RN 12051 to 12618, Jul 2/8/15/22/29, passing, daily southbound services, 2025 monsoon gap 85 min. 12618 starts previous day.
- NDLS 12419 to 12013, Dec 2/3/15/29, terminating, daily inbound from Lucknow, 90 min. Dec 8 missing inbound arrival, Dec 22 insufficient upstream reports. Try Dec 20 or 21 to spread dates. Fetch 12419 first.

Use season_fetch.fetch and season_data.inspect, persist plan after each change and season_data.build(plan) after collection. Client reads RAILCORE_KEY then RAILCORE_API_KEY, load Windows user variables into process if needed. Each fetch reserves a call in the existing ledger and checks both caps. Run only the seasonal validation after collection per latest Steps 1–5. Keep the legacy study independent. New CSVs under data/processed/seasons2025. No replacements of named trains so far.
