"""Walk-forward forecast evaluation on explicitly supplied (demo) historic records."""
import json,argparse
from datetime import timedelta
from collections import defaultdict
from workplace import forecast,adaptive_forecast,minutes,FIELDS,ROOT

def evaluate(rows):
    ordered=sorted(rows,key=lambda x:minutes(x['slot']));errors=defaultdict(lambda:{'n':0,'forecast_abs':0,'baseline_abs':0,'adaptive_abs':0,'actual_sum':0})
    for i,r in enumerate(ordered):
        target=minutes(r['slot']);prior=ordered[:i]
        baseline=next((x for x in reversed(prior) if minutes(x['slot'])==target-timedelta(days=7)),None)
        if baseline is None:continue
        try:f=forecast(prior,r['slot'])['estimates']
        except ValueError:continue
        adaptive=adaptive_forecast(prior,r['slot'])['estimates']
        for k in FIELDS:
            e=errors[k];e['n']+=1;e['forecast_abs']+=abs(f[k]-r[k]);e['baseline_abs']+=abs(baseline[k]-r[k]);e['adaptive_abs']+=abs(adaptive[k]-r[k]);e['actual_sum']+=r[k]
    return {k:{'comparisons':v['n'],'forecast_mae':round(v['forecast_abs']/v['n'],2),'baseline_mae':round(v['baseline_abs']/v['n'],2),'adaptive_mae':round(v['adaptive_abs']/v['n'],2),'forecast_wape_pct':round(v['forecast_abs']/v['actual_sum']*100,2) if v['actual_sum'] else None,'baseline_wape_pct':round(v['baseline_abs']/v['actual_sum']*100,2) if v['actual_sum'] else None} for k,v in errors.items()}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('file',nargs='?',default=ROOT/'examples/operations.json');a=p.parse_args()
    print(json.dumps({'dataset':str(a.file),'warning':'Demo data only; not real forecasting performance. Matched prior-week baseline, strictly past training rows.','results':evaluate(json.load(open(a.file))['history'])},indent=2))
