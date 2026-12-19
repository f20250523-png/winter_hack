# Fog Mode validation update

The recalibration study rechecked cached 2025–26 runs without network access. The corrected audit raised passes from 53 to 93 run checks and from 8 to 35 paired connections. It records started_at only where it matches a directly reported departure and keeps missing origin actuals blank. December 15 and December 29 New Delhi departures lack direct station actuals. January 24, 2026 now qualifies as a real miss.

The experimental weighted delay table and overdue re-anchoring failed the year-split adoption gate. The table reduced T=13 Brier from 0.3265 to 0.2714, while 34.8% of held-out arrival forecasts fell below P10 against a maximum of 20%. The production probability range stays at −4, +3 and +16 minutes. v5.2 includes the independent state fixes. The full pytest suite has 52 passes and two expected fresh-report hysteresis failures.

See CALIBRATION_REPORT.md for both held-out checks, the January 2 replay and commands. The previous 21-date study follows for reference. It applied the earlier audit rule.

---

# Fog Mode · 2025 offline validation

| Part | Result | Key observation | Sample |
| --- | --- | --- | --- |
| 1 · Formula and state tests | FAIL | 8/8 hand cases pass, 6 state failures | 24 tests, 500 random inputs |
| 2 · Integrity | FAIL | 6 pass, 15 excluded | 21 pairs, 42 runs |
| 3 · Missed connections | NOT INTERPRETABLE | 2/2 timely, 1 excluded | 2 real misses |
| 4 · False alarms | NOT INTERPRETABLE | 1/4 At Risk, 1/4 naive | 4 eligible of 18 made, 0 misses |
| 5 · Shifted departures | NOT INTERPRETABLE | 90 scenarios per transfer duration | 6 dates, 2 real misses |
| 6 · Arrival distribution | NOT INTERPRETABLE | 46.1% below P10, 23.6% above P90 | 21 dates, 1312 ticks |

**Q1 · Does the code implement the maths?** All eight examples and the sampled probability properties passed. Confirmed diversions and reversed timestamps exposed two state-handling gaps.

**Q2 · Did warnings work?** 2 of 2 eligible misses received timely warnings. The detector raised a false alarm on 1 of 4 eligible connections with positive gaps. Only 6 dates passed the strict audit. All warning, alarm and calibration results below are **not interpretable** under the ten-real-miss rule. A positive gap indicates available time. Actual passenger boarding is unobserved.

## 1 · Implementation

Run `python -m pytest -q tests/test_maths_2025.py -rx`. The 18 passing tests include 500 seeded trials (202501) of added walking time, later ETA and departure, platform ordering, probability bounds, translation and midnight rollover. Six strict expected failures preserve the requirements and make an unexpected pass visible. Cancellations, skipped stops, overlapping and unrelated partial cancellations on either leg, and departure before arrival all passed.

The known-arrival calculation evaluates triangular survival directly. With a fixed walk the code uses a single survival evaluation. The two forecast examples use no upstream bound (before=None). With variable walking time the code integrates 2,000 transfer quantiles. It conditions on the last proven upstream time. The current clock is a separate sensitivity.


| Case | Expected | Computed | Tolerance |
| --- | --- | --- | --- |
| different, 13 min, extra 0 | 0.642857 | 0.64285714 | 0.000001 |
| different, 18 min, extra 0 | 0.126984 | 0.12698413 | 0.000001 |
| different, 10 min, extra 0 | 0.942857 | 0.94285714 | 0.000001 |
| same, 8 min, extra 0 | 0.166667 | 0.16666667 | 0.000001 |
| unknown, 20 min, extra 0 | 0.246154 | 0.24615385 | 0.000001 |
| different, 18 min, extra 5 | 0.642857 | 0.64285714 | 0.000001 |
| 09:05 to 09:30, fixed 13 | 0.187469 | 0.18747808 | 0.002 |
| 09:05 to 09:20, fixed 13 | 0.572635 | 0.57263190 | 0.002 |

## 2 · Data integrity

1088/1184 scheduled station timestamps were present. Each fraction below counts raw station fields only. I compared 1119 delay fields with actual minus scheduled time, allowing one minute. For missing first-station departures I used RailCore's separately recorded started_at, including checks against reported zero delays. This choice materially reduces the eligible set. A discrepancy flags a conflict in the feed, even when the station's own departure field is absent. No timestamps were imputed.

I checked station order across both complete routes, origin identity against the first scheduled departure, station day against the calendar date, and platform identifiers. All calculations use absolute times with offsets. Trains 12548, 12308 and 12618 use previous-day origin dates in this sample. Unknown platforms retain the unknown band. A leading 1 or 2 identifies the leg. Differences are in minutes. Every row with an issue is excluded from Parts 3–5.


All 15 original exclusions involved a zero origin delay that disagreed with the recorded start. Four also had backward timestamps. The audit cannot determine whether the zero represents a missing value or an on-time departure.

| Date | Station | Leg 1 | Leg 2 | Platforms | Integrity |
| --- | --- | --- | --- | --- | --- |
| 2025-01-02 | AGC | 26/28 | 19/20 | unknown | Pass |
| 2025-01-09 | AGC | 26/28 | 19/20 | different | Pass |
| 2025-01-16 | AGC | 26/28 | 19/20 | same | 2 NDLS departure delay 3.58 vs 0 |
| 2025-01-23 | AGC | 26/28 | 19/20 | different | 2 NDLS departure delay 98.78 vs 0, 2 MTJ arrival backwards by 3.58 min |
| 2025-01-30 | AGC | 26/28 | 19/20 | different | 2 NDLS departure delay 1.23 vs 0 |
| 2025-02-05 | CNB | 12/14 | 51/56 | different | 1 NDLS departure delay 5.90 vs 0 |
| 2025-02-19 | CNB | 13/14 | 52/56 | different | 1 NDLS departure delay 5.58 vs 0 |
| 2025-03-03 | SBC | 5/6 | 14/14 | different | 1 MAS departure delay 3.48 vs 0 |
| 2025-03-10 | SBC | 5/6 | 13/14 | different | Pass |
| 2025-03-15 | SBC | 5/6 | 14/14 | different | 1 MAS departure delay 5.18 vs 0 |
| 2025-03-21 | SBC | 5/6 | 14/14 | different | Pass |
| 2025-03-29 | SBC | 6/6 | 13/14 | different | 2 SBC departure delay 1.28 vs 0 |
| 2025-07-02 | RN | 17/20 | 77/84 | different | 1 CSMT departure delay 19.28 vs 0 |
| 2025-07-08 | RN | 16/20 | 79/84 | same | 1 CSMT departure delay 49.85 vs 0 |
| 2025-07-15 | RN | 18/20 | 79/84 | different | 1 CSMT departure delay 13.52 vs 0 |
| 2025-07-22 | RN | 17/20 | 79/84 | different | 1 CSMT departure delay 60.12 vs 0, 1 TNA arrival backwards by 5.18 min |
| 2025-07-29 | RN | 18/20 | 78/84 | different | 2 NZM departure delay 23.23 vs 0, 2 FDB arrival backwards by 3.93 min |
| 2025-12-02 | NDLS | 28/32 | 13/14 | different | 1 LKO departure delay 65.83 vs 0, 1 ON arrival backwards by 4.17 min, 2 NDLS departure delay 13.07 vs 0 |
| 2025-12-03 | NDLS | 28/32 | 12/14 | same | Pass |
| 2025-12-15 | NDLS | 28/32 | 12/14 | different | Pass |
| 2025-12-29 | NDLS | 30/32 | 12/14 | different | 1 LKO departure delay 7.02 vs 0, 2 NDLS departure delay 19.72 vs 0 |

### Signed timing checks on all three negative gaps

Departure minus arrival minus transfer, in minutes. Negative values indicate a shortfall. The whole-minute descriptions 104, 83 and 183 truncate seconds.

| Date | Station | Arrival IST | Departure IST | T=0 | T=13 | Departure source |
| --- | --- | --- | --- | --- | --- | --- |
| 2025-01-02 | AGC | 11:25:35 | 09:41:03 | -104.53 | -117.53 | actual_departure |
| 2025-12-15 | NDLS | 17:53:46 | 16:30:38 | -83.13 | -96.13 | started_at |
| 2025-12-29 | NDLS | 19:52:59 | 16:49:43 | -183.27 | -196.27 | started_at |

## 3 · Three missed connections

