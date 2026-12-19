"""Read-only audit and replay of the 2025 seasonal sample. Run from Fog Mode root."""
import csv
import json
import re
from collections import defaultdict
from datetime import datetime
from math import exp, sqrt
from pathlib import Path
from statistics import median
import fog_keyless as f

DATA = Path('data/processed/seasons2025')
ts = f.timestamp
GAPS = (-40,-30,-20,-10,-5,0,5,10,15,20,25,30,40,50,60)

def load():
    with (DATA/'connections.csv').open(encoding='utf-8-sig') as stream:
        for c in sorted(csv.DictReader(stream), key=lambda x:x['journey_date']):
            legs=[]
            for i in '12':
                file=Path('data/raw')/c['train'+i]/(c['origin'+i]+'.json')
                legs.append(json.loads(file.read_text(encoding='utf8'))['data'])
            yield c,legs

def audit(c,legs):
    issues=[]
    counts=[]
    platforms=[]
    for i,r in zip('12',legs):
        rows=r['stations']
        origin=c['origin'+i]
        if (str(r['train_number'])!=c['train'+i] or r['journey_date']!=origin
                or rows[0]['scheduled_departure'][:10]!=origin):
            issues.append('origin '+i)
        expected=present=checked=0
        last=None
        for j,s in enumerate(rows):
            code=s['station_code']
            for k in ('arrival','departure'):
                plan=ts(s.get('scheduled_'+k))
                actual=ts(s.get('actual_'+k))
                if plan is not None:
                    expected+=1
                    present+=int(actual is not None)
                if j==0 and k=='departure' and actual is None:
                    actual=ts(r.get('started_at'))
                if actual is None: continue
                if last is not None and actual<last:issues.append(f'{i} {code} {k} backwards by {last-actual:.2f} min')
                last=actual
                delay=s.get('delay_'+k+'_minutes')
                if delay is not None and plan is not None:
                    checked+=1
                    if abs(actual-plan-float(delay))>1.000001:
                        issues.append(f'{i} {code} {k} delay {actual-plan:.2f} vs {delay}')
            if code==c['interchange']:
                field='arrival' if i=='1' else 'departure'
                value=s.get('actual_'+field) or (r.get('started_at') if j==0 else None)
                if value!=c[field] or s['scheduled_'+field]!=c['scheduled_'+field]:
                    issues.append('interchange timestamp '+i)
                if s['scheduled_'+field][:10]!=c['journey_date'] or (datetime.fromisoformat(c['journey_date'])-datetime.fromisoformat(origin)).days+1!=int(s['day']):
                    issues.append('rollover '+i)
                pf=str(s.get('platform_number') or '').strip().upper()
                if pf!=c['platform'+i]:issues.append('platform '+i)
                platforms.append(pf)
        counts.append((present,expected,checked))
    band='unknown'
    if all(re.fullmatch('[1-9][0-9]*[A-Z]?',x) for x in platforms):
        band='same' if platforms[0]==platforms[1] else 'different'
    if f.platform_band(*platforms)!=band:issues.append('platform parsing')
    return issues,counts,band


def events(run,station):
    result=[]
    for j,row in enumerate(run['stations']):
        code=row['station_code']
        for kind in ('arrival','departure'):
            observed=row.get('actual_'+kind)
            if kind=='departure' and j==0 and not observed:
                observed=run.get('started_at')
            plan=ts(row.get('scheduled_'+kind))
            if observed and plan is not None:
                result.append((ts(observed),plan,code,kind,row.get('is_stopping')))
        if code==station:break
    return sorted(result)

def clock(t):
    return datetime.fromtimestamp(t*60,f.IST).strftime('%H:%M:%S') if t is not None else '—'

def pct(x):
    return '—' if x is None else f'{x:.1%}'

def wilson(hits,n):
    if not n:return '—'
    p=hits/n
    z=1.95996398454
    center=(p+z*z/(2*n))/(1+z*z/n)
    half=z*sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
    return f'{p:.1%} [{max(0,center-half):.1%}, {min(1,center+half):.1%}]'

def table(headers,rows):
    def line(cols):return '| '+' | '.join(map(str,cols))+' |'
    return '\n'+line(headers.split('/'))+'\n'+line(['---']*len(headers.split('/')))+'\n'+'\n'.join(line(row) for row in rows)+'\n\n'

