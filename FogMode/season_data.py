"""Build seasonal CSVs offline from immutable RailCore snapshots."""
from collect import delta, timestamp, write, read, path, OUT
from pathlib import Path
import csv
from datetime import date, timedelta

DEST = OUT/'seasons2025'
FIELDS = ('scheduled_arrival','scheduled_departure','actual_arrival','actual_departure')

def inspect(train, origin, station, leg):
    body = read(path(train,origin))
    data = body.get('data') or {}
    stops = data.get('stations',[])
    rows = [i for i,s in enumerate(stops) if s['station_code']==station]
    expected = [bool(s.get('actual_'+event)) for s in stops for event in ('arrival','departure')
                if s.get('scheduled_'+event)]
    info = dict(train=train, origin_date=origin, leg=leg, expected_timestamps=len(expected),
                present_timestamps=sum(expected), status=data.get('status'),started_at=data.get('started_at'),source=data.get('source_station_code'), upstream_actual_stations=0)
    if len(rows)!=1 or data.get('journey_date')!=origin or str(data.get('train_number'))!=train:
        return info,stops,{},'Unverified station or run'
    i=rows[0]
    target=stops[i]
    before=[s for s in stops[:i] if s.get('is_stopping') is not False]
    eligible=before[-3:] if leg==1 else before
    count=sum(bool(s.get('actual_arrival') or s.get('actual_departure') or
                   (s is stops[0] and s['station_code']==info['source'] and info['started_at'])) for s in eligible)
    info['upstream_actual_stations']=count
    event='arrival' if leg==1 else 'departure'
    reason=''
    if target.get('is_stopping') is False:
        reason='Nonstop'
    elif not target.get('actual_'+event) and not (leg==2 and i==0 and station==info['source'] and info['started_at']):
        reason='Missing actual '+event
    elif not target.get('scheduled_'+event):
        reason='Missing scheduled '+event
    elif count < (2 if leg==1 else int(i>0)):
        reason='Insufficient upstream stations'
    return info,stops,target,reason

def export(name,records):
    if not records:return
    DEST.mkdir(parents=True,exist_ok=True)
    with (DEST/(name+'.csv')).open('w',encoding='utf8',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)

def build(plans):
    runs,connections,checks=[],[],[]
    for day,station,season,first,second in plans:
        pair_id=station+'-'+day[:7]
        legs=[]
        for leg,spec in enumerate((first,second),1):
            if not spec:continue
            if not path(*spec).exists():continue
            info,stops,target,reason=inspect(*spec,station,leg)
            checks.append(dict(pair_id=pair_id,journey_date=day,**info,reason=reason or 'Eligible'))
            legs.append((info,stops,target,reason))
        if len(legs)!=2 or any(x[-1] for x in legs):continue
        a,b=legs[0][2],legs[1][2]
        gap=timestamp(b['scheduled_departure'])-timestamp(a['scheduled_arrival'])
        if not 30<=gap<=120 or a['scheduled_arrival'][:10]!=day or b['scheduled_departure'][:10]!=day:
            checks[-1]['reason']='Schedule mismatch'
            continue
        kind='terminates' if legs[0][1][-1]['station_code']==station else 'passes through'
        details=dict(pair_id=pair_id,season=season,month=day[:7],train1_type=kind,journey_date=day,interchange=station)
        for info,stops,_,_ in legs:
            for s in stops:
                runs.append(dict(**details,**info,station=s['station_code'],km=s.get('distance_km'),
                    **{k:s.get(k) for k in FIELDS},delay_arr=delta(s,'arrival'),delay_dep=delta(s,'departure'),
                    platform=s.get('platform_number'),timing_basis=s.get('timing_basis')))
        dep=b.get("actual_departure") or legs[1][0]["started_at"]
        connections.append(dict(**details,train1=first[0],origin1=first[1],train2=second[0],origin2=second[1],
            scheduled_arrival=a['scheduled_arrival'],scheduled_departure=b['scheduled_departure'],scheduled_gap=gap,
            arrival=a['actual_arrival'],departure=dep,departure_source='actual_departure' if b.get('actual_departure') else 'started_at',platform1=a.get('platform_number'),
            platform2=b.get('platform_number'),delay1=delta(a,'arrival'),delay2=round(timestamp(dep)-timestamp(b['scheduled_departure']),6),
            gap=round(timestamp(dep)-timestamp(a['actual_arrival']),6)))
    export('runs',runs)
    export('connections',connections)
    export('availability',checks)
    print(len(runs),'stations,',len(connections),'accepted pairs')
if __name__=='__main__':
    from rail import read
    build(read(DEST/'plan.json'))