**Not interpretable.** Each timeline describes one real miss. The clock starts six hours before scheduled departure, advances every five minutes and includes the exact departure. A first signal on the opening tick may have been active earlier. PASS requires At Risk before actual arrival and at least 30 minutes before scheduled departure.

The replay assumes instantaneous station reporting and uses the recorded platforms throughout. It supplies the production classifier with revealed events only. Train 1 uses the latest signed delay, then actual arrival. Train 2 uses scheduled departure plus the latest observed delay floored at zero. Origin departures use schedule until observed. A fresh schedule retrieval is assumed before origin, then the five-minute freshness rule applies. Historical vendor forecasts and actual report latency are unavailable. P(miss) shows p_last. A dash means unavailable. The naive warning uses ETA plus 13 minutes. The schedule rule stays silent throughout these uncancelled journeys.

### 2025-01-02 · AGC · PASS

The model first warned at 01:55:00, 7 h 46 min 3 s before the second train left and 360 minutes before its scheduled departure. Return to Low Risk after At Risk — no. At the actual departure the state was **UNKNOWN**. The last upstream report preceded departure, so the detector lacked proof of arrival order at that instant. Once both actuals were available the state was MISSED. Lead times below are minutes.

| First signal | IST | Before departure | Before arrival |
| --- | --- | --- | --- |
| Watch | Never | — | — |
| At Risk | 01:55:00 | 466.05 | 570.58 |
| Naive | 01:55:00 | 466.05 | 570.58 |
| Schedule | Never | — | — |

<details><summary>Five-minute timeline in IST</summary>


| Time | Last Train 1 stop | ETA | Train 2 departure | P(miss) | State |
| --- | --- | --- | --- | --- | --- |
| 01:55:00 | MJ | 09:46:31 | 07:55:00 | 100.0% | AT_RISK |
| 02:00:00 | MJ | 09:46:31 | 07:55:00 | 100.0% | AT_RISK |
| 02:05:00 | MJ | 09:46:31 | 07:55:00 | 100.0% | AT_RISK |
| 02:10:00 | MJ | 09:46:31 | 07:55:00 | 100.0% | AT_RISK |
| 02:15:00 | BER | 09:48:38 | 07:55:00 | 100.0% | AT_RISK |
| 02:20:00 | BER | 09:49:02 | 07:55:00 | 100.0% | AT_RISK |
| 02:25:00 | BER | 09:49:02 | 07:55:00 | 100.0% | AT_RISK |
| 02:30:00 | BER | 09:49:02 | 07:55:00 | 100.0% | AT_RISK |
| 02:35:00 | BER | 09:49:02 | 07:55:00 | 100.0% | AT_RISK |
| 02:40:00 | BER | 09:49:02 | 07:55:00 | 100.0% | AT_RISK |
| 02:45:00 | BER | 09:49:02 | 07:55:00 | 100.0% | AT_RISK |
| 02:50:00 | BER | 09:49:02 | 07:55:00 | 100.0% | AT_RISK |
| 02:55:00 | BER | 09:49:02 | 07:55:00 | 100.0% | AT_RISK |
| 03:00:00 | BER | 09:49:02 | 07:55:00 | 100.0% | AT_RISK |
| 03:05:00 | BER | 09:49:02 | 07:55:00 | 100.0% | AT_RISK |
| 03:10:00 | AII | 09:41:33 | 07:55:00 | 100.0% | AT_RISK |
| 03:15:00 | AII | 09:41:33 | 07:55:00 | 100.0% | AT_RISK |
| 03:20:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 03:25:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 03:30:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 03:35:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 03:40:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 03:45:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 03:50:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 03:55:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 04:00:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 04:05:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 04:10:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 04:15:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 04:20:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 04:25:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 04:30:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 04:35:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 04:40:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 04:45:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 04:50:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 04:55:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 05:00:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 05:05:00 | AII | 09:44:10 | 07:55:00 | 100.0% | AT_RISK |
| 05:10:00 | JP | 09:30:21 | 07:55:00 | 100.0% | AT_RISK |
| 05:15:00 | JP | 09:30:21 | 07:55:00 | 100.0% | AT_RISK |
| 05:20:00 | JP | 09:31:31 | 07:55:00 | 100.0% | AT_RISK |
| 05:25:00 | JP | 09:31:31 | 07:55:00 | 100.0% | AT_RISK |
| 05:30:00 | JP | 09:31:31 | 07:55:00 | 100.0% | AT_RISK |
| 05:35:00 | JP | 09:31:31 | 07:55:00 | 100.0% | AT_RISK |
| 05:40:00 | JP | 09:31:31 | 07:55:00 | 100.0% | AT_RISK |
| 05:45:00 | JP | 09:31:31 | 07:55:00 | 100.0% | AT_RISK |
| 05:50:00 | JP | 09:31:31 | 07:55:00 | 100.0% | AT_RISK |
| 05:55:00 | JP | 09:31:31 | 07:55:00 | 100.0% | AT_RISK |
| 06:00:00 | JP | 09:31:31 | 07:55:00 | 100.0% | AT_RISK |
| 06:05:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 06:10:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 06:15:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 06:20:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 06:25:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 06:30:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 06:35:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 06:40:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 06:45:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 06:50:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 06:55:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 07:00:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 07:05:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 07:10:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 07:15:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 07:20:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 07:25:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 07:30:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 07:35:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 07:40:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 07:45:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 07:50:00 | JP | 09:31:31 | 07:55:36 | 100.0% | AT_RISK |
| 07:55:00 | JP | 09:31:31 | 07:55:36 | 100.0% | UNKNOWN |
| 08:00:00 | JP | 09:31:31 | 07:55:36 | — | UNKNOWN |
| 08:05:00 | JP | 09:31:31 | 07:55:36 | — | UNKNOWN |
| 08:10:00 | JP | 09:31:31 | 07:55:36 | — | UNKNOWN |
| 08:15:00 | JP | 09:31:31 | 07:55:36 | — | UNKNOWN |
| 08:20:00 | JP | 09:31:31 | 07:55:36 | — | UNKNOWN |
| 08:25:00 | JP | 09:31:31 | 07:55:36 | — | UNKNOWN |
| 08:30:00 | JP | 09:31:31 | 07:55:36 | — | UNKNOWN |
| 08:35:00 | JP | 09:31:31 | 07:55:36 | — | UNKNOWN |
| 08:40:00 | JP | 09:31:31 | 09:11:56 | 100.0% | AT_RISK |
| 08:45:00 | JP | 09:31:31 | 09:16:11 | 100.0% | AT_RISK |
| 08:50:00 | JP | 09:31:31 | 09:16:11 | 100.0% | UNKNOWN |
| 08:55:00 | JP | 09:31:31 | 09:16:11 | 100.0% | UNKNOWN |
| 09:00:00 | JP | 09:31:31 | 09:16:11 | 100.0% | UNKNOWN |
| 09:05:00 | JP | 09:31:31 | 09:16:11 | 100.0% | UNKNOWN |
| 09:10:00 | JP | 09:31:31 | 09:16:11 | 100.0% | UNKNOWN |
| 09:15:00 | JP | 09:31:31 | 09:16:11 | 100.0% | UNKNOWN |
| 09:20:00 | JP | 09:31:31 | 09:16:11 | — | UNKNOWN |
| 09:25:00 | JP | 09:31:31 | 09:16:11 | — | UNKNOWN |
| 09:30:00 | JP | 09:31:31 | 09:16:11 | — | UNKNOWN |
| 09:35:00 | JP | 09:31:31 | 09:39:09 | 96.7% | AT_RISK |
| 09:40:00 | JP | 09:31:31 | 09:39:09 | — | UNKNOWN |
| 09:41:03 | JP | 09:31:31 | 09:41:03 | — | UNKNOWN |

</details>

### 2025-12-15 · NDLS · PASS

The model first warned at 12:25:00, 4 h 5 min 38 s before the second train left and 245 minutes before its scheduled departure. Return to Low Risk after At Risk — no. At the actual departure the state was **UNKNOWN**. The last upstream report preceded departure, so the detector lacked proof of arrival order at that instant. Once both actuals were available the state was MISSED. Lead times below are minutes.

| First signal | IST | Before departure | Before arrival |
| --- | --- | --- | --- |
| Watch | Never | — | — |
| At Risk | 12:25:00 | 245.63 | 328.77 |
| Naive | 12:25:00 | 245.63 | 328.77 |
| Schedule | Never | — | — |

