# Fog Mode • Amazon Winter Hackathon

Read HANDOFF.md and fog_keyless.py first. Gemini-v3-reference.txt is the original proposal, superseded by v5.1. Current user scope is connection detection only. Defer alternatives, alerts, passenger replies, UI and AWS deployment. Keep answers concise. Evaluate criticism independently, demonstrate genuine issues with tests and explain rejections. Prefer simple, free solutions on Windows and Python 3.11. Explain the purpose and expected results of any commands handed to the user.

Run python fog_keyless.py for offline regression tests. Never expose, hardcode, log or commit credentials. The user has obtained a RailCore key. Its local configuration is unconfirmed. Check only whether RAILCORE_KEY exists. Do not dump the environment. Do not automate Loko polling.

## Purpose and scope
Assess missed connections only. Exclude alternatives, notifications, app, AWS and reply loops.
20 Dec 2026: the user authorized an AWS scheduled check (aws/, see aws/README.md): EventBridge Scheduler, Lambda, DynamoDB, SNS email on state change, ap-south-1, profile aws-agent. The same stack hosts page.html through a public Lambda Function URL (aws/web.py). It is open to anyone with the link, with no access code, and has its own RailCore caps of 60 calls a day and 250 a month, caches lookups in DynamoDB (station search once per 3-letter start), separate from the schedule's 45 a day and 150 a month. It reuses fog_keyless.py unchanged, uses RailCore only, makes no retries, has its own caps in DynamoDB, keeps the keys in SSM /fogmode/railcore-key and optional /fogmode/railcore-key-2 (set by the user; aws/keys.py switches to the next key on 429/402/401/403 and parks the used-up one in DynamoDB), and is deployed with the schedule disabled. Alternatives, reply loops and Loko polling stay excluded.

## Current production model
fog_keyless.py v5.1 supersedes the v4 description. Base = scheduled arrival + last paired actual minus scheduled event. Signed extra delay quantiles (-4,3,16) give normal scales 7/1.2815515655 and 13/1.2815515655 around 3. For departure D and last proven upstream L, integrate S(max(D-T,L)-base)/S(L-base) in log space over 2000 triangular T midpoints (same 4/6/10, different 8/13/22, unknown 8/15/28 plus extra). Actual arrival locks T survival. Now is an inbound sensitivity only. Strictly rising three departures add bounded trend stress. TTL 5 min. Revised replaces booked, eligible ETD takes priority.
Validate identity, route, disruptions, timestamps. Actual departure gives MISSED with proof, UNKNOWN without arrival order, else DEPARTED. Missing anchor or expired forecast gives UNKNOWN. Stale after booked gives UNKNOWN. High >=45% gives AT_RISK unless stale conflict. Conflict, unclear high inbound, >=15%, high stress or stale scheduled >=15% give WATCH. Otherwise uncertain or beyond P90 gives UNKNOWN, else LOW_RISK. No state memory.

## Design history
v1 invented window constants and nonprobabilistic labels. v2/v3 proposed probabilities, separate confidence and hysteresis. v4 brief describes time conditioning, deterministic grid, scheduled fallback, state deduplication and removal of widening and correlation. Actual v5.1 keeps separate scenarios and no alert loop. Silence proves no stop, so no report-age penalty. No evidence for one-sided widening. Early arrival rules out a schedule floor. Loko server polling needs permission.

## Research findings
18 Dec 2026 (n=1) AGC 06:43:43 to 09:53:41, gap 189m58s, platforms 5 to 1, modeled transfer miss 0%, boarding unknown. AH 05:54:09 to AGC took 49m34s over 24 km versus 77 scheduled, extra delay -27.43 min.

## Data and API
Validation reads RAILCORE_API_KEY only. RailCore GET /v1/trains/{number}/live?date=origin in IST. GG 12548 Mon Wed Thu Sun previous day, 12280 daily same day (NZM in Dec 18 payload). Use returned timetable. 404 absent, 429 respect Retry-After, 402 monthly stop, 401/403 access stop. data/calls.sqlite and data/plans.jsonl count attempts conservatively. Caps 64 history, 60 per live journey, 90 daily vs plan 100 daily/500 monthly. Local ledger cannot see other clients.