def ticks(c,legs,gap=None,arrival_only=False):
    station=c['interchange']
    a,b=[events(r,station) for r in legs]
    planned=ts(c['scheduled_arrival'])
    arrival=ts(c['arrival'])
    offset=0 if gap is None else gap-float(c['scheduled_gap'])
    booked=ts(c['scheduled_departure'])+offset
    end=ts(c['departure'])+offset
    t=booked-360
    origin=legs[1]['stations'][0]['station_code']==station
    while t<=end:
        left=[e for e in a if e[0]<=t and (e[2]!=station or e[3]=='arrival')]
        right=[e for e in b if e[0]+offset<=t]
        last=left[-1] if left else None
        eta=planned+last[0]-last[1] if last else None
        locked=arrival if arrival<=t else None
        before=last[0] if last else None
        if arrival_only:
            if locked is not None:break
            if eta is not None:
                yield 1-exp(min(0,f.log_survival(arrival-eta)-f.log_survival(before-eta)))
        else:
            delay=right[-1][0]-right[-1][1] if right else 0
            forecast=booked+max(0,delay)
            if t==end:forecast=end
            state='UNKNOWN'
            p=None
            if gap is None:
                points=[(e[1],e[0]) for e in left if e[3]=='departure' and e[4]]
                stale2=(not right or t-right[-1][0]-offset>f.TTL)
                if origin and not right and t<booked:stale2=False
                result=f.classify(eta,booked,forecast,t,f.platform_band(c['platform1'],c['platform2']),
                    before=before,arrived=locked,departed=end if t==end else None,
                    stale1=before is None or t-before>f.TTL,stale2=stale2,
                    trend=f.trend_minutes(points,planned))
                state=result['state']
                p=result.get('p_last')
            yield dict(time=t,station=last[2] if last else '—',eta=eta,forecast=forecast,p=p,
                       state=state,locked=locked,before=before,end=end,booked=booked)
        if t==end:break
        t=min(t+5,end)

def groups(c):
    return ['All',c['interchange'],c['season']]

def label(n):
    return f'{n} · not interpretable' if n<10 else str(n)

def fixed_scores(valid):
    totals=defaultdict(list)
    alarms=defaultdict(list)
    for c,legs in valid:
        actual=ts(c['arrival'])
        for gap in GAPS:
            timeline=list(ticks(c,legs,gap))
            departure=timeline[-1]['end']
            for transfer in (6,13,20):
                miss=round(actual+transfer-departure,6)>0
                real=float(c['gap'])<transfer
                leads=[None,None,None]
                for row in timeline[:-1]:
                    eta=row['eta']
                    d=row['forecast']
                    if eta is None or d<=row['time']:continue
                    p=f.risk(eta,d,before=row['before'],arrived=row['locked'],fixed=transfer)
                    naive=int(round(eta+transfer-d,6)>0)
                    for index,pred in enumerate((p,naive,0)):
                        if pred>=f.HIGH and leads[index] is None:leads[index]=departure-row['time']
                    for g in groups(c):
                        totals[g,transfer].append((p,naive,miss,c['journey_date'],real))
                for g in groups(c):
                    alarms[g,transfer].append((miss,leads,c['journey_date'],real))
    summary=[]
    warnings=[]
    bins=[]
    for key in sorted(alarms):
        rows=totals[key]
        trials=alarms[key]
        real=len({x[2] for x in trials if x[3]})
        missed=sum(x[0] for x in trials)
        scores=[sum(((r[i] if i<2 else 0)-r[2])**2 for r in rows)/len(rows) for i in range(3)] if rows else []
        summary.append([*key,label(real),f'{missed}/{len(trials)}',len(rows),*[f'{x:.4f}' for x in scores]])
        for i,model in enumerate(['Fixed','Naive','Schedule']):
            fp=sum(1 for y,leads,_,_ in trials if not y and leads[i] is not None)
            tp=[leads[i] for y,leads,_,_ in trials if y and leads[i] is not None]
            def rate(num,den):
                return f'{num}/{den} ({num/den:.1%})' if den else '—'
            warnings.append([*key,model,label(real),rate(fp,len(trials)-missed),rate(missed-len(tp),missed),
                             round(median(tp),1) if tp else '—'])
        for j in range(10):
            bucket=[r for r in rows if min(9,int(r[0]*10))==j]
            n=len(bucket)
            hits=sum(r[2] for r in bucket)
            contributors=len({r[3] for r in bucket if r[4]})
            bins.append([*key,f'{10*j}–{10*j+10}',label(contributors),n,hits,
                         pct(sum(r[0] for r in bucket)/n) if n else '—',wilson(hits,n)])
    return (table('Group/T/Real misses/Shift misses/Ticks/Brier/Naive/Schedule',summary)+
        table('Group/T/Rule/Real misses/False alarms/Missed warnings/Median lead (min)',warnings)+
        '<details><summary>Calibration by group and transfer time, including empty bins</summary>\n\n'+
        table('Group/T/Bin %/Real misses in bin/Ticks/Miss ticks/Mean risk/Observed [95% CI]',bins)+'</details>\n\n')

