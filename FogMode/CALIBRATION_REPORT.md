# Fog Mode calibration

| Check | Variant | Within 80% band per run | Within band per forecast | Brier at 13 min | False alarms on real pairs | Real misses and warning lead | Verified real misses |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Leave one run out | Production | 29.6% (n=54) | 25.7% (n=2954) | 0.3137 | 7/33 | 2025-01-02 · 466 min, 2026-01-24 · 367 min | 2 · not interpretable |
| Leave one run out | Table | 74.1% (n=54) | 74.1% (n=2954) | 0.2014 | 4/33 | 2025-01-02 · 466 min, 2026-01-24 · 367 min | 2 · not interpretable |
| Leave one run out | Re-anchor | 33.3% (n=54) | 26.1% (n=2954) | 0.3139 | 7/33 | 2025-01-02 · 466 min, 2026-01-24 · 367 min | 2 · not interpretable |
| Leave one run out | Table + re-anchor | 81.5% (n=54) | 74.5% (n=2954) | 0.2017 | 4/33 | 2025-01-02 · 466 min, 2026-01-24 · 367 min | 2 · not interpretable |
| Leave one run out | Naive | 0.0% (n=54) | 0.0% (n=2954) | 0.3155 | 6/33 | 2025-01-02 · 466 min, 2026-01-24 · 367 min | 2 · not interpretable |
| 2025 → 2026 | Production | 39.3% (n=28) | 28.1% (n=1386) | 0.3265 | 3/18 | 2026-01-24 · 367 min | 1 · not interpretable |
| 2025 → 2026 | Table | 82.1% (n=28) | 61.4% (n=1386) | 0.2714 | 3/18 | 2026-01-24 · 367 min | 1 · not interpretable |
| 2025 → 2026 | Re-anchor | 39.3% (n=28) | 28.4% (n=1386) | 0.3268 | 3/18 | 2026-01-24 · 367 min | 1 · not interpretable |
| 2025 → 2026 | Table + re-anchor | 75.0% (n=28) | 61.3% (n=1386) | 0.2719 | 4/18 | 2026-01-24 · 367 min | 1 · not interpretable |
| 2025 → 2026 | Naive | 0.0% (n=28) | 0.0% (n=1386) | 0.3248 | 2/18 | 2026-01-24 · 367 min | 1 · not interpretable |
| January 2026 | Production | 46.2% (n=13) | 28.2% (n=648) | 0.3725 | 3/8 | 2026-01-24 · 367 min | 1 · not interpretable |
| January 2026 | Table | 61.5% (n=13) | 48.9% (n=648) | 0.3317 | 3/8 | 2026-01-24 · 367 min | 1 · not interpretable |
| January 2026 | Re-anchor | 46.2% (n=13) | 28.7% (n=648) | 0.3727 | 3/8 | 2026-01-24 · 367 min | 1 · not interpretable |
| January 2026 | Table + re-anchor | 53.8% (n=13) | 48.8% (n=648) | 0.3324 | 4/8 | 2026-01-24 · 367 min | 1 · not interpretable |
| January 2026 | Naive | 0.0% (n=13) | 0.0% (n=648) | 0.3679 | 2/8 | 2026-01-24 · 367 min | 1 · not interpretable |
| April 2026 | Production | 35.7% (n=14) | 30.1% (n=688) | 0.2663 | 0/9 | — | 0 · not interpretable |
| April 2026 | Table | 100.0% (n=14) | 76.0% (n=688) | 0.2003 | 0/9 | — | 0 · not interpretable |
| April 2026 | Re-anchor | 35.7% (n=14) | 30.1% (n=688) | 0.2668 | 0/9 | — | 0 · not interpretable |
| April 2026 | Table + re-anchor | 92.9% (n=14) | 75.9% (n=688) | 0.2006 | 0/9 | — | 0 · not interpretable |
| April 2026 | Naive | 0.0% (n=14) | 0.0% (n=688) | 0.2691 | 0/9 | — | 0 · not interpretable |

**Decision.** The production delay range stays at −4, +3 and +16 minutes. The table improved held-out coverage and 13-minute Brier score, but in the 2026 year split 34.8% of arrivals fell below its P10 forecast, above the 20% limit.

## Audit and recovered records


| Year | Run checks | Passed before | Passed now | Connection checks | Passed before | Passed now |
| --- | --- | --- | --- | --- | --- | --- |
| 2025 | 57 | 28 | 43 | 28 | 6 | 16 |
| 2026 | 62 | 25 | 50 | 31 | 2 | 19 |
| Both | 119 | 53 | 93 | 59 | 8 | 35 |

