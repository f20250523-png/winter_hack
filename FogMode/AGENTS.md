# Fog Mode • Amazon Winter Hackathon

Read HANDOFF.md and fog_keyless.py first. Gemini-v3-reference.txt is the original proposal, superseded by v5.1. Current user scope is connection detection only. Defer alternatives, alerts, passenger replies, UI and AWS deployment. Keep answers concise. Evaluate criticism independently, demonstrate genuine issues with tests and explain rejections. Prefer simple, free solutions on Windows and Python 3.11. Explain the purpose and expected results of any commands handed to the user.

Run python fog_keyless.py for offline regression tests. Never expose, hardcode, log or commit credentials. The user has obtained a RailCore key. Its local configuration is unconfirmed. Check only whether RAILCORE_KEY exists. Do not dump the environment. Do not automate Loko polling.

## Purpose and scope
Assess missed connections only. Exclude alternatives, notifications, app, AWS and reply loops.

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