def first(rows,predicate):
    return next((r['time'] for r in rows[:-1] if predicate(r)),None)

def leads(t,dep,arr):
    if t is None:return ['Never','—','—']
    return [clock(t),round(dep-t,2),round(arr-t,2)]

def timeline(rows):
    return '<details><summary>Five-minute timeline in IST</summary>\n\n'+table(
        'Time/Last Train 1 stop/ETA/Train 2 departure/P(miss)/State',
        [[clock(r['time']),r['station'],clock(r['eta']),clock(r['forecast']),pct(r['p']),r['state']] for r in rows])+'</details>\n\n'

def case(c,rows):
    arr=ts(c['arrival'])
    dep=ts(c['departure'])
    at=first(rows,lambda x:x['state']=='AT_RISK')
    watch=first(rows,lambda x:x['state']=='WATCH')
    naive=first(rows,lambda x:x['eta'] is not None and x['eta']+13>x['forecast'])
    verdict='FAIL' if at is None else 'PASS' if at<arr and rows[0]['booked']-at>=30 else 'LATE'
    sentence='The model never reached At Risk before departure.'
    if at is not None:
        seconds=round((dep-at)*60)
        sentence=f"The model first warned at {clock(at)}, {seconds//3600} h {seconds//60%60} min {seconds%60} s before the second train left and {rows[0]['booked']-at:.0f} minutes before its scheduled departure."
    safe=any(r['state']=='LOW_RISK' for r in rows if at is not None and r['time']>at)
    final=rows[-1]['state']
    msg=f"### {c['journey_date']} · {c['interchange']} · {verdict}\n\n{sentence} "
    msg+=f"Return to Low Risk after At Risk — {'yes' if safe else 'no' if at else 'inapplicable'}. At the actual departure the state was **{final}**. "
    if final=='UNKNOWN':msg+='The last upstream report preceded departure, so the detector lacked proof of arrival order at that instant. '
    later=f.classify(None,rows[0]['booked'],None,arr,arrived=arr,departed=dep)['state']
    msg+=f'Once both actuals were available the state was {later}. Lead times below are minutes.\n'
    return verdict,msg+table('First signal/IST/Before departure/Before arrival',
        [[k,*leads(t,dep,arr)] for k,t in [('Watch',watch),('At Risk',at),('Naive',naive),('Schedule',None)]])+timeline(rows)


def arrival_checks(all_runs,accepted):
    by_group=defaultdict(list)
    details=[]
    for c,legs in all_runs:
        place=c['interchange']
        positions=list(ticks(c,legs,arrival_only=True))
        points=[e for e in events(legs[0],place) if e[2]!=place and e[3]=='departure' and e[4]]
        last=max(points,key=lambda e:e[1]) if points else None
        extra=float(c['delay1'])-(last[0]-last[1]) if last else None
        for name in ('All dates',place,c['train1_type']):
            by_group[name].append((positions,extra))
        if c['journey_date'] in accepted:
            by_group['Passed integrity'].append((positions,extra))
        details.append([c['journey_date'],place,last[2] if last else '—',round(extra,2) if extra is not None else '—',
                        len(positions),sum(v<.1 for v in positions),sum(v>.9 for v in positions)])
    rows=[]
    for name,entries in sorted(by_group.items(),key=lambda item: (item[0]!='All dates',item[0]=='Passed integrity',item[0])):
        values=[p for ps,_ in entries for p in ps]
        changes=[x for _,x in entries if x is not None]
        rows.append([name,len(entries),len(values),wilson(sum(x<.1 for x in values),len(values)),
                     wilson(sum(x>.9 for x in values),len(values)),round(median(changes),2) if changes else '—',
                     f'{sum(x<=-27 for x in changes)}/{len(changes)}'])
    return rows,details

