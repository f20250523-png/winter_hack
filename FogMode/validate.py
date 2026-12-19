"""Regenerate the validation report entirely offline."""
from score import *
from models.segment_runtime import fit
def validate():
    process()
    data=rows('connections')
    if not data:raise SystemExit('No valid pairs')
    track_text,brief=track()
    count=replay()
    train,test=split()
    model=fit(journeys(),train)
    report,summary,warn=scores((r for r in records() if r['day'] in test),model)
    h,l,d,m=usage(db())
    probe=pair(date(2025,12,18))
    probe_result=', '.join(f'{n} '+('not fetched' if not path(n,x).exists() else 'completed' if finished(n,x) else str(read(path(n,x)).get('http','incomplete'))) for n,x in probe)
    comp=[s for s in summary if s[1:4]==[5,0,13]]
    first=next(s for s in comp if s[0]=='shift' and s[4]=='production')
    false=next(s for s in warn if s[:5]==['real',5,0,13,'state'])
    diagnostic='No earlier training dates. Segment rows reproduce production by fallback. They provide no evidence of improvement.' if not train else 'Train-specific after 8 observations, otherwise pooled by station to AGC. Empty conditional support falls back to production.'
    rec=f"""1. Validate stretch-specific runtimes before changing the delay model. On 18 Dec the AH residual was -27.43 min vs assumed P10 -4. {brief}
2. Test recovery-aware departure forecasts on independent dates. For 13-minute shifted transfers the current Brier score is {first[6]} vs naive {first[7]} over {first[5]} scored ticks. Do not infer a better Train 2 rule from this alone.
3. Check reported event chronology before classification. One reversed-timestamp test still returned DEPARTED. Test state memory separately before adopting the three missing downgrade protections.
"""
    text=f"""# Fog Mode validation

## Evidence and limits

{len(data)} complete paired dates from {data[0]['journey_date']} through {data[-1]['journey_date']}, {len(rows('runs'))} station records. December 2025 probe — {probe_result}. {count} replay rows. Training dates {train or 'none'}. Evaluation dates {test}. Real production false alarms for T=13 were {false[6]}. A single date is a demonstration only. Ticks are repeated observations, never independent journeys. No passenger outcomes were observed.

History attempts {h}/64, {64-h} left. Daily {d}/90, {90-d} left as of {now().date()} IST. Local month {m}/500, conservative headroom {500-m}. Prior five attempts include one 403 and one pair without retained payloads. No account-wide balance check. See data/calls.sqlite for exact status. Live cap 60 per journey.

## Offline tests and issues

Seed 418, 2,000 cases with 1,000,000 independent arrival/transfer draws each, common random numbers across cases. Worst absolute difference **0.143991 percentage points** versus 0.5 allowed. Gaussian support is unbounded. Exact zero at enormous gaps reflects underflow. Tests in tests/test_detector.py and tests/test_validation.py.

1. Not reproduced (test_p1_tail). Conditional log survival remains finite at +45 and +68 minutes. Production integrates transfer quantiles, using the latest proven upstream event. Now is a separate sensitivity.
2. Forced switch not reproduced (test_p2_sequence). Last risk 1.6%, scheduled sensitivity 88.2%, stale WATCH. No All Clear or hysteresis in v5.1. Three strict expected failures in test_hysteresis. test_p2_refresh_gap confirms no refresh for a WATCH-only crossing.
3. Not reproduced (test_p3_feed). No replay function in production. Five-minute report TTL and evidence checks are separate. test_out_of_order_events exposes a real chronology gap.
4. Fixed residual assumption confirmed (test_p4_p5_real). 18 Dec 2026 AH–AGC 24 km, 77 scheduled vs 49m34s actual. Repeated slack and weather effects require more dates.
5. Historical proxy tested (test_p5_causal, test_p5_proxy). True earlier vendor forecasts cannot be recovered from completed runs. No live validation yet.

## Ranked recommendations

{rec}
## Fixed-transfer comparison

{diagnostic} No alternate departure model fitted. Candidate conditions on still inbound at the replay time, which can be false during report loss. Candidate rows use production for locked arrivals and unavailable segments.

{table('Set Poll Drop T Model n Brier Naive Schedule',comp)}
{track_text}
## Train 2 reconstructions

Schedule plus latest observed signed delay, floored at schedule. Positive error means predicted later. All dates at 5-minute polling, no dropout. Empirical alerts cannot establish exact historical feed behavior.

{errors(records())}
## Replay and scoring

Shared clock from scheduled arrival minus 180 minutes through actual departure. Five-minute steps plus departure tick. Poll 5/15/30/60 minutes or independently remove 20/40% of stations using deterministic masks. Last reports age naturally. Assumes instantaneous reporting and final platform assignments known. Production classify() receives reconstructed inputs. Historical identity, cancellation and live API ingestion are separate checks.

Shift moves both schedule and actual Train 2 events by the same offset for 5/10/15/20/25/30/40/50/60-minute scheduled gaps. Control sets a fresh departure relative to realized arrival. Control leaks the outcome by design, so set differences cannot isolate causality. Real dates, shifts and controls are scored separately.

Fixed risk uses actual arrival if revealed, otherwise the production distribution conditioned on the latest observed event. Strict miss if arrival plus T exceeds actual departure. Naive uses point ETA and forecast departure. Schedule uses both booked times. Exclude post-departure ticks and unavailable probabilities from Brier and calibration. Warnings count once per trip. PIT measures realized arrival CDF under the conditional forecast before actual arrival. No 0/0 rate is interpreted as zero.

{report}
## Reproduction

From project root run python -m pytest -q, then python validate.py. For new history first run python collect.py --fetch with the required environment variable. The ledger reserves every attempt. See AGENTS.md for the live commands.

[RailCore live endpoint and response semantics](https://railcore.tech/docs/api/live-train)
"""
    Path('VALIDATION_REPORT.md').write_text(text,encoding='utf8')
    print(text[:700])
if __name__=='__main__':validate()