## Decisions made by Codex
Use common random numbers for deterministic simulation. Preserve original production source. Commands run from project root with Python 3.13, numpy scipy pytest. Use python -m pytest -q when pytest is outside PATH.

## Known problems and phase 1
tests/test_detector.py (python -m pytest -q) covers regression, simulation, properties, events and budget. test_mc worst 0.1439912 percentage points (2000 cases x 1M). test_p1_tail no collapse. test_p2_sequence no stale switch (1.6% vs scheduled 88.2%), test_hysteresis three strict expected failures for missing memory, test_p2_refresh_gap no refresh at WATCH. test_p3_feed no replay() or hardcoded silence, TTL and evidence matter. test_out_of_order_events exposes unchecked chronology. test_p4_p5_real confirms recovery and actual second delay, cannot infer historical forecasts.
## What has been built
rail.py guards collection, pytest.ini sets imports, fixtures/*.json are earlier reduced extracts. fog_keyless.py original self-test via python fog_keyless.py.

### Phase 2
collect.py --fetch probes 18 Dec 2025 then collects matched dates. python collect.py rebuilds data/processed/runs.csv and connections.csv (editable fog_label) and tests/fixtures/real from data/raw. Required environment name absent, 2025 support unknown. Cached 18 Dec 2026 n=1, 27 rows. Prior 5 requests included, zero new, 59 history and 495 local monthly headroom. Exclude 17 Dec journey previously fetched without raw storage. Calendar labels are proxies. Preserve missing actuals even on COMPLETED runs.
### Phase 3
analysis_tools.py track() writes stretches.csv and recovery.csv, included by python validate.py. AH positive slack 27.43 min (1/1 fog), no normal comparison or delay correlation. Train 2 recovery 0.62 min (1/1 last stopping departure). Prediction errors from shared replay clock below. Use event timestamps, skip missing actuals, no historical ETA claims.
### Phase 4
python replay.py writes data/processed/replay.csv.gz with inputs, reference outcomes and production classify() results. 3348 rows for n=1 journey. 12280 forecast minus actual median -2.33 min at 0–30 min (6 checks), -1.63 at 30–60 (6), -3.33 at 60–120 (12), -23.68 beyond (46). Assume immediate reporting and fixed timetable platforms, no synthetic updates between stations. Timestamped ETDs unavailable. Drop whole stations with common seeded masks. Shift event and schedule clocks equally. Control deliberately uses realized arrival to construct schedule.
### Phase 5
python score.py scores chronological last 30% (single date descriptive only). 3237/3279 forecast ticks. All 32 real arrival PITs below P10 on one date. T=13 Brier 0.14185 shifted n=411 vs naive 0.12409 and scheduled 0.20195. No real false alarm (0/1), 5/9 shifted safe trips warned, 0/15 isolated stale transitions to low. tests 12 passed and 3 strict expected failures. Repeated ticks are dependent. Score only available predictions, retain missing ticks for warning evaluation.
### Phase 6 — Next live recording
Monday 21 Dec 2026 at 04:05 IST (GG origin Sunday 20th). From project root python scripts/record_live.py 2026-12-21 logs data/live snapshots and ticks. After both trains finish run python scripts/score_live.py 2026-12-21 for live_report.md. No production scheduler exists. Use 30 min from 04:05 then 10 min from 06:05 through 10:05 (29 paired slots, 58 calls plus 2 reserved). Cache completed trains. Snapshot smoke test n=1 completed, no real-time ticks yet. Outside window, no scheduler installed.
### Phase 7
models/segment_runtime.py used by python validate.py for offline VALIDATION_REPORT.md. tests/test_validation.py checks causal reveal, proxy, recording and pooling. 16 tests passed across suites and 3 strict expected failures. No training dates, zero eligible inbound ticks, segment fallback ties production (0.14185 shifted T13 n=411). No evidence for alternative departure rule. No production edits.
## Next steps
1. Test segment runtime on more dates (-27.43 min residual).
2. Compare departure models with recorded feeds (shifted T13 Brier 0.14185 vs naive 0.12409).
3. Validate chronology and state memory (1 chronology gap, 3 expected failures). Open questions include actual reporting lag, transfer-time evidence and weather labels.
Next recording 21 Dec 04:05 IST, see Phase 6. Run python collect.py --fetch then python validate.py once required environment is present. Report is regenerated offline. Prior phase notes describe the initial sample only.
### Final verification
tests/test_guard.py mocks HTTP errors, cache, headers, redaction and daily cap. Across runs 23 passed, 3 expected failures. No live credential loaded. Caller must set RAILCORE_API_KEY for validation. Legacy standalone CLI is unchanged and outside the validation ledger. RailCore docs describe actual destination ETA after completion, but 12280 lacked eta_destination_at and several actuals. Use station actuals only. Avoid simultaneous collectors. No evidence to claim useful candidate accuracy yet.

### Historical availability check, 19 December 2026
23 new guarded probes, 28 attempts total, 36 history attempts left. Used the existing Windows credential mapped to RAILCORE_API_KEY in the child process only. Raw responses and ledger saved locally. Oldest observed actual 12280 JHS 20 Dec 2018 14:03 IST (only one actual station). Earliest sampled 12280 AGC departure 19 Dec 2019 11:38. Earliest sampled matching AGC arrival and departure 15 Jun 2023 07:20:36 and 09:54:37. Also both AGC events on 18 Dec 2023, 19 Dec 2024, 18 Dec 2025. Availability varies by date. 2025 pair has 12548 COMPLETED, 12280 AT_STATION with AGC actual departure. The current completed-only collector will skip this pair and may repeat the probe. Check cached dates before further collection. No universal cutoff established.

### 2025 seasonal collection — Step 0, 19 December 2026
One call for 12548 originating 1 Jan 2025. Cached data/raw/12548/2025-01-01.json, HTTP 200 COMPLETED. Of 28 scheduled events at 15 stops, 26 had actual timestamps. SBIB and PDWA lacked actual departures. AGC actual arrival 2 Jan 11:25:35 IST. Applied the requested full station history check and stopped before pair collection. Ledger 29 calls today including 28 earlier attempts. No validation run.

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

## 21-date 2025 offline study — 19 December 2026
Run python -B -m pytest -p no:cacheprovider -q tests/test_maths_2025.py -rx and python -B math2025.py in the project root. Rerun after tomorrow's collection adds four dates. Check the narrative and denominators against the expanded data. VALIDATION_REPORT_legacy.md retains the earlier study. The older validate.py targets a different dataset and overwrites VALIDATION_REPORT.md.

No network, training, ledger access, schedule changes or production edits in this study. New tests 18 passed including 8 known answers and 500 randomized trials, six strict expected failures (test_diverted both legs, test_reversed both legs and both arrival orders). Verify chronology before declaring a final outcome and classify a confirmed lost interchange on diversion. These are proposals only.

Station fields present 1088/1184. Six of 21 dates pass the one-minute rule when using started_at as actual origin departure where station departure is absent. All 15 rejected dates had conflicting zero origin delay, four also had reversed events. Excluded from Parts 3–5, including 29 December. First At Risk lead 466.05 and 245.63 minutes on 2 Jan and 15 Dec, respectively. Both UNKNOWN at departure and MISSED after arrival. One false alarm among four eligible positive gaps (9 Jan AGC, 95 min). Naive also 1/4. Shifted T=13 Brier 0.1191 vs 0.1314 naive, 6165 forecast ticks across 90 scenarios, two real misses, not interpretable. No tuning. Arrival tails 46.1% low, 23.6% high on 1312 repeated ticks across all 21. Integrity subset 38.0% and 42.0% on 405 ticks. Keep the original data flags available and investigate origin delay semantics before relaxing integrity rules.
## Additional 2026 RailCore sample collected 19 December 2026

The user authorized 60 additional calls on the separate key. The ledger records paid60_dec19, 60 distinct HTTP 200 responses, last header 440 credits remaining. This is independent of seasons2025 and its 80-attempt cap. Preserve the original sample. No fitting or scoring performed.

Sampling plan fixed before fetching. January and April 2026 each cover five dates per pair, AGC 12548 to 12002, NDLS 12419 to 12013, SBC 12007 to 20660. The dates differ across routes. Treat months as calendar groups. Times include IST offsets and gaps use minutes. Missing values stay blank.

- all_station_rows.csv contains all 830 station rows across 60 runs. plan.json lists site, journey date, first train and origin date, second train and origin date, calendar group.
- availability.csv contains the original minimum-data checks. Three 12419 arrivals are missing. audited_connections.csv shows the original audit for the other 27 pairs. Its started_at fallback may be unreliable. strict_connections.csv contains the sole pass (4 April, Bengaluru).
- direct_checks.csv flags when started_at equals a later departure (26 runs). direct_pairs.csv is a separate exploratory subset of 14 pairs. It ignores started_at entirely, requires direct interchange events and original upstream coverage from station fields, and checks chronology and available delay fields within one minute. It includes a 36-minute negative gap at NDLS on January 24. That date failed the original full audit. Keep these results apart from strict validation.
- checked_segments.csv contains 226 non-origin stopping departures to interchange arrivals over 27 Train 1 dates. Both endpoints have direct actuals and agree with their reported delays within one minute. Extra delay is arrival delay minus upstream departure delay. Use these for segment maths only. Split by journey date, since multiple observations on one run are dependent.

### Calibration part 1
Across the 2025–26 seasonal plans and paired Agra cache, 93 of 119 run-role records pass versus 53 under the earlier started_at rule. Connections rose from 8 to 35 of 59 candidates. Missing direct departure still excludes 15 and 29 December 2025 NDLS. 24 January 2026 qualifies. See data/processed/calibration for all exclusions.

### Calibration part 2
415 departure-to-arrival observations from 54 inbound runs in data/processed/calibration_obs.csv. Each observation retains the run identity and scheduled horizon.

### Calibration part 3
config/delay_profiles.json holds the full-sample research table. Replay fits separate profiles in each fold. Each run receives equal total weight per fitted pool. Minimum eight runs and strictly ordered quantiles, with horizon pool then all-data fallback.

### Calibration part 4
Completed held-out replay with both splits. Coverage, Brier, shift calibration, warnings and real outcomes are in data/processed/calibration. Origin gaps were not imputed.

### Calibration parts 4 and 5
Completed leave-one-run-out and 2025-to-2026 replay, including January and April 2026 separately. Table alone and table plus overdue re-anchoring passed all four criteria in leave-one-run-out. Both failed coverage in the year split. The combined variant also added false alarms. Re-anchoring alone failed coverage and T=13 Brier in both checks. No calibration candidate was adopted. The exact delay range and probability formula stay at their v5.1 values.

### Calibration part 6
Fog Mode v5.2 validates actual event order before terminal states, detects a confirmed loss of the interchange on diversion or partial cancellation, and carries At Risk with data_delayed across stale inputs. Pass the previous state of the same journey via previous_state or CLI --previous-state. The recorder loads the prior tick for the same journey. Fresh departure evidence and contradictory timestamps can end a stale hold. January 2 retained At Risk for 19 affected stale ticks. Its recorded departure remained UNKNOWN until the arrival order could be confirmed. Probability functions and thresholds are unchanged. Full suite 52 passed, 2 expected failures for fresh-report threshold hysteresis, 1 external pytest-plugin deprecation warning.

Offline rerun from project root
1. python -B prepare_calibration.py
2. python -B score_calibration.py
3. python -B calibration_report.py
4. python -m pytest -q

CALIBRATION_REPORT.md explains the v5.2 decision and points to the detailed CSVs. VALIDATION_REPORT.md retains the earlier validation as a historical snapshot. This task made zero API calls and did not access the key, call ledger or collection schedule.
