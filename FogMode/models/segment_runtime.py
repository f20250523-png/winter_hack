"""Experimental runtime survivor. Does not change production."""
from collections import defaultdict
class Segment:
    def __init__(self):
        self.samples=defaultdict(list)
    def add(self,train,station,minutes):
        if minutes>0:self.samples[train,station].append(minutes)
    def __call__(self,r,T):
        if r['arrived'] is not None:return float(r['arrived']+T>r['forecast'])
        if r['anchor'] is None:return None
        s=r['station']
        data=self.samples.get(('12548',s),[])
        if len(data)<8:
            data=[x for (n,k),seq in self.samples.items() if k==s for x in seq]
        possible=[r['anchor']+x for x in data if r['anchor']+x>=r['now']]
        if not possible:return None
        return sum(a+T>r['forecast'] for a in possible)/len(possible)
def fit(journeys,train_dates):
    from analysis_tools import departures,ag,ts
    m=Segment()
    for c,a,b in journeys:
        if c['journey_date'] not in train_dates:continue
        for n,st in [('12548',a),('12280',b)]:
            actual=ts(ag(st).get('actual_arrival'))
            if actual is not None:
                for row in departures(st):m.add(n,row['station_code'],actual-ts(row['actual_departure']))
    return m