These figures use both collection plans and the cached Agra pairs for 2025 and 2026. Run checks count the train, origin date, interchange and role. The before column reapplies the former origin fallback to the same inputs and applies the same basic eligibility checks. A pair needs an identified run and direct interchange event with a schedule for each leg. An inbound run also needs a direct upstream departure anchor. Existing raw records were preserved.

Where started_at matches a direct station departure, the audit records the matching station and checks that station's actual time against its own schedule. A zero delay without an actual event is missing evidence. The audit still rejects backward times and discrepancies greater than one minute for direct events. The detailed CSVs list every pass and exclusion.

January 2, 2025 and January 24, 2026 are the two verified misses. December 15 and December 29, 2025 both lack a direct New Delhi departure. Their prior reported shortfalls of 83.13 and 183.27 minutes depended on started_at. They were excluded before fitting or scoring any connection replay. Eligible inbound runs from those days can still inform arrival calibration in other folds.

## Delay observations and fitting


| Interchange | Minutes remaining | Observations | Distinct inbound runs |
| --- | --- | --- | --- |
| AGC | <90 | 13 | 13 |
| AGC | >=90 | 189 | 17 |
| CNB | <90 | 6 | 6 |
| CNB | >=90 | 23 | 6 |
| NDLS | <90 | 10 | 10 |
| NDLS | >=90 | 143 | 11 |
| RN | <90 | 5 | 5 |
| RN | >=90 | 8 | 5 |
| SBC | >=90 | 18 | 15 |

415 observations across 54 distinct inbound runs. Each compares delay at a directly observed upstream departure with delay at the interchange arrival. Horizon is the scheduled time between the two events. An approach here is the inbound service's interchange, with one inbound service per interchange in the sample. Each run gets equal total weight in a fitted cell. The empirical quantiles use the first value where cumulative weight reaches 10%, 50% and 90%. Fewer than eight runs or a collapsed range triggers horizon pooling, then all-data pooling. The existing range is the last fallback if even the all-data fit is invalid. The saved profile is a research fit on the full sample.

## Evaluation

Each leave-one-run-out fit excludes every observation from the inbound test run. The year split fits on all eligible 2025 records and checks 2026, including the January and April breakdowns. The combined year result also includes the one cached December 2026 journey. April is a later-season check on the 2025 fit, which includes several seasons. Season and route remain mixed. No weather was verified.

Coverage per run uses the last eligible pre-arrival forecast per run and group. Coverage per forecast counts each five-minute tick with a verified anchor. Route and horizon details are in coverage.csv. For the naive rule the interval is the point ETA. Its low coverage is expected for an interval of width zero. Brier score measures probability error, with lower values better. The shifted sample moves every outbound event by the same amount and checks the 15 requested scheduled gaps with 6, 13 and 20 minute walks. Risk probabilities are scored on all anchored pre-departure ticks. Alerts require a future departure forecast. The naive rule uses the same ETA and forecast, and the actual arrival once known. A warning leads the actual departure by the number of minutes shown. When a warning fires on the opening replay tick, the reported lead is a lower bound. Routes and repeated five-minute forecasts are dependent. Wilson intervals describe the individual forecast bins, and the report labels results with fewer than ten original misses as not interpretable.

Real alarm counts use triangular walking-time risk and the existing 45% At Risk classification. A negative station-to-station margin is a verified miss. Passenger boarding was unobserved. The candidate benchmark uses the original stateless detector for every version. Only previously revealed station events enter each forecast. The historical replay assumes immediate reports.