<details><summary>Five-minute timeline in IST</summary>


| Time | Last Train 1 stop | ETA | Train 2 departure | P(miss) | State |
| --- | --- | --- | --- | --- | --- |
| 10:30:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 10:35:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 10:40:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 10:45:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 10:50:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 10:55:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 11:00:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 11:05:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 11:10:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 11:15:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 11:20:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 11:25:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 11:30:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 11:35:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 11:40:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 11:45:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 11:50:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 11:55:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 12:00:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 12:05:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 12:10:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 12:15:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 12:20:00 | ETW | 15:35:10 | 16:30:00 | 0.0% | UNKNOWN |
| 12:25:00 | SKB | 17:16:33 | 16:30:00 | 100.0% | AT_RISK |
| 12:30:00 | SKB | 17:18:46 | 16:30:00 | 100.0% | AT_RISK |
| 12:35:00 | SKB | 17:18:46 | 16:30:00 | 100.0% | AT_RISK |
| 12:40:00 | SKB | 17:18:46 | 16:30:00 | 100.0% | AT_RISK |
| 12:45:00 | FZD | 17:18:27 | 16:30:00 | 100.0% | AT_RISK |
| 12:50:00 | FZD | 17:21:24 | 16:30:00 | 100.0% | AT_RISK |
| 12:55:00 | FZD | 17:21:24 | 16:30:00 | 100.0% | AT_RISK |
| 13:00:00 | TDL | 16:56:57 | 16:30:00 | 100.0% | AT_RISK |
| 13:05:00 | TDL | 16:56:57 | 16:30:00 | 100.0% | AT_RISK |
| 13:10:00 | TDL | 17:03:18 | 16:30:00 | 100.0% | AT_RISK |
| 13:15:00 | TDL | 17:03:18 | 16:30:00 | 100.0% | AT_RISK |
| 13:20:00 | TDL | 17:03:18 | 16:30:00 | 100.0% | AT_RISK |
| 13:25:00 | TDL | 17:03:18 | 16:30:00 | 100.0% | AT_RISK |
| 13:30:00 | TDL | 17:03:18 | 16:30:00 | 100.0% | AT_RISK |
| 13:35:00 | TDL | 17:03:18 | 16:30:00 | 100.0% | AT_RISK |
| 13:40:00 | TDL | 17:03:18 | 16:30:00 | 100.0% | AT_RISK |
| 13:45:00 | TDL | 17:03:18 | 16:30:00 | 100.0% | AT_RISK |
| 13:50:00 | TDL | 17:03:18 | 16:30:00 | 100.0% | AT_RISK |
| 13:55:00 | TDL | 17:03:18 | 16:30:00 | 100.0% | AT_RISK |
| 14:00:00 | TDL | 17:03:18 | 16:30:00 | 100.0% | AT_RISK |
| 14:05:00 | TDL | 17:03:18 | 16:30:00 | 100.0% | AT_RISK |
| 14:10:00 | TDL | 17:03:18 | 16:30:00 | 100.0% | AT_RISK |
| 14:15:00 | TDL | 17:03:18 | 16:30:00 | 100.0% | AT_RISK |
| 14:20:00 | TDL | 17:03:18 | 16:30:00 | 100.0% | AT_RISK |
| 14:25:00 | ALJN | 17:16:19 | 16:30:00 | 100.0% | AT_RISK |
| 14:30:00 | ALJN | 17:16:19 | 16:30:00 | 100.0% | AT_RISK |
| 14:35:00 | ALJN | 17:16:19 | 16:30:00 | 100.0% | AT_RISK |
| 14:40:00 | ALJN | 17:25:01 | 16:30:00 | 100.0% | AT_RISK |
| 14:45:00 | ALJN | 17:25:01 | 16:30:00 | 100.0% | AT_RISK |
| 14:50:00 | ALJN | 17:25:01 | 16:30:00 | 100.0% | AT_RISK |
| 14:55:00 | ALJN | 17:25:01 | 16:30:00 | 100.0% | AT_RISK |
| 15:00:00 | ALJN | 17:25:01 | 16:30:00 | 100.0% | AT_RISK |
| 15:05:00 | ALJN | 17:25:01 | 16:30:00 | 100.0% | AT_RISK |
| 15:10:00 | ALJN | 17:25:01 | 16:30:00 | 100.0% | AT_RISK |
| 15:15:00 | ALJN | 17:25:01 | 16:30:00 | 100.0% | AT_RISK |
| 15:20:00 | KRJ | 17:39:58 | 16:30:00 | 100.0% | AT_RISK |
| 15:25:00 | KRJ | 17:39:58 | 16:30:00 | 100.0% | AT_RISK |
| 15:30:00 | KRJ | 17:39:58 | 16:30:00 | 100.0% | AT_RISK |
| 15:35:00 | KRJ | 17:39:58 | 16:30:00 | 100.0% | AT_RISK |
| 15:40:00 | KRJ | 17:39:58 | 16:30:00 | 100.0% | AT_RISK |
| 15:45:00 | KRJ | 17:39:58 | 16:30:00 | 100.0% | AT_RISK |
| 15:50:00 | KRJ | 17:39:58 | 16:30:00 | 100.0% | AT_RISK |
| 15:55:00 | KRJ | 17:39:58 | 16:30:00 | 100.0% | AT_RISK |
| 16:00:00 | KRJ | 17:39:58 | 16:30:00 | 100.0% | AT_RISK |
| 16:05:00 | KRJ | 17:39:58 | 16:30:00 | 100.0% | AT_RISK |
| 16:10:00 | KRJ | 17:39:58 | 16:30:00 | 100.0% | AT_RISK |
| 16:15:00 | KRJ | 17:39:58 | 16:30:00 | 100.0% | AT_RISK |
| 16:20:00 | KRJ | 17:39:58 | 16:30:00 | 100.0% | AT_RISK |
| 16:25:00 | GZB | 17:09:03 | 16:30:00 | 100.0% | AT_RISK |
| 16:30:00 | GZB | 17:09:03 | 16:30:00 | — | UNKNOWN |
| 16:30:38 | GZB | 17:09:03 | 16:30:38 | — | UNKNOWN |

</details>

### 2025-12-29 · NDLS · EXCLUDED

The second train left 183.27 minutes before arrival. The origin delay fields disagree with both actual starts. The integrity rule excludes its timeline, first warning and verdict.

## 4 · Connections with positive time margins

**Not interpretable · 0 real misses here.** At Risk on 1/4, naive on 1/4. Peak state considers pre-departure ticks only. Duration holds each sampled state until the next tick, capped at departure. The table retains raw gaps for excluded dates. 0 positive gaps were under 20 minutes.

On January 9 at Agra, the warning lasted 95 minutes. Train 1 recovered 28.72 minutes from Achhnera and Train 2 departed 26.9 minutes late. The final gap was 50 minutes 31 seconds. Both the detector and the naive rule warned.

| Date | Station | Gap min | Peak risk | Peak state | At Risk min | Naive | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2025-01-09 | AGC | 50.52 | 100.0% | AT_RISK | 95.0 | Yes | FALSE ALARM |
| 2025-01-16 | AGC | 56.13 | — | — | — | — | EXCLUDED |
| 2025-01-23 | AGC | 77.73 | — | — | — | — | EXCLUDED |
| 2025-01-30 | AGC | 62.78 | — | — | — | — | EXCLUDED |
| 2025-02-05 | CNB | 133.83 | — | — | — | — | EXCLUDED |
| 2025-02-19 | CNB | 143.92 | — | — | — | — | EXCLUDED |
| 2025-03-03 | SBC | 65.83 | — | — | — | — | EXCLUDED |
| 2025-03-10 | SBC | 57.38 | 0.3% | LOW_RISK | 0 | No | PASS |
| 2025-03-15 | SBC | 62.45 | — | — | — | — | EXCLUDED |
| 2025-03-21 | SBC | 63.47 | 0.1% | LOW_RISK | 0 | No | PASS |
| 2025-03-29 | SBC | 51.47 | — | — | — | — | EXCLUDED |
| 2025-07-02 | RN | 92.92 | — | — | — | — | EXCLUDED |
| 2025-07-08 | RN | 77.0 | — | — | — | — | EXCLUDED |
| 2025-07-15 | RN | 113.33 | — | — | — | — | EXCLUDED |
| 2025-07-22 | RN | 109.78 | — | — | — | — | EXCLUDED |
| 2025-07-29 | RN | 120.38 | — | — | — | — | EXCLUDED |
| 2025-12-02 | NDLS | 75.0 | — | — | — | — | EXCLUDED |
| 2025-12-03 | NDLS | 58.77 | 8.0% | WATCH | 0 | No | WARN |

