# Fog Mode v5.1 • handoff as of 18 December 2026

## Original brief

“You’re taking two trains home and your first train is running late. Enter both legs of the trip and get a heads-up if your connection is at risk, with the next service you could take.

The hard part: Deciding when to send an alert when train updates are patchy and the time it takes to change platforms varies.”

Suggested services are EventBridge, Lambda, DynamoDB and SNS. Work on the detector first. The latest Python file is standalone, standard library only. No deployment or background scheduler exists.

## First session on the laptop

1. Run python fog_keyless.py and python fog_keyless.py --help. Expect all synthetic checks to pass. In PowerShell use Test-Path Env:RAILCORE_KEY to check presence without exposing its value. Restart the local Codex process if the Windows user variable was just configured.
2. Validate the live integration with one pair of valid runs. Use a recent operating date, ideally while both trains are active. The example command python fog_keyless.py --live --date 2026-12-24 is date-specific. A future or expired run cannot validate a live forecast. Check HTTP errors and payload shape before changing maths. RailCore was never tested with credentials in the cloud. Each check normally costs two requests plus possibly one stale refresh. No bulk history downloads before confirming retention and quota.
3. Verify dates, actual versus predicted fields, stale reports on both trains, partial cancellations and reschedules. Add sanitized regression fixtures. Preserve uncertainty when evidence conflicts. Never claim a passenger boarded from train times alone.
4. Next validate on matched historical runs, if available. Run python fog_keyless.py --audit AH run1.json run2.json on completed 12548 RailCore responses. Audit counts unique runs, tail exceedances and rising vs other trends. Target roughly 10% on each side on held-out dates. Completed runs alone cannot validate real-time reporting gaps or actual boarding rates. Collect timestamped observations where permitted. No empirical calibration yet.

## Route and data

12548 Jaipur JP to Agra Cantt AGC, scheduled arrival 07:05 IST. 12280 Taj Express AGC to Gwalior GWL, scheduled departure 09:30. Verify timetable for test date. 12548 starts at Gandhigram on day 1 and reaches JP on day 2. Use 23 Dec origin for 24 Dec boarding and 24 Dec origin for train 2. Earlier 23 Dec boarding example was invalid under the timetable checked. Use --date2 for different boarding dates, --day for each timetable boarding day, --train and --route for other pairs.

RailCore https://railcore.tech/docs/api/live-train uses GET /v1/trains/{number}/live?date=origin_date with live:read and X-RailCore-Key. Free quota checked in December was 500/month and 100/day. Report timestamps differ from cache age. The proposed five-minute freshness threshold is provisional.
Loko https://loko.devh.in/docs allows person-triggered desktop lookups via --loko --date YYYY-MM-DD. Server automation requires prior arrangement. The December 18 lookup returned 07:05 listed arrival, last report 06:46, and 09:53 departure. Correct output UNKNOWN with 168 minutes only if listed times hold. Real completed responses were checked. In-progress cases were tested synthetically. No raw API data or keys are bundled.

## Review decisions and numerical checks

Base arrival is scheduled arrival plus signed delay at the latest actual station event. Do not add station delay changes to an already projected ETA. Early arrivals are possible. No arbitrary correlation, stale spreads or minute-for-minute silence penalty. Extra-delay P10/P50/P90 of -4, +3, +16 minutes and triangular transfer bands same 4/6/10, different 8/13/22, unknown 8/15/28 are assumptions. Optional extra minutes account for mobility or luggage.

Miss if arrival plus transfer exceeds departure. Average conditional survival S(max(D-T,L))/S(L) across 2,000 transfer quantiles in log space. L is the last verified upstream time. Now is only a separate still-inbound scenario without proof. V4 failed at about +68 minutes, not the critic's +38. Avoid resetting the delay distribution every minute. Long-tail numerics are stable but real long-delay behaviour remains unverified.

Keep p_last, p_inbound, p_schedule and optional p_trend separate. Strictly rising three-stop departure delays produce a bounded continuation stress test, not a calibrated penalty. A stale delayed second train should trigger one RailCore refresh if decision-sensitive. If conflicting scenarios persist use WATCH, but do not cap risk when both are high. Thresholds 15% / 45% are provisional. UNKNOWN is distinct from LOW_RISK. Check classify() for exact precedence.

Synthetic benchmark 09:05 base vs 09:30 departure on different platforms gives 23.4%, or 55.2% conditional on still being inbound at 09:10. Through-train sample gives 1.6% delayed vs 88.2% scheduled. Test monotonicity, overnight runs, fixed transfer analytic results and stale transitions. No model performance claims until validated.