| Check | Variant | Run below | Run within | Run above | Forecast below | Forecast within | Forecast above | Real misses |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Leave one run out | Production | 63.0% | 29.6% | 7.4% | 57.5% | 25.7% | 16.9% | 2 · not interpretable |
| Leave one run out | Table | 16.7% | 74.1% | 9.3% | 10.7% | 74.1% | 15.2% | 2 · not interpretable |
| Leave one run out | Re-anchor | 66.7% | 33.3% | 0.0% | 57.5% | 26.1% | 16.4% | 2 · not interpretable |
| Leave one run out | Table + re-anchor | 18.5% | 81.5% | 0.0% | 10.8% | 74.5% | 14.8% | 2 · not interpretable |
| Leave one run out | Naive | 70.4% | 0.0% | 29.6% | 65.5% | 0.0% | 34.5% | 2 · not interpretable |
| 2025 → 2026 | Production | 57.1% | 39.3% | 3.6% | 64.9% | 28.1% | 6.9% | 1 · not interpretable |
| 2025 → 2026 | Table | 17.9% | 82.1% | 0.0% | 34.8% | 61.4% | 3.8% | 1 · not interpretable |
| 2025 → 2026 | Re-anchor | 60.7% | 39.3% | 0.0% | 65.0% | 28.4% | 6.6% | 1 · not interpretable |
| 2025 → 2026 | Table + re-anchor | 25.0% | 75.0% | 0.0% | 35.0% | 61.3% | 3.8% | 1 · not interpretable |
| 2025 → 2026 | Naive | 67.9% | 0.0% | 32.1% | 73.5% | 0.0% | 26.5% | 1 · not interpretable |
| January 2026 | Production | 46.2% | 46.2% | 7.7% | 57.9% | 28.2% | 13.9% | 1 · not interpretable |
| January 2026 | Table | 38.5% | 61.5% | 0.0% | 44.0% | 48.9% | 7.1% | 1 · not interpretable |
| January 2026 | Re-anchor | 53.8% | 46.2% | 0.0% | 58.0% | 28.7% | 13.3% | 1 · not interpretable |
| January 2026 | Table + re-anchor | 46.2% | 53.8% | 0.0% | 44.1% | 48.8% | 7.1% | 1 · not interpretable |
| January 2026 | Naive | 61.5% | 0.0% | 38.5% | 70.4% | 0.0% | 29.6% | 1 · not interpretable |
| April 2026 | Production | 64.3% | 35.7% | 0.0% | 69.0% | 30.1% | 0.9% | 0 · not interpretable |
| April 2026 | Table | 0.0% | 100.0% | 0.0% | 23.1% | 76.0% | 0.9% | 0 · not interpretable |
| April 2026 | Re-anchor | 64.3% | 35.7% | 0.0% | 69.0% | 30.1% | 0.9% | 0 · not interpretable |
| April 2026 | Table + re-anchor | 7.1% | 92.9% | 0.0% | 23.3% | 75.9% | 0.9% | 0 · not interpretable |
| April 2026 | Naive | 71.4% | 0.0% | 28.6% | 74.6% | 0.0% | 25.4% | 0 · not interpretable |

## Adoption gate

The coverage gate checks both run-weighted and per-forecast coverage. Table alone and table plus re-anchoring passed all four conditions in leave-one-run-out. The year-split coverage failure blocks both candidates, and the combined variant also increased real false alarms. Re-anchoring alone missed the coverage and Brier criteria in both checks.

| Check | Variant | Coverage | Brier | Fewer or equal false alarms | No later real warning |
| --- | --- | --- | --- | --- | --- |
| Leave one run out | Table | Pass | Pass | Pass | Pass |
| Leave one run out | Re-anchor | Fail | Fail | Pass | Pass |
| Leave one run out | Table + re-anchor | Pass | Pass | Pass | Pass |
| January 2026 | Table | Fail | Pass | Pass | Pass |
| January 2026 | Re-anchor | Fail | Fail | Pass | Pass |
| January 2026 | Table + re-anchor | Fail | Pass | Fail | Pass |
| April 2026 | Table | Fail | Pass | Pass | Pass |
| April 2026 | Re-anchor | Fail | Fail | Pass | Pass |
| April 2026 | Table + re-anchor | Fail | Pass | Pass | Pass |
| 2025 → 2026 | Table | Fail | Pass | Pass | Pass |
| 2025 → 2026 | Re-anchor | Fail | Fail | Pass | Pass |
| 2025 → 2026 | Table + re-anchor | Fail | Pass | Fail | Pass |

## Production state fixes in v5.2

- Timestamp reversals return UNKNOWN before either final travel state can be declared.
- A confirmed diversion or partial cancellation that removes the booked interchange returns DISRUPTED.
- An At Risk warning carries forward across stale updates with data_delayed. The recorder passes the prior state for the same journey. The CLI accepts --previous-state for the same purpose. Fresh evidence, a timestamp conflict or a recorded departure can end the hold.

### January 2, 2025 replay

Across 95 ticks, the original result dropped from At Risk to UNKNOWN during stale reports. The fix retained At Risk with data_delayed for 19 affected ticks. The first affected tick was 07:55:00 IST. At the recorded departure both versions returned UNKNOWN because the last inbound report preceded departure. Once both actuals are available, the detector can return MISSED. A state regression test separately exercises a stale forecast expiry and verifies that the warning now persists. The full replay is in jan02_state_timeline.csv.

| Time IST | Event | Before | After | Delayed flag |
| --- | --- | --- | --- | --- |
| 01:55:00 | First replay tick | AT_RISK | AT_RISK | False |
| 09:40:00 | Last forecast | UNKNOWN | AT_RISK | True |
| 09:41:03 | Recorded departure | UNKNOWN | UNKNOWN | False |

## Reproduce

From the Fog Mode project root run `python -B prepare_calibration.py`, then `python -B score_calibration.py` and `python -B calibration_report.py`. Run `python -m pytest -q` for the test suite. The calibration scripts read only local files. Details are in data/processed/calibration and the fitted research profiles are in config/delay_profiles.json.