## 5 · Shifted departures

The 15 scheduled gaps are -40, -30, -20, -10, -5, 0, 5, 10, 15, 20, 25, 30, 40, 50, 60 minutes. Shift every event of Train 2 by the same offset. Keep each date together. The tables show overlapping views of the same journeys. Season and route are mixed. No tuning or fitting used these dates. CNB, RN and monsoon have zero eligible dates and zero usable real misses (**not interpretable**).

Each fixed walk uses a strict arrival plus transfer > departure label. Brier and calibration weight available five-minute forecasts equally, excluding ticks without an ETA or with an expired departure forecast. The naive comparison uses the same fixed walking time. Schedule-only stays silent under the requested cancellation-only rule. Fixed warnings use the 45% threshold. Alert denominators count scenarios once, including scenarios without a forecast. Lead is to actual shifted departure among correctly warned misses. Real misses count distinct original dates, never simulated misses or repeated ticks. Every result has fewer than ten real misses. Wilson 95% binomial intervals describe ticks. Within-journey dependence makes them too narrow for journey-level inference.

| Group | T | Real misses | Shift misses | Ticks | Brier | Naive | Schedule |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AGC | 6 | 1 · not interpretable | 20/30 | 2370 | 0.1633 | 0.1570 | 0.6793 |
| AGC | 13 | 1 · not interpretable | 21/30 | 2370 | 0.1679 | 0.1738 | 0.7114 |
| AGC | 20 | 1 · not interpretable | 22/30 | 2370 | 0.1643 | 0.1599 | 0.7435 |
| All | 6 | 2 · not interpretable | 60/90 | 6165 | 0.1268 | 0.1275 | 0.6805 |
| All | 13 | 2 · not interpretable | 65/90 | 6165 | 0.1191 | 0.1314 | 0.7309 |
| All | 20 | 2 · not interpretable | 70/90 | 6165 | 0.1057 | 0.1074 | 0.7820 |
| NDLS | 6 | 1 · not interpretable | 27/30 | 2160 | 0.0772 | 0.0935 | 0.9000 |
| NDLS | 13 | 1 · not interpretable | 28/30 | 2160 | 0.0568 | 0.0856 | 0.9333 |
| NDLS | 20 | 1 · not interpretable | 29/30 | 2160 | 0.0345 | 0.0481 | 0.9667 |
| SBC | 6 | 0 · not interpretable | 13/30 | 1635 | 0.1393 | 0.1297 | 0.3920 |
| SBC | 13 | 0 · not interpretable | 16/30 | 1635 | 0.1308 | 0.1303 | 0.4917 |
| SBC | 20 | 0 · not interpretable | 19/30 | 1635 | 0.1150 | 0.1095 | 0.5939 |
| spring | 6 | 0 · not interpretable | 13/30 | 1635 | 0.1393 | 0.1297 | 0.3920 |
| spring | 13 | 0 · not interpretable | 16/30 | 1635 | 0.1308 | 0.1303 | 0.4917 |
| spring | 20 | 0 · not interpretable | 19/30 | 1635 | 0.1150 | 0.1095 | 0.5939 |
| winter | 6 | 2 · not interpretable | 47/60 | 4530 | 0.1223 | 0.1267 | 0.7845 |
| winter | 13 | 2 · not interpretable | 49/60 | 4530 | 0.1149 | 0.1318 | 0.8172 |
| winter | 20 | 2 · not interpretable | 51/60 | 4530 | 0.1024 | 0.1066 | 0.8499 |


| Group | T | Rule | Real misses | False alarms | Missed warnings | Median lead (min) |
| --- | --- | --- | --- | --- | --- | --- |
| AGC | 6 | Fixed | 1 · not interpretable | 9/10 (90.0%) | 0/20 (0.0%) | 466.1 |
| AGC | 6 | Naive | 1 · not interpretable | 9/10 (90.0%) | 0/20 (0.0%) | 466.1 |
| AGC | 6 | Schedule | 1 · not interpretable | 0/10 (0.0%) | 20/20 (100.0%) | — |
| AGC | 13 | Fixed | 1 · not interpretable | 9/9 (100.0%) | 0/21 (0.0%) | 466.1 |
| AGC | 13 | Naive | 1 · not interpretable | 8/9 (88.9%) | 0/21 (0.0%) | 466.1 |
| AGC | 13 | Schedule | 1 · not interpretable | 0/9 (0.0%) | 21/21 (100.0%) | — |
| AGC | 20 | Fixed | 1 · not interpretable | 8/8 (100.0%) | 0/22 (0.0%) | 466.1 |
| AGC | 20 | Naive | 1 · not interpretable | 8/8 (100.0%) | 0/22 (0.0%) | 466.1 |
| AGC | 20 | Schedule | 1 · not interpretable | 0/8 (0.0%) | 22/22 (100.0%) | — |
| All | 6 | Fixed | 2 · not interpretable | 18/30 (60.0%) | 0/60 (0.0%) | 360.6 |
| All | 6 | Naive | 2 · not interpretable | 17/30 (56.7%) | 0/60 (0.0%) | 360.6 |
| All | 6 | Schedule | 2 · not interpretable | 0/30 (0.0%) | 60/60 (100.0%) | — |
| All | 13 | Fixed | 2 · not interpretable | 18/25 (72.0%) | 0/65 (0.0%) | 360.6 |
| All | 13 | Naive | 2 · not interpretable | 15/25 (60.0%) | 0/65 (0.0%) | 360.6 |
| All | 13 | Schedule | 2 · not interpretable | 0/25 (0.0%) | 65/65 (100.0%) | — |
| All | 20 | Fixed | 2 · not interpretable | 14/20 (70.0%) | 0/70 (0.0%) | 360.6 |
| All | 20 | Naive | 2 · not interpretable | 13/20 (65.0%) | 0/70 (0.0%) | 360.6 |
| All | 20 | Schedule | 2 · not interpretable | 0/20 (0.0%) | 70/70 (100.0%) | — |
| NDLS | 6 | Fixed | 1 · not interpretable | 3/3 (100.0%) | 0/27 (0.0%) | 360.4 |
| NDLS | 6 | Naive | 1 · not interpretable | 3/3 (100.0%) | 0/27 (0.0%) | 360.4 |
| NDLS | 6 | Schedule | 1 · not interpretable | 0/3 (0.0%) | 27/27 (100.0%) | — |
| NDLS | 13 | Fixed | 1 · not interpretable | 2/2 (100.0%) | 0/28 (0.0%) | 360.5 |
| NDLS | 13 | Naive | 1 · not interpretable | 2/2 (100.0%) | 0/28 (0.0%) | 360.4 |
| NDLS | 13 | Schedule | 1 · not interpretable | 0/2 (0.0%) | 28/28 (100.0%) | — |
| NDLS | 20 | Fixed | 1 · not interpretable | 1/1 (100.0%) | 0/29 (0.0%) | 360.6 |
| NDLS | 20 | Naive | 1 · not interpretable | 1/1 (100.0%) | 0/29 (0.0%) | 360.6 |
| NDLS | 20 | Schedule | 1 · not interpretable | 0/1 (0.0%) | 29/29 (100.0%) | — |
| SBC | 6 | Fixed | 0 · not interpretable | 6/17 (35.3%) | 0/13 (0.0%) | 250.1 |
| SBC | 6 | Naive | 0 · not interpretable | 5/17 (29.4%) | 0/13 (0.0%) | 250.1 |
| SBC | 6 | Schedule | 0 · not interpretable | 0/17 (0.0%) | 13/13 (100.0%) | — |
| SBC | 13 | Fixed | 0 · not interpretable | 7/14 (50.0%) | 0/16 (0.0%) | 257.5 |
| SBC | 13 | Naive | 0 · not interpretable | 5/14 (35.7%) | 0/16 (0.0%) | 257.5 |
| SBC | 13 | Schedule | 0 · not interpretable | 0/14 (0.0%) | 16/16 (100.0%) | — |
| SBC | 20 | Fixed | 0 · not interpretable | 5/11 (45.5%) | 0/19 (0.0%) | 260.1 |
| SBC | 20 | Naive | 0 · not interpretable | 4/11 (36.4%) | 0/19 (0.0%) | 260.1 |
| SBC | 20 | Schedule | 0 · not interpretable | 0/11 (0.0%) | 19/19 (100.0%) | — |
| spring | 6 | Fixed | 0 · not interpretable | 6/17 (35.3%) | 0/13 (0.0%) | 250.1 |
| spring | 6 | Naive | 0 · not interpretable | 5/17 (29.4%) | 0/13 (0.0%) | 250.1 |
| spring | 6 | Schedule | 0 · not interpretable | 0/17 (0.0%) | 13/13 (100.0%) | — |
| spring | 13 | Fixed | 0 · not interpretable | 7/14 (50.0%) | 0/16 (0.0%) | 257.5 |
| spring | 13 | Naive | 0 · not interpretable | 5/14 (35.7%) | 0/16 (0.0%) | 257.5 |
| spring | 13 | Schedule | 0 · not interpretable | 0/14 (0.0%) | 16/16 (100.0%) | — |
| spring | 20 | Fixed | 0 · not interpretable | 5/11 (45.5%) | 0/19 (0.0%) | 260.1 |
| spring | 20 | Naive | 0 · not interpretable | 4/11 (36.4%) | 0/19 (0.0%) | 260.1 |
| spring | 20 | Schedule | 0 · not interpretable | 0/11 (0.0%) | 19/19 (100.0%) | — |
| winter | 6 | Fixed | 2 · not interpretable | 12/13 (92.3%) | 0/47 (0.0%) | 360.6 |
| winter | 6 | Naive | 2 · not interpretable | 12/13 (92.3%) | 0/47 (0.0%) | 360.6 |
| winter | 6 | Schedule | 2 · not interpretable | 0/13 (0.0%) | 47/47 (100.0%) | — |
| winter | 13 | Fixed | 2 · not interpretable | 11/11 (100.0%) | 0/49 (0.0%) | 360.6 |
| winter | 13 | Naive | 2 · not interpretable | 10/11 (90.9%) | 0/49 (0.0%) | 360.6 |
| winter | 13 | Schedule | 2 · not interpretable | 0/11 (0.0%) | 49/49 (100.0%) | — |
| winter | 20 | Fixed | 2 · not interpretable | 9/9 (100.0%) | 0/51 (0.0%) | 360.6 |
| winter | 20 | Naive | 2 · not interpretable | 9/9 (100.0%) | 0/51 (0.0%) | 360.6 |
| winter | 20 | Schedule | 2 · not interpretable | 0/9 (0.0%) | 51/51 (100.0%) | — |

