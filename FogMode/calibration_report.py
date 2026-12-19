"""Render the calibration report and check the original January replay."""
from calibrate import *

def csv_rows(name):
    with (OUTPUT/(name+'.csv')).open(encoding='utf8',newline='') as file:
        return list(csv.DictReader(file))

def pct(value):
    return f'{float(value):.1%}'

def january_timeline():
    _,pairs,_,_=audit_all()
    trip=next(t for t in pairs if t['day']=='2025-01-02' and t['site']=='AGC')
    a,b=trip['a'],trip['b']
    arr,sa,ar=a['target']
    dep,sd,dp=b['target']
    band=fog.platform_band(ar.get('platform_number'),dp.get('platform_number'))
    previous=None
    records=[]
    for r in ticks(trip):
        result=dict(before=r['before'],arrived=r['locked'],departed=dep if r['now']==dep else None,
                    stale1=r['before'] is None or r['now']-r['before']>fog.TTL,stale2=r['stale2'],
                    trend=fog.trend_minutes(r['points'],sa))
        args=(r['base'],sd,r['forecast'],r['now'],band)
        before=fog.classify(*args,**result)
        after=fog.classify(*args,previous_state=previous,**result)
        records.append(dict(time_IST=clock(r['now']),previous=previous,original=before['state'],
            revised=after['state'],data_delayed=bool(after.get('data_delayed')),actual_departure=r['now']==dep,
            train1_eta=clock(r['base']),train2_forecast=clock(r['forecast'])))
        previous=after['state']
    write_csv(OUTPUT/'jan02_state_timeline.csv',records)
    return records