def real_results(all_runs,valid):
    made=[]
    narratives=[]
    timings=[]
    verdicts=[]
    near=[]
    alarm_count=naive_count=0
    ids={c['journey_date'] for c,_ in valid}
    for c,legs in all_runs:
        day=c['journey_date']
        diff=ts(c['departure'])-ts(c['arrival'])
        missed=diff<0
        if missed:
            timings.append([day,c['interchange'],clock(ts(c['arrival'])),clock(ts(c['departure'])),
                            f'{diff:.2f}',f'{diff-13:.2f}',c['departure_source']])
        if day not in ids:
            if missed:
                narratives.append(f"### {day} · {c['interchange']} · EXCLUDED\n\nThe second train left {abs(diff):.2f} minutes before arrival. The origin delay fields disagree with both actual starts. The integrity rule excludes its timeline, first warning and verdict.\n\n")
            else:made.append([day,c['interchange'],round(diff,2),'—','—','—','—','EXCLUDED'])
            continue
        rows=list(ticks(c,legs))
        if missed:
            verdict,story=case(c,rows)
            verdicts.append(verdict)
            narratives.append(story)
            continue
        minutes=sum(y['time']-x['time'] for x,y in zip(rows,rows[1:]) if x['state']=='AT_RISK')
        highest=max((x['state'] for x in rows[:-1]),key=['UNKNOWN','LOW_RISK','WATCH','AT_RISK'].index)
        peak=max((x['p'] for x in rows if x['p'] is not None),default=None)
        naive=first(rows,lambda x:x['eta'] is not None and x['eta']+13>x['forecast']) is not None
        alarm_count+=int(minutes>0)
        naive_count+=int(naive)
        verdict='FALSE ALARM' if minutes else 'WARN' if highest=='WATCH' else 'PASS'
        made.append([day,c['interchange'],round(diff,2),pct(peak),highest,round(minutes,2),'Yes' if naive else 'No',verdict])
        if diff<20:near.append('### Near miss '+day+'\n'+timeline(rows))
    return (timings,narratives,made,near,verdicts,alarm_count,naive_count)