<details><summary>Calibration by group and transfer time, including empty bins</summary>


| Group | T | Bin % | Real misses in bin | Ticks | Miss ticks | Mean risk | Observed [95% CI] |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AGC | 6 | 0–10 | 1 · not interpretable | 204 | 1 | 1.5% | 0.5% [0.1%, 2.7%] |
| AGC | 6 | 10–20 | 1 · not interpretable | 44 | 1 | 11.8% | 2.3% [0.4%, 11.8%] |
| AGC | 6 | 20–30 | 0 · not interpretable | 30 | 0 | 23.9% | 0.0% [0.0%, 11.4%] |
| AGC | 6 | 30–40 | 0 · not interpretable | 53 | 0 | 38.5% | 0.0% [0.0%, 6.8%] |
| AGC | 6 | 40–50 | 0 · not interpretable | 4 | 0 | 44.4% | 0.0% [0.0%, 49.0%] |
| AGC | 6 | 50–60 | 1 · not interpretable | 8 | 1 | 51.8% | 12.5% [2.2%, 47.1%] |
| AGC | 6 | 60–70 | 0 · not interpretable | 51 | 0 | 65.1% | 0.0% [0.0%, 7.0%] |
| AGC | 6 | 70–80 | 1 · not interpretable | 20 | 7 | 77.1% | 35.0% [18.1%, 56.7%] |
| AGC | 6 | 80–90 | 0 · not interpretable | 23 | 0 | 89.1% | 0.0% [0.0%, 14.3%] |
| AGC | 6 | 90–100 | 1 · not interpretable | 1933 | 1600 | 99.8% | 82.8% [81.0%, 84.4%] |
| AGC | 13 | 0–10 | 0 · not interpretable | 158 | 0 | 1.8% | 0.0% [0.0%, 2.4%] |
| AGC | 13 | 10–20 | 1 · not interpretable | 23 | 1 | 12.6% | 4.3% [0.8%, 21.0%] |
| AGC | 13 | 20–30 | 0 · not interpretable | 50 | 0 | 28.0% | 0.0% [0.0%, 7.1%] |
| AGC | 13 | 30–40 | 0 · not interpretable | 11 | 0 | 36.7% | 0.0% [0.0%, 25.9%] |
| AGC | 13 | 40–50 | 1 · not interpretable | 18 | 1 | 45.6% | 5.6% [1.0%, 25.8%] |
| AGC | 13 | 50–60 | 0 · not interpretable | 13 | 0 | 56.6% | 0.0% [0.0%, 22.8%] |
| AGC | 13 | 60–70 | 0 · not interpretable | 3 | 0 | 68.5% | 0.0% [0.0%, 56.1%] |
| AGC | 13 | 70–80 | 0 · not interpretable | 50 | 0 | 77.5% | 0.0% [0.0%, 7.1%] |
| AGC | 13 | 80–90 | 0 · not interpretable | 4 | 0 | 84.6% | 0.0% [0.0%, 49.0%] |
| AGC | 13 | 90–100 | 1 · not interpretable | 2040 | 1684 | 99.8% | 82.5% [80.8%, 84.1%] |
| AGC | 20 | 0–10 | 0 · not interpretable | 116 | 0 | 2.1% | 0.0% [0.0%, 3.2%] |
| AGC | 20 | 10–20 | 0 · not interpretable | 34 | 0 | 19.2% | 0.0% [0.0%, 10.2%] |
| AGC | 20 | 20–30 | 0 · not interpretable | 11 | 0 | 26.3% | 0.0% [0.0%, 25.9%] |
| AGC | 20 | 30–40 | 1 · not interpretable | 16 | 1 | 34.2% | 6.2% [1.1%, 28.3%] |
| AGC | 20 | 40–50 | 0 · not interpretable | 2 | 0 | 49.3% | 0.0% [0.0%, 65.8%] |
| AGC | 20 | 50–60 | 0 · not interpretable | 48 | 0 | 58.3% | 0.0% [0.0%, 7.4%] |
| AGC | 20 | 60–70 | 0 · not interpretable | 4 | 0 | 68.1% | 0.0% [0.0%, 49.0%] |
| AGC | 20 | 70–80 | 0 · not interpretable | 7 | 0 | 77.3% | 0.0% [0.0%, 35.4%] |
| AGC | 20 | 80–90 | 1 · not interpretable | 18 | 1 | 85.9% | 5.6% [1.0%, 25.8%] |
| AGC | 20 | 90–100 | 1 · not interpretable | 2114 | 1760 | 99.9% | 83.3% [81.6%, 84.8%] |
| All | 6 | 0–10 | 2 · not interpretable | 728 | 28 | 1.3% | 3.8% [2.7%, 5.5%] |
| All | 6 | 10–20 | 2 · not interpretable | 141 | 17 | 13.6% | 12.1% [7.7%, 18.5%] |
| All | 6 | 20–30 | 1 · not interpretable | 146 | 26 | 24.9% | 17.8% [12.5%, 24.8%] |
| All | 6 | 30–40 | 1 · not interpretable | 108 | 13 | 36.4% | 12.0% [7.2%, 19.5%] |
| All | 6 | 40–50 | 1 · not interpretable | 113 | 1 | 43.1% | 0.9% [0.2%, 4.8%] |
| All | 6 | 50–60 | 2 · not interpretable | 31 | 15 | 55.8% | 48.4% [32.0%, 65.2%] |
| All | 6 | 60–70 | 0 · not interpretable | 99 | 0 | 65.8% | 0.0% [0.0%, 3.7%] |
| All | 6 | 70–80 | 2 · not interpretable | 104 | 33 | 74.5% | 31.7% [23.6%, 41.2%] |
| All | 6 | 80–90 | 1 · not interpretable | 60 | 13 | 85.4% | 21.7% [13.1%, 33.6%] |
| All | 6 | 90–100 | 2 · not interpretable | 4635 | 4049 | 99.7% | 87.4% [86.4%, 88.3%] |
| All | 13 | 0–10 | 0 · not interpretable | 580 | 1 | 1.7% | 0.2% [0.0%, 1.0%] |
| All | 13 | 10–20 | 2 · not interpretable | 97 | 40 | 15.1% | 41.2% [32.0%, 51.2%] |
| All | 13 | 20–30 | 0 · not interpretable | 73 | 1 | 25.9% | 1.4% [0.2%, 7.4%] |
| All | 13 | 30–40 | 0 · not interpretable | 84 | 0 | 33.6% | 0.0% [0.0%, 4.4%] |
| All | 13 | 40–50 | 2 · not interpretable | 95 | 17 | 46.4% | 17.9% [11.5%, 26.8%] |
| All | 13 | 50–60 | 1 · not interpretable | 76 | 26 | 55.0% | 34.2% [24.5%, 45.4%] |
| All | 13 | 60–70 | 1 · not interpretable | 27 | 1 | 64.0% | 3.7% [0.7%, 18.3%] |
| All | 13 | 70–80 | 0 · not interpretable | 115 | 12 | 77.3% | 10.4% [6.1%, 17.4%] |
| All | 13 | 80–90 | 1 · not interpretable | 79 | 1 | 84.4% | 1.3% [0.2%, 6.8%] |
| All | 13 | 90–100 | 2 · not interpretable | 4939 | 4407 | 99.8% | 89.2% [88.3%, 90.1%] |
| All | 20 | 0–10 | 0 · not interpretable | 453 | 14 | 2.3% | 3.1% [1.8%, 5.1%] |
| All | 20 | 10–20 | 0 · not interpretable | 36 | 1 | 18.9% | 2.8% [0.5%, 14.2%] |
| All | 20 | 20–30 | 0 · not interpretable | 83 | 0 | 23.6% | 0.0% [0.0%, 4.4%] |
| All | 20 | 30–40 | 1 · not interpretable | 63 | 14 | 34.7% | 22.2% [13.7%, 33.9%] |
| All | 20 | 40–50 | 1 · not interpretable | 51 | 26 | 44.2% | 51.0% [37.7%, 64.1%] |
| All | 20 | 50–60 | 0 · not interpretable | 49 | 1 | 58.1% | 2.0% [0.4%, 10.7%] |
| All | 20 | 60–70 | 0 · not interpretable | 58 | 0 | 65.4% | 0.0% [0.0%, 6.2%] |
| All | 20 | 70–80 | 0 · not interpretable | 26 | 0 | 76.1% | 0.0% [0.0%, 12.9%] |
| All | 20 | 80–90 | 2 · not interpretable | 95 | 17 | 86.5% | 17.9% [11.5%, 26.8%] |
| All | 20 | 90–100 | 2 · not interpretable | 5251 | 4748 | 99.8% | 90.4% [89.6%, 91.2%] |
| NDLS | 6 | 0–10 | 1 · not interpretable | 82 | 27 | 2.8% | 32.9% [23.7%, 43.7%] |
| NDLS | 6 | 10–20 | 1 · not interpretable | 24 | 16 | 18.7% | 66.7% [46.7%, 82.0%] |
| NDLS | 6 | 20–30 | 1 · not interpretable | 27 | 26 | 28.2% | 96.3% [81.7%, 99.3%] |
| NDLS | 6 | 30–40 | 1 · not interpretable | 37 | 13 | 36.2% | 35.1% [21.8%, 51.2%] |
| NDLS | 6 | 40–50 | 1 · not interpretable | 2 | 1 | 45.5% | 50.0% [9.5%, 90.5%] |
| NDLS | 6 | 50–60 | 1 · not interpretable | 23 | 14 | 57.2% | 60.9% [40.8%, 77.8%] |
| NDLS | 6 | 60–70 | 0 · not interpretable | 13 | 0 | 64.4% | 0.0% [0.0%, 22.8%] |
| NDLS | 6 | 70–80 | 1 · not interpretable | 30 | 26 | 77.7% | 86.7% [70.3%, 94.7%] |
| NDLS | 6 | 80–90 | 1 · not interpretable | 19 | 13 | 84.8% | 68.4% [46.0%, 84.6%] |
| NDLS | 6 | 90–100 | 1 · not interpretable | 1903 | 1808 | 99.9% | 95.0% [93.9%, 95.9%] |
| NDLS | 13 | 0–10 | 0 · not interpretable | 37 | 1 | 0.7% | 2.7% [0.5%, 13.8%] |
| NDLS | 13 | 10–20 | 1 · not interpretable | 39 | 39 | 16.7% | 100.0% [91.0%, 100.0%] |
| NDLS | 13 | 20–30 | 0 · not interpretable | 5 | 1 | 21.9% | 20.0% [3.6%, 62.4%] |
| NDLS | 13 | 30–40 | 0 · not interpretable | 0 | 0 | — | — |
| NDLS | 13 | 40–50 | 1 · not interpretable | 24 | 16 | 42.2% | 66.7% [46.7%, 82.0%] |
| NDLS | 13 | 50–60 | 1 · not interpretable | 27 | 26 | 58.3% | 96.3% [81.7%, 99.3%] |
| NDLS | 13 | 60–70 | 1 · not interpretable | 6 | 1 | 63.8% | 16.7% [3.0%, 56.4%] |
| NDLS | 13 | 70–80 | 0 · not interpretable | 31 | 12 | 74.9% | 38.7% [23.7%, 56.2%] |
| NDLS | 13 | 80–90 | 1 · not interpretable | 2 | 1 | 85.8% | 50.0% [9.5%, 90.5%] |
| NDLS | 13 | 90–100 | 1 · not interpretable | 1989 | 1919 | 99.8% | 96.5% [95.6%, 97.2%] |
| NDLS | 20 | 0–10 | 0 · not interpretable | 33 | 14 | 3.1% | 42.4% [27.2%, 59.2%] |
| NDLS | 20 | 10–20 | 0 · not interpretable | 1 | 1 | 16.6% | 100.0% [20.7%, 100.0%] |
| NDLS | 20 | 20–30 | 0 · not interpretable | 0 | 0 | — | — |
| NDLS | 20 | 30–40 | 0 · not interpretable | 13 | 13 | 31.1% | 100.0% [77.2%, 100.0%] |
| NDLS | 20 | 40–50 | 1 · not interpretable | 30 | 26 | 43.2% | 86.7% [70.3%, 94.7%] |
| NDLS | 20 | 50–60 | 0 · not interpretable | 1 | 1 | 51.2% | 100.0% [20.7%, 100.0%] |
| NDLS | 20 | 60–70 | 0 · not interpretable | 0 | 0 | — | — |
| NDLS | 20 | 70–80 | 0 · not interpretable | 0 | 0 | — | — |
| NDLS | 20 | 80–90 | 1 · not interpretable | 24 | 16 | 82.0% | 66.7% [46.7%, 82.0%] |
| NDLS | 20 | 90–100 | 1 · not interpretable | 2058 | 2017 | 99.9% | 98.0% [97.3%, 98.5%] |
| SBC | 6 | 0–10 | 0 · not interpretable | 442 | 0 | 0.9% | 0.0% [0.0%, 0.9%] |
| SBC | 6 | 10–20 | 0 · not interpretable | 73 | 0 | 13.1% | 0.0% [0.0%, 5.0%] |
| SBC | 6 | 20–30 | 0 · not interpretable | 89 | 0 | 24.2% | 0.0% [0.0%, 4.1%] |
| SBC | 6 | 30–40 | 0 · not interpretable | 18 | 0 | 30.6% | 0.0% [0.0%, 17.6%] |
| SBC | 6 | 40–50 | 0 · not interpretable | 107 | 0 | 43.0% | 0.0% [0.0%, 3.5%] |
| SBC | 6 | 50–60 | 0 · not interpretable | 0 | 0 | — | — |
| SBC | 6 | 60–70 | 0 · not interpretable | 35 | 0 | 67.4% | 0.0% [0.0%, 9.9%] |
| SBC | 6 | 70–80 | 0 · not interpretable | 54 | 0 | 71.8% | 0.0% [0.0%, 6.6%] |
| SBC | 6 | 80–90 | 0 · not interpretable | 18 | 0 | 81.3% | 0.0% [0.0%, 17.6%] |
| SBC | 6 | 90–100 | 0 · not interpretable | 799 | 641 | 99.0% | 80.2% [77.3%, 82.8%] |
| SBC | 13 | 0–10 | 0 · not interpretable | 385 | 0 | 1.8% | 0.0% [0.0%, 1.0%] |
| SBC | 13 | 10–20 | 0 · not interpretable | 35 | 0 | 15.0% | 0.0% [0.0%, 9.9%] |
| SBC | 13 | 20–30 | 0 · not interpretable | 18 | 0 | 21.1% | 0.0% [0.0%, 17.6%] |
| SBC | 13 | 30–40 | 0 · not interpretable | 73 | 0 | 33.1% | 0.0% [0.0%, 5.0%] |
| SBC | 13 | 40–50 | 0 · not interpretable | 53 | 0 | 48.5% | 0.0% [0.0%, 6.8%] |
| SBC | 13 | 50–60 | 0 · not interpretable | 36 | 0 | 51.9% | 0.0% [0.0%, 9.6%] |
| SBC | 13 | 60–70 | 0 · not interpretable | 18 | 0 | 63.3% | 0.0% [0.0%, 17.6%] |
| SBC | 13 | 70–80 | 0 · not interpretable | 34 | 0 | 79.2% | 0.0% [0.0%, 10.2%] |
| SBC | 13 | 80–90 | 0 · not interpretable | 73 | 0 | 84.4% | 0.0% [0.0%, 5.0%] |
| SBC | 13 | 90–100 | 0 · not interpretable | 910 | 804 | 99.6% | 88.4% [86.1%, 90.3%] |
| SBC | 20 | 0–10 | 0 · not interpretable | 304 | 0 | 2.2% | 0.0% [0.0%, 1.2%] |
| SBC | 20 | 10–20 | 0 · not interpretable | 1 | 0 | 11.8% | 0.0% [0.0%, 79.3%] |
| SBC | 20 | 20–30 | 0 · not interpretable | 72 | 0 | 23.2% | 0.0% [0.0%, 5.1%] |
| SBC | 20 | 30–40 | 0 · not interpretable | 34 | 0 | 36.3% | 0.0% [0.0%, 10.2%] |
| SBC | 20 | 40–50 | 0 · not interpretable | 19 | 0 | 45.3% | 0.0% [0.0%, 16.8%] |
| SBC | 20 | 50–60 | 0 · not interpretable | 0 | 0 | — | — |
| SBC | 20 | 60–70 | 0 · not interpretable | 54 | 0 | 65.2% | 0.0% [0.0%, 6.6%] |
| SBC | 20 | 70–80 | 0 · not interpretable | 19 | 0 | 75.7% | 0.0% [0.0%, 16.8%] |
| SBC | 20 | 80–90 | 0 · not interpretable | 53 | 0 | 88.7% | 0.0% [0.0%, 6.8%] |
| SBC | 20 | 90–100 | 0 · not interpretable | 1079 | 971 | 99.5% | 90.0% [88.1%, 91.6%] |
| spring | 6 | 0–10 | 0 · not interpretable | 442 | 0 | 0.9% | 0.0% [0.0%, 0.9%] |
| spring | 6 | 10–20 | 0 · not interpretable | 73 | 0 | 13.1% | 0.0% [0.0%, 5.0%] |
| spring | 6 | 20–30 | 0 · not interpretable | 89 | 0 | 24.2% | 0.0% [0.0%, 4.1%] |
| spring | 6 | 30–40 | 0 · not interpretable | 18 | 0 | 30.6% | 0.0% [0.0%, 17.6%] |
| spring | 6 | 40–50 | 0 · not interpretable | 107 | 0 | 43.0% | 0.0% [0.0%, 3.5%] |
| spring | 6 | 50–60 | 0 · not interpretable | 0 | 0 | — | — |
| spring | 6 | 60–70 | 0 · not interpretable | 35 | 0 | 67.4% | 0.0% [0.0%, 9.9%] |
| spring | 6 | 70–80 | 0 · not interpretable | 54 | 0 | 71.8% | 0.0% [0.0%, 6.6%] |
| spring | 6 | 80–90 | 0 · not interpretable | 18 | 0 | 81.3% | 0.0% [0.0%, 17.6%] |
| spring | 6 | 90–100 | 0 · not interpretable | 799 | 641 | 99.0% | 80.2% [77.3%, 82.8%] |
| spring | 13 | 0–10 | 0 · not interpretable | 385 | 0 | 1.8% | 0.0% [0.0%, 1.0%] |
| spring | 13 | 10–20 | 0 · not interpretable | 35 | 0 | 15.0% | 0.0% [0.0%, 9.9%] |
| spring | 13 | 20–30 | 0 · not interpretable | 18 | 0 | 21.1% | 0.0% [0.0%, 17.6%] |
| spring | 13 | 30–40 | 0 · not interpretable | 73 | 0 | 33.1% | 0.0% [0.0%, 5.0%] |
| spring | 13 | 40–50 | 0 · not interpretable | 53 | 0 | 48.5% | 0.0% [0.0%, 6.8%] |
| spring | 13 | 50–60 | 0 · not interpretable | 36 | 0 | 51.9% | 0.0% [0.0%, 9.6%] |
| spring | 13 | 60–70 | 0 · not interpretable | 18 | 0 | 63.3% | 0.0% [0.0%, 17.6%] |
| spring | 13 | 70–80 | 0 · not interpretable | 34 | 0 | 79.2% | 0.0% [0.0%, 10.2%] |
| spring | 13 | 80–90 | 0 · not interpretable | 73 | 0 | 84.4% | 0.0% [0.0%, 5.0%] |
| spring | 13 | 90–100 | 0 · not interpretable | 910 | 804 | 99.6% | 88.4% [86.1%, 90.3%] |
| spring | 20 | 0–10 | 0 · not interpretable | 304 | 0 | 2.2% | 0.0% [0.0%, 1.2%] |
| spring | 20 | 10–20 | 0 · not interpretable | 1 | 0 | 11.8% | 0.0% [0.0%, 79.3%] |
| spring | 20 | 20–30 | 0 · not interpretable | 72 | 0 | 23.2% | 0.0% [0.0%, 5.1%] |
| spring | 20 | 30–40 | 0 · not interpretable | 34 | 0 | 36.3% | 0.0% [0.0%, 10.2%] |
| spring | 20 | 40–50 | 0 · not interpretable | 19 | 0 | 45.3% | 0.0% [0.0%, 16.8%] |
| spring | 20 | 50–60 | 0 · not interpretable | 0 | 0 | — | — |
| spring | 20 | 60–70 | 0 · not interpretable | 54 | 0 | 65.2% | 0.0% [0.0%, 6.6%] |
| spring | 20 | 70–80 | 0 · not interpretable | 19 | 0 | 75.7% | 0.0% [0.0%, 16.8%] |
| spring | 20 | 80–90 | 0 · not interpretable | 53 | 0 | 88.7% | 0.0% [0.0%, 6.8%] |
| spring | 20 | 90–100 | 0 · not interpretable | 1079 | 971 | 99.5% | 90.0% [88.1%, 91.6%] |
| winter | 6 | 0–10 | 2 · not interpretable | 286 | 28 | 1.9% | 9.8% [6.9%, 13.8%] |
| winter | 6 | 10–20 | 2 · not interpretable | 68 | 17 | 14.3% | 25.0% [16.2%, 36.4%] |
| winter | 6 | 20–30 | 1 · not interpretable | 57 | 26 | 26.0% | 45.6% [33.4%, 58.4%] |
| winter | 6 | 30–40 | 1 · not interpretable | 90 | 13 | 37.6% | 14.4% [8.6%, 23.2%] |
| winter | 6 | 40–50 | 1 · not interpretable | 6 | 1 | 44.8% | 16.7% [3.0%, 56.4%] |
| winter | 6 | 50–60 | 2 · not interpretable | 31 | 15 | 55.8% | 48.4% [32.0%, 65.2%] |
| winter | 6 | 60–70 | 0 · not interpretable | 64 | 0 | 65.0% | 0.0% [0.0%, 5.7%] |
| winter | 6 | 70–80 | 2 · not interpretable | 50 | 33 | 77.4% | 66.0% [52.2%, 77.6%] |
| winter | 6 | 80–90 | 1 · not interpretable | 42 | 13 | 87.2% | 31.0% [19.1%, 46.0%] |
| winter | 6 | 90–100 | 2 · not interpretable | 3836 | 3408 | 99.8% | 88.8% [87.8%, 89.8%] |
| winter | 13 | 0–10 | 0 · not interpretable | 195 | 1 | 1.6% | 0.5% [0.1%, 2.8%] |
| winter | 13 | 10–20 | 2 · not interpretable | 62 | 40 | 15.2% | 64.5% [52.1%, 75.3%] |
| winter | 13 | 20–30 | 0 · not interpretable | 55 | 1 | 27.4% | 1.8% [0.3%, 9.6%] |
| winter | 13 | 30–40 | 0 · not interpretable | 11 | 0 | 36.7% | 0.0% [0.0%, 25.9%] |
| winter | 13 | 40–50 | 2 · not interpretable | 42 | 17 | 43.7% | 40.5% [27.0%, 55.5%] |
| winter | 13 | 50–60 | 1 · not interpretable | 40 | 26 | 57.7% | 65.0% [49.5%, 77.9%] |
| winter | 13 | 60–70 | 1 · not interpretable | 9 | 1 | 65.4% | 11.1% [2.0%, 43.5%] |
| winter | 13 | 70–80 | 0 · not interpretable | 81 | 12 | 76.5% | 14.8% [8.7%, 24.1%] |
| winter | 13 | 80–90 | 1 · not interpretable | 6 | 1 | 85.0% | 16.7% [3.0%, 56.4%] |
| winter | 13 | 90–100 | 2 · not interpretable | 4029 | 3603 | 99.8% | 89.4% [88.4%, 90.3%] |
| winter | 20 | 0–10 | 0 · not interpretable | 149 | 14 | 2.3% | 9.4% [5.7%, 15.2%] |
| winter | 20 | 10–20 | 0 · not interpretable | 35 | 1 | 19.1% | 2.9% [0.5%, 14.5%] |
| winter | 20 | 20–30 | 0 · not interpretable | 11 | 0 | 26.3% | 0.0% [0.0%, 25.9%] |
| winter | 20 | 30–40 | 1 · not interpretable | 29 | 14 | 32.8% | 48.3% [31.4%, 65.6%] |
| winter | 20 | 40–50 | 1 · not interpretable | 32 | 26 | 43.6% | 81.2% [64.7%, 91.1%] |
| winter | 20 | 50–60 | 0 · not interpretable | 49 | 1 | 58.1% | 2.0% [0.4%, 10.7%] |
| winter | 20 | 60–70 | 0 · not interpretable | 4 | 0 | 68.1% | 0.0% [0.0%, 49.0%] |
| winter | 20 | 70–80 | 0 · not interpretable | 7 | 0 | 77.3% | 0.0% [0.0%, 35.4%] |
| winter | 20 | 80–90 | 2 · not interpretable | 42 | 17 | 83.7% | 40.5% [27.0%, 55.5%] |
| winter | 20 | 90–100 | 2 · not interpretable | 4172 | 3777 | 99.9% | 90.5% [89.6%, 91.4%] |

