from calibrate import *
import sys

inbound,pairs,runs,connections=audit_all()
if '--checkpoint' in sys.argv:
    checkpoint(1,'Across the 2025–26 seasonal plans and paired Agra cache, 93 of 119 run-role records pass versus 53 under the earlier started_at rule. Connections rose from 8 to 35 of 59 candidates. Missing direct departure still excludes 15 and 29 December 2025 NDLS. 24 January 2026 qualifies. See data/processed/calibration for all exclusions.')
obs=observations(inbound)
sites={x['site'] for x in inbound}
if '--checkpoint' in sys.argv:
    checkpoint(2,f'{len(obs)} departure-to-arrival observations from {len({r["run_id"] for r in obs})} inbound runs in data/processed/calibration_obs.csv. Each observation retains the run identity and scheduled horizon.')
profiles=fit(obs,sites)
metadata=dict(version='candidate-1',production_version=getattr(fog,'MODEL_VERSION','5.1'),adopted=False,
              date_range=[min(t['day'] for t in inbound),max(t['day'] for t in inbound)],
              runs=len({r['run_id'] for r in obs}),fit_date=str(date.today()),
              weighting='Equal total weight per run in each fitted pool. Left-continuous inverse weighted empirical CDF.')
Path('config').mkdir(exist_ok=True)
Path('config/delay_profiles.json').write_text(json.dumps(dict(metadata=metadata,**profiles),indent=2)+'\n',encoding='utf8')
if '--checkpoint' in sys.argv:
    checkpoint(3,'config/delay_profiles.json holds the full-sample research table. Replay fits separate profiles in each fold. Each run receives equal total weight per fitted pool. Minimum eight runs and strictly ordered quantiles, with horizon pool then all-data fallback.')
print(len(obs),len(inbound),len(pairs))