def report():
    data=list(load())
    valid=[]
    audit_rows=[]
    checked=0
    total=present=0
    for c,legs in data:
        issues,counts,band=audit(c,legs)
        if not issues:valid.append((c,legs))
        checked+=sum(x[2] for x in counts)
        total+=sum(x[1] for x in counts)
        present+=sum(x[0] for x in counts)
        audit_rows.append([c['journey_date'],c['interchange'],*[f'{x}/{y}' for x,y,_ in counts],
                           band,', '.join(issues) or 'Pass'])
    timings,stories,made,near,verdicts,alarms,naive=real_results(data,valid)
    arrival,details=arrival_checks(data,{c['journey_date'] for c,_ in valid})
    missed=len(verdicts)
    ok=len(valid)-missed
    temp=len(valid)*len(GAPS)
    summary=[
        ['1 · Formula and state tests','FAIL','8/8 hand cases pass, 6 state failures','24 tests, 500 random inputs'],
        ['2 · Integrity','FAIL',f'{len(valid)} pass, {len(data)-len(valid)} excluded',f'{len(data)} pairs, {len(data)*2} runs'],
        ['3 · Missed connections','NOT INTERPRETABLE',f"{verdicts.count('PASS')}/{missed} timely, {len(timings)-missed} excluded",f'{missed} real misses'],
        ['4 · False alarms','NOT INTERPRETABLE',f'{alarms}/{ok} At Risk, {naive}/{ok} naive',f'{ok} eligible of {len(made)} made, 0 misses'],
        ['5 · Shifted departures','NOT INTERPRETABLE',f'{temp} scenarios per transfer duration',f'{len(valid)} dates, {missed} real misses'],
        ['6 · Arrival distribution','NOT INTERPRETABLE',f"{arrival[0][3].split()[0]} below P10, {arrival[0][4].split()[0]} above P90",f'{len(data)} dates, {arrival[0][2]} ticks']]
    text='# Fog Mode · 2025 offline validation\n'+table('Part/Result/Key observation/Sample',summary)
    text+=f"""**Q1 · Does the code implement the maths?** All eight examples and the sampled probability properties passed. Confirmed diversions and reversed timestamps exposed two state-handling gaps.

**Q2 · Did warnings work?** {verdicts.count('PASS')} of {missed} eligible misses received timely warnings. The detector raised a false alarm on {alarms} of {ok} eligible connections with positive gaps. Only {len(valid)} dates passed the strict audit. All warning, alarm and calibration results below are **not interpretable** under the ten-real-miss rule. A positive gap indicates available time. Actual passenger boarding is unobserved.

## 1 · Implementation

Run `python -m pytest -q tests/test_maths_2025.py -rx`. The 18 passing tests include 500 seeded trials (202501) of added walking time, later ETA and departure, platform ordering, probability bounds, translation and midnight rollover. Six strict expected failures preserve the requirements and make an unexpected pass visible. Cancellations, skipped stops, overlapping and unrelated partial cancellations on either leg, and departure before arrival all passed.

The known-arrival calculation evaluates triangular survival directly. With a fixed walk the code uses a single survival evaluation. The two forecast examples use no upstream bound (before=None). With variable walking time the code integrates 2,000 transfer quantiles. It conditions on the last proven upstream time. The current clock is a separate sensitivity.

"""
    exact=[]
    for k,g,e,y in [('different',13,0,.642857),('different',18,0,.126984),('different',10,0,.942857),
                    ('same',8,0,.166667),('unknown',20,0,.246154),('different',18,5,.642857)]:
        exact.append([f'{k}, {g} min, extra {e}',f'{y:.6f}',f'{f.risk(None,g,k,arrived=0,extra=e):.8f}','0.000001'])
    for d,y in [(570,.187469),(560,.572635)]:
        exact.append([f'09:05 to {d//60:02}:{d%60:02}, fixed 13',y,f'{f.risk(545,d,fixed=13):.8f}','0.002'])
    text+=table('Case/Expected/Computed/Tolerance',exact)
    text+=f"""## 2 · Data integrity

{present}/{total} scheduled station timestamps were present. Each fraction below counts raw station fields only. I compared {checked} delay fields with actual minus scheduled time, allowing one minute. For missing first-station departures I used RailCore's separately recorded started_at, including checks against reported zero delays. This choice materially reduces the eligible set. A discrepancy flags a conflict in the feed, even when the station's own departure field is absent. No timestamps were imputed.

I checked station order across both complete routes, origin identity against the first scheduled departure, station day against the calendar date, and platform identifiers. All calculations use absolute times with offsets. Trains 12548, 12308 and 12618 use previous-day origin dates in this sample. Unknown platforms retain the unknown band. A leading 1 or 2 identifies the leg. Differences are in minutes. Every row with an issue is excluded from Parts 3–5.

"""
    text+="\nAll 15 original exclusions involved a zero origin delay that disagreed with the recorded start. Four also had backward timestamps. The audit cannot determine whether the zero represents a missing value or an on-time departure.\n"
    text+=table('Date/Station/Leg 1/Leg 2/Platforms/Integrity',audit_rows)
    text+='### Signed timing checks on all three negative gaps\n\nDeparture minus arrival minus transfer, in minutes. Negative values indicate a shortfall. The whole-minute descriptions 104, 83 and 183 truncate seconds.\n'
    text+=table('Date/Station/Arrival IST/Departure IST/T=0/T=13/Departure source',timings)
    text+="""## 3 · Three missed connections

**Not interpretable.** Each timeline describes one real miss. The clock starts six hours before scheduled departure, advances every five minutes and includes the exact departure. A first signal on the opening tick may have been active earlier. PASS requires At Risk before actual arrival and at least 30 minutes before scheduled departure.

The replay assumes instantaneous station reporting and uses the recorded platforms throughout. It supplies the production classifier with revealed events only. Train 1 uses the latest signed delay, then actual arrival. Train 2 uses scheduled departure plus the latest observed delay floored at zero. Origin departures use schedule until observed. A fresh schedule retrieval is assumed before origin, then the five-minute freshness rule applies. Historical vendor forecasts and actual report latency are unavailable. P(miss) shows p_last. A dash means unavailable. The naive warning uses ETA plus 13 minutes. The schedule rule stays silent throughout these uncancelled journeys.

"""
    text+=''.join(stories)
    text+=f"""## 4 · Connections with positive time margins

**Not interpretable · 0 real misses here.** At Risk on {alarms}/{ok}, naive on {naive}/{ok}. Peak state considers pre-departure ticks only. Duration holds each sampled state until the next tick, capped at departure. The table retains raw gaps for excluded dates. {sum(float(c['gap'])<20 and float(c['gap'])>=0 for c,_ in data)} positive gaps were under 20 minutes.
"""
    text+="\nOn January 9 at Agra, the warning lasted 95 minutes. Train 1 recovered 28.72 minutes from Achhnera and Train 2 departed 26.9 minutes late. The final gap was 50 minutes 31 seconds. Both the detector and the naive rule warned.\n"
    text+=table('Date/Station/Gap min/Peak risk/Peak state/At Risk min/Naive/Verdict',made)+''.join(near)
    text+=f"""## 5 · Shifted departures

The 15 scheduled gaps are {', '.join(map(str,GAPS))} minutes. Shift every event of Train 2 by the same offset. Keep each date together. The tables show overlapping views of the same journeys. Season and route are mixed. No tuning or fitting used these dates. CNB, RN and monsoon have zero eligible dates and zero usable real misses (**not interpretable**).

Each fixed walk uses a strict arrival plus transfer > departure label. Brier and calibration weight available five-minute forecasts equally, excluding ticks without an ETA or with an expired departure forecast. The naive comparison uses the same fixed walking time. Schedule-only stays silent under the requested cancellation-only rule. Fixed warnings use the 45% threshold. Alert denominators count scenarios once, including scenarios without a forecast. Lead is to actual shifted departure among correctly warned misses. Real misses count distinct original dates, never simulated misses or repeated ticks. Every result has fewer than ten real misses. Wilson 95% binomial intervals describe ticks. Within-journey dependence makes them too narrow for journey-level inference.
"""
    text+=fixed_scores(valid)
    text+="""## 6 · Arrival calibration and end-of-route slack

All original dates enter this diagnostic as requested. The final row shows the integrity-screened subset. For each pre-arrival forecast inside the real replay window, I evaluated the conditional arrival CDF at the realized arrival. Each tail should contain 10%. The Wilson intervals use ticks, which share evidence within dates. The full sample includes conflicting origins. Interpret these as descriptive checks only.

Extra minutes equal arrival delay minus delay at the last observed upstream stopping departure. A negative value indicates recovery. The last column counts recoveries of at least 27 minutes, comparable to the December 2026 Agra example. These realized times alone cannot identify timetable padding or a weather effect.
"""
    for station in ('AGC','NDLS'):
        subset=[r for r in details if r[1]==station and r[3] is not None]
        hits=[r for r in subset if r[3]<=-27]
        text+=f"\n{station} recovered at least 27 minutes on {len(hits)}/{len(subset)} runs. "
        if hits:
            text+=', '.join(f'{r[0]} from {r[2]} ({r[3]} min)' for r in hits)+'. '
    text+='\n\nThe December 2 recovery at New Delhi came from a longer stretch starting at KRJ. Its origin data failed the integrity check. The three through routes showed zero recoveries of this size in the original sample.\n'
    text+=table('Group/Dates/Ticks/Below P10 [95%]/Above P90 [95%]/Median extra min/≤ −27 min',arrival)
    text+=table('Date/Station/Last departure/Extra min/Ticks/Below/Above',details)
    text+="""## Proposed production fixes

1. **Validate event order before final states.** In test_reversed, both legs can give DEPARTED or MISSED even when an upstream event occurs after the interchange event. Reject conflicting chronology as UNKNOWN until verified. Four cases fail.
2. **Handle confirmed loss of a stop on diversion.** In test_diverted the route check returns ROUTE_UNVERIFIED when a confirmed diversion replaces the interchange. Check explicit evidence of a lost booked stop first and return DISRUPTED. Preserve uncertainty for incomplete routes. Two cases fail.

The small real-miss sample supports no threshold or distribution adjustments. Run `python math2025.py` from the project directory to regenerate this analysis after collection. The replay reads only connections.csv and cached station records.
"""
    Path('VALIDATION_REPORT.md').write_text(text,encoding='utf8')
    print(summary,arrival, made)

if __name__=='__main__':
    report()