</details>

## 6 · Arrival calibration and end-of-route slack

All original dates enter this diagnostic as requested. The final row shows the integrity-screened subset. For each pre-arrival forecast inside the real replay window, I evaluated the conditional arrival CDF at the realized arrival. Each tail should contain 10%. The Wilson intervals use ticks, which share evidence within dates. The full sample includes conflicting origins. Interpret these as descriptive checks only.

Extra minutes equal arrival delay minus delay at the last observed upstream stopping departure. A negative value indicates recovery. The last column counts recoveries of at least 27 minutes, comparable to the December 2026 Agra example. These realized times alone cannot identify timetable padding or a weather effect.

AGC recovered at least 27 minutes on 4/5 runs. 2025-01-02 from AH (-39.0 min), 2025-01-09 from AH (-28.72 min), 2025-01-23 from AH (-46.22 min), 2025-01-30 from AH (-34.13 min).
NDLS recovered at least 27 minutes on 1/4 runs. 2025-12-02 from KRJ (-32.97 min).

The December 2 recovery at New Delhi came from a longer stretch starting at KRJ. Its origin data failed the integrity check. The three through routes showed zero recoveries of this size in the original sample.

| Group | Dates | Ticks | Below P10 [95%] | Above P90 [95%] | Median extra min | ≤ −27 min |
| --- | --- | --- | --- | --- | --- | --- |
| All dates | 21 | 1312 | 46.1% [43.4%, 48.8%] | 23.6% [21.4%, 26.0%] | -9.63 | 5/21 |
| AGC | 5 | 368 | 36.7% [31.9%, 41.7%] | 40.2% [35.3%, 45.3%] | -34.13 | 4/5 |
| CNB | 2 | 101 | 96.0% [90.3%, 98.4%] | 0.0% [0.0%, 3.7%] | -9.94 | 0/2 |
| NDLS | 4 | 272 | 39.3% [33.7%, 45.3%] | 55.9% [49.9%, 61.7%] | 22.9 | 1/4 |
| RN | 5 | 302 | 24.2% [19.7%, 29.3%] | 3.3% [1.8%, 6.0%] | 6.0 | 0/5 |
| SBC | 5 | 269 | 71.7% [66.1%, 76.8%] | 0.0% [0.0%, 1.4%] | -10.72 | 0/5 |
| passes through | 12 | 672 | 54.0% [50.2%, 57.8%] | 1.5% [0.8%, 2.7%] | -8.66 | 0/12 |
| terminates | 9 | 640 | 37.8% [34.1%, 41.6%] | 46.9% [43.0%, 50.7%] | -28.72 | 5/9 |
| Passed integrity | 6 | 405 | 38.0% [33.4%, 42.8%] | 42.0% [37.3%, 46.8%] | -9.27 | 2/6 |