def build():
    cov=csv_rows('coverage')
    metrics=csv_rows('shift_metrics')
    real=csv_rows('real_alerts')
    gates=csv_rows('adoption_gate')
    runs=csv_rows('run_audit')
    cons=csv_rows('connection_audit')
    with (PROCESSED/'calibration_obs.csv').open(encoding='utf8') as file:
        obs=list(csv.DictReader(file))
    labels={'LOO':'Leave one run out','Year':'2025 → 2026','Jan':'January 2026','Apr':'April 2026'}
    summary=[]
    for check in ('LOO','Year','Jan','Apr'):
        for v in VARIANTS:
            x={r['unit']:r for r in cov if r['check']==check and r['group']=='All' and r['variant']==v}
            y=next(r for r in metrics if r['check']==check and r['group']=='All' and r['variant']==v and r['T']=='13')
            r=[r for r in real if r['check']==check and r['variant']==v]
            misses=[m for m in r if m['miss']=='1']
            leads=', '.join(f"{m['day']} · {float(m['lead_min']):.0f} min" if m['lead_min'] else f"{m['day']} · no warning" for m in misses)
            summary.append([labels[check],v,f"{pct(x['run']['within'])} (n={x['run']['n']})",f"{pct(x['forecast']['within'])} (n={x['forecast']['n']})",
                f"{float(y['brier']):.4f}",f"{sum(r1['alarm']=='1' and r1['miss']=='0' for r1 in r)}/{len(r)-len(misses)}",
                leads or '—',f"{len(misses)} · not interpretable"])
    report="# Fog Mode calibration\n"+table('Check/Variant/Within 80% band per run/Within band per forecast/Brier at 13 min/False alarms on real pairs/Real misses and warning lead/Verified real misses',summary)
    report+="""**Decision.** The production delay range stays at −4, +3 and +16 minutes. The table improved held-out coverage and 13-minute Brier score, but in the 2026 year split 34.8% of arrivals fell below its P10 forecast, above the 20% limit.

## Audit and recovered records

"""
    counts=[]
    for y in ('2025','2026','Both'):
        r=[x for x in runs if y=='Both' or '/'+y in x['run_id']]
        c=[x for x in cons if y=='Both' or x['day'].startswith(y)]
        counts.append([y,len(r),sum(x['before']=='pass' for x in r),sum(x['after']=='pass' for x in r),
                       len(c),sum(x['before']=='True' for x in c),sum(x['after']=='True' for x in c)])
    report+=table('Year/Run checks/Passed before/Passed now/Connection checks/Passed before/Passed now',counts)
    report+="""These figures use both collection plans and the cached Agra pairs for 2025 and 2026. Run checks count the train, origin date, interchange and role. The before column reapplies the former origin fallback to the same inputs and applies the same basic eligibility checks. A pair needs an identified run and direct interchange event with a schedule for each leg. An inbound run also needs a direct upstream departure anchor. Existing raw records were preserved.

Where started_at matches a direct station departure, the audit records the matching station and checks that station's actual time against its own schedule. A zero delay without an actual event is missing evidence. The audit still rejects backward times and discrepancies greater than one minute for direct events. The detailed CSVs list every pass and exclusion.

January 2, 2025 and January 24, 2026 are the two verified misses. December 15 and December 29, 2025 both lack a direct New Delhi departure. Their prior reported shortfalls of 83.13 and 183.27 minutes depended on started_at. They were excluded before fitting or scoring any connection replay. Eligible inbound runs from those days can still inform arrival calibration in other folds.

## Delay observations and fitting

"""
    groups=defaultdict(list)
    for r in obs:groups[r['interchange'],r['horizon_bucket']].append(r)
    groups_table=[[*key,len(rs),len({r['run_id'] for r in rs})] for key,rs in sorted(groups.items())]
    report+=table('Interchange/Minutes remaining/Observations/Distinct inbound runs',groups_table)
    report+=f"""{len(obs)} observations across {len({r['run_id'] for r in obs})} distinct inbound runs. Each compares delay at a directly observed upstream departure with delay at the interchange arrival. Horizon is the scheduled time between the two events. An approach here is the inbound service's interchange, with one inbound service per interchange in the sample. Each run gets equal total weight in a fitted cell. The empirical quantiles use the first value where cumulative weight reaches 10%, 50% and 90%. Fewer than eight runs or a collapsed range triggers horizon pooling, then all-data pooling. The existing range is the last fallback if even the all-data fit is invalid. The saved profile is a research fit on the full sample.

## Evaluation

Each leave-one-run-out fit excludes every observation from the inbound test run. The year split fits on all eligible 2025 records and checks 2026, including the January and April breakdowns. The combined year result also includes the one cached December 2026 journey. April is a later-season check on the 2025 fit, which includes several seasons. Season and route remain mixed. No weather was verified.

Coverage per run uses the last eligible pre-arrival forecast per run and group. Coverage per forecast counts each five-minute tick with a verified anchor. Route and horizon details are in coverage.csv. For the naive rule the interval is the point ETA. Its low coverage is expected for an interval of width zero. Brier score measures probability error, with lower values better. The shifted sample moves every outbound event by the same amount and checks the 15 requested scheduled gaps with 6, 13 and 20 minute walks. Risk probabilities are scored on all anchored pre-departure ticks. Alerts require a future departure forecast. The naive rule uses the same ETA and forecast, and the actual arrival once known. A warning leads the actual departure by the number of minutes shown. When a warning fires on the opening replay tick, the reported lead is a lower bound. Routes and repeated five-minute forecasts are dependent. Wilson intervals describe the individual forecast bins, and the report labels results with fewer than ten original misses as not interpretable.

Real alarm counts use triangular walking-time risk and the existing 45% At Risk classification. A negative station-to-station margin is a verified miss. Passenger boarding was unobserved. The candidate benchmark uses the original stateless detector for every version. Only previously revealed station events enter each forecast. The historical replay assumes immediate reports.

"""
    detail=[]
    for check in ('LOO','Year','Jan','Apr'):
        for v in VARIANTS:
            cv={r['unit']:r for r in cov if r['check']==check and r['group']=='All' and r['variant']==v}
            detail.append([labels[check],v,*(pct(cv[u][k]) for u in ('run','forecast') for k in ('below','within','above')),
                           f"{cv['forecast']['real_misses']} · not interpretable"])
    report+=table('Check/Variant/Run below/Run within/Run above/Forecast below/Forecast within/Forecast above/Real misses',detail)
    report+="## Adoption gate\n\nThe coverage gate checks both run-weighted and per-forecast coverage. Table alone and table plus re-anchoring passed all four conditions in leave-one-run-out. The year-split coverage failure blocks both candidates, and the combined variant also increased real false alarms. Re-anchoring alone missed the coverage and Brier criteria in both checks.\n"
    report+=table('Check/Variant/Coverage/Brier/Fewer or equal false alarms/No later real warning',
                  [[labels[x['check']],x['variant'],*['Pass' if x[k]=='True' else 'Fail' for k in ('coverage','brier','false_alarms','no_later_warning')]] for x in gates])
    timeline=january_timeline()
    changed=[r for r in timeline if r['original']!=r['revised']]
    pre=timeline[:-1]
    report+=f"""## Production state fixes in v{fog.MODEL_VERSION}

- Timestamp reversals return UNKNOWN before either final travel state can be declared.
- A confirmed diversion or partial cancellation that removes the booked interchange returns DISRUPTED.
- An At Risk warning carries forward across stale updates with data_delayed. The recorder passes the prior state for the same journey. The CLI accepts --previous-state for the same purpose. Fresh evidence, a timestamp conflict or a recorded departure can end the hold.

### January 2, 2025 replay

Across {len(timeline)} ticks, the original result dropped from At Risk to UNKNOWN during stale reports. The fix retained At Risk with data_delayed for {len(changed)} affected ticks. The first affected tick was {changed[0]["time_IST"]} IST. At the recorded departure both versions returned UNKNOWN because the last inbound report preceded departure. Once both actuals are available, the detector can return MISSED. A state regression test separately exercises a stale forecast expiry and verifies that the warning now persists. The full replay is in jan02_state_timeline.csv.
"""
    report+=table('Time IST/Event/Before/After/Delayed flag',[
        [pre[0]['time_IST'],'First replay tick',pre[0]['original'],pre[0]['revised'],pre[0]['data_delayed']],
        [pre[-1]['time_IST'],'Last forecast',pre[-1]['original'],pre[-1]['revised'],pre[-1]['data_delayed']],
        [timeline[-1]['time_IST'],'Recorded departure',timeline[-1]['original'],timeline[-1]['revised'],timeline[-1]['data_delayed']]])
    report+="""## Reproduce

From the Fog Mode project root run `python -B prepare_calibration.py`, then `python -B score_calibration.py` and `python -B calibration_report.py`. Run `python -m pytest -q` for the test suite. The calibration scripts read only local files. Details are in data/processed/calibration and the fitted research profiles are in config/delay_profiles.json.
"""
    Path('CALIBRATION_REPORT.md').write_text(report,encoding='utf8')
    print('Jan 2 timeline',len(timeline),len(changed),timeline[-1]['revised'])

if __name__=='__main__':
    build()