| Date | Station | Last departure | Extra min | Ticks | Below | Above |
| --- | --- | --- | --- | --- | --- | --- |
| 2025-01-02 | AGC | AH | -39.0 | 95 | 0 | 95 |
| 2025-01-09 | AGC | AH | -28.72 | 68 | 19 | 0 |
| 2025-01-16 | AGC | AH | -25.9 | 67 | 50 | 0 |
| 2025-01-23 | AGC | AH | -46.22 | 63 | 56 | 0 |
| 2025-01-30 | AGC | AH | -34.13 | 75 | 10 | 53 |
| 2025-02-05 | CNB | PHD | -10.38 | 50 | 48 | 0 |
| 2025-02-19 | CNB | PHD | -9.5 | 51 | 49 | 0 |
| 2025-03-03 | SBC | KPD | -12.45 | 54 | 35 | 0 |
| 2025-03-10 | SBC | KPD | -10.72 | 53 | 53 | 0 |
| 2025-03-15 | SBC | KPD | -9.63 | 53 | 35 | 0 |
| 2025-03-21 | SBC | KPD | -7.82 | 54 | 35 | 0 |
| 2025-03-29 | SBC | KPD | -10.8 | 55 | 35 | 0 |
| 2025-07-02 | RN | CHI | -3.2 | 63 | 0 | 2 |
| 2025-07-08 | RN | CHI | 9.8 | 58 | 37 | 3 |
| 2025-07-15 | RN | CHI | 6.0 | 60 | 0 | 0 |
| 2025-07-22 | RN | CHI | 0.15 | 63 | 0 | 0 |
| 2025-07-29 | RN | CHI | 11.52 | 58 | 36 | 5 |
| 2025-12-02 | NDLS | KRJ | -32.97 | 60 | 60 | 0 |
| 2025-12-03 | NDLS | GZB | 19.68 | 61 | 47 | 14 |
| 2025-12-15 | NDLS | GZB | 35.15 | 74 | 0 | 61 |
| 2025-12-29 | NDLS | GZB | 26.12 | 77 | 0 | 77 |

## Proposed production fixes

1. **Validate event order before final states.** In test_reversed, both legs can give DEPARTED or MISSED even when an upstream event occurs after the interchange event. Reject conflicting chronology as UNKNOWN until verified. Four cases fail.
2. **Handle confirmed loss of a stop on diversion.** In test_diverted the route check returns ROUTE_UNVERIFIED when a confirmed diversion replaces the interchange. Check explicit evidence of a lost booked stop first and return DISRUPTED. Preserve uncertainty for incomplete routes. Two cases fail.

The small real-miss sample supports no threshold or distribution adjustments. Run `python math2025.py` from the project directory to regenerate this analysis after collection. The replay reads only connections.csv and cached station records.
