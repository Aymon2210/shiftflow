"""ShiftFlow v2: manager-approved availability, forecast and station allocation.
All policy thresholds are configurable fictional assumptions, not company rules.
"""
from collections import Counter
from datetime import datetime, timedelta
from itertools import combinations
from math import ceil
from statistics import median
import json
from pathlib import Path
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix

ROLES=("initiator","assembly","grill","fryer","drinks","presenter","table_service","counter","mcdelivery","mccafe_barista")
LEVELS=("untrained","verification_training","verified","expert_training","expert")
TITLES=("crew","trainer_training","crew_trainer","guest_experience_leader","shift_leader_training","shift_leader")
INDEPENDENT=set(LEVELS[2:])
FIELDS=("sales","guests","burgers","fries","drinks")
ROOT=Path(__file__).resolve().parent

def minutes(t):
    x=datetime.fromisoformat(t)
    if x.tzinfo is None or x.utcoffset() is None: raise ValueError("timestamp requires UTC offset")
    return x

def number(x, field, limit=1_000_000):
    if type(x) not in (int,float) or not np.isfinite(x) or not 0<=x<=limit:
        raise ValueError(f"invalid {field}")
    return x

def forecast(history,slot,previous_actual=None):
    """Median comparable half hours, adjusted by prior observed demand ratio."""
    target=minutes(slot)
    eligible=[r for r in history if minutes(r["slot"])<target]
    comparable=[r for r in eligible if minutes(r["slot"]).weekday()==target.weekday() and minutes(r["slot"]).time()==target.time()]
    if len(comparable)<3:
        comparable=[r for r in eligible if minutes(r["slot"]).time()==target.time()]
    if not comparable: raise ValueError("no historical comparable half hours; enter demand manually")
    values={k:median([number(r[k],k) for r in comparable]) for k in FIELDS}
    factor=1.0
    if previous_actual is None:
        prior_slot=target-timedelta(minutes=30)
        actual=next((r for r in eligible if minutes(r["slot"])==prior_slot),None)
        if actual:previous_actual=actual["guests"]
    if previous_actual is not None:
        prior_slot=target-timedelta(minutes=30)
        prev=[r["guests"] for r in eligible if minutes(r["slot"]).time()==prior_slot.time() and minutes(r["slot"])<prior_slot]
        if prev and median(prev)>0:
            factor=max(.7,min(1.3,number(previous_actual,"previous guests")/median(prev)))
    estimates={k:round(v*factor) for k,v in values.items()}
    bounds={k:[round(min(r[k] for r in comparable)*factor),round(max(r[k] for r in comparable)*factor)] for k in FIELDS}
    return {"estimates":estimates,"observed_range":bounds,"sample_count":len(comparable),
            "adjustment":round(factor,3),"method":"historical median with bounded previous-period adjustment",
            "confidence":"limited" if len(comparable)<5 else "moderate (historical sample, not a probability)"}

def adaptive_forecast(history,slot,previous_actual=None):
    """Select weekly baseline or median using strictly earlier comparable-day validation."""
    target=minutes(slot);prior=[r for r in history if minutes(r['slot'])<target]
    med=forecast(prior,slot,previous_actual)
    weekly=next((r for r in prior if minutes(r['slot'])==target-timedelta(days=7)),None)
    if not weekly:return med
    scores=[]
    for r in sorted(prior,key=lambda x:minutes(x['slot'])):
        t=minutes(r['slot'])
        if t.weekday()!=target.weekday() or t.time()!=target.time():continue
        past=[x for x in prior if minutes(x['slot'])<t]
        w=next((x for x in past if minutes(x['slot'])==t-timedelta(days=7)),None)
        if not w:continue
        try:m=forecast(past,r['slot'])
        except ValueError:continue
        scores.append((abs(m['estimates']['guests']-r['guests']),abs(w['guests']-r['guests'])))
    if len(scores)<3 or sum(x[1] for x in scores)>=sum(x[0] for x in scores):return {**med,'selection_samples':len(scores)}
    return {**med,'estimates':{k:round(number(weekly[k],k)) for k in FIELDS},'method':'prior-week baseline selected by historical guest error','selection_samples':len(scores),'adjustment':1.0,'confidence':'limited; historical model selection, not a probability'}
def operational_forecast(history,slot,previous_actual=None):
    """Use simple prior-week baseline when available; median fallback for sparse history.
    Chosen from synthetic benchmark, not claimed best for real stores.
    """
    target=minutes(slot)
    med=forecast(history,slot,previous_actual)
    weekly=next((r for r in history if minutes(r['slot'])==target-timedelta(days=7)),None)
    if not weekly or previous_actual is not None:return med
    return {**med,'estimates':{k:round(number(weekly[k],k)) for k in FIELDS},'method':'prior-week baseline (synthetic backtest choice)','adjustment':1.0,'confidence':'limited; historical baseline, not a probability'}
def demand_plan(estimates,policy,overrides=None):
    if set(estimates)!=set(FIELDS): raise ValueError("all five volume fields required")
    for k,v in estimates.items():number(v,k)
    loads={r:number(estimates[policy["station"][r]["metric"]],"load") if policy["station"][r].get("enabled",True) else 0 for r in ROLES}
    fractions={r:loads[r]/policy["station"][r]["capacity"] for r in ROLES}
    counts={r:max(policy["station"][r]["minimum"],ceil(fractions[r])) for r in ROLES}
    for r,v in (overrides or {}).items():
        if r not in ROLES or type(v) is not int or not 0<=v<=20:raise ValueError("invalid demand override")
        counts[r]=v
    return {"counts":counts,"fractions":fractions,"loads":loads}

def validate_crew(crew):
    ids=set()
    for w in crew:
        if not isinstance(w["id"],str) or not w["id"] or w["id"] in ids or w["title"] not in TITLES or set(w["skills"])!=set(ROLES):
            raise ValueError("invalid crew record")
        if not set(w["skills"].values())<=set(LEVELS):raise ValueError("invalid qualification")
        ids.add(w["id"])
    return ids

def active_crew(crew,submissions,at,absent=(),duration=30):
    instant=minutes(at)
    ids=validate_crew(crew)
    if not set(absent)<=ids:raise ValueError("unknown absent crew")
    eligible=set()
    for s in submissions:
        if s["worker"] not in ids:raise ValueError("unknown submission worker")
        start,end=minutes(s["start"]),minutes(s["end"])
        if end<=start:raise ValueError("invalid shift window")
        if s.get("status")!="approved":continue
        if start<=instant and instant+timedelta(minutes=duration)<=end and not any(minutes(b["start"])<instant+timedelta(minutes=duration) and minutes(b["end"])>instant for b in s.get("breaks",[])):
            eligible.add(s["worker"])
    return [w for w in crew if w["id"] in eligible and w["id"] not in absent]

def allocate(crew,plan,policy,mode="expertise",previous=None,combine=True,locks=None):
    """Optimize one half-hour. Training is a supervised extra, never independent coverage."""
    if mode not in ("expertise","continuity","reserve"):raise ValueError("unknown preference")
    validate_crew(crew)
    counts=plan["counts"]
    if set(counts)!=set(ROLES) or any(type(v) is not int or not 0<=v<=20 for v in counts.values()):raise ValueError("invalid requirement")
    old={a["worker"]:tuple(a["roles"]) for a in previous or []}
    keys=[]
    for w in crew:
        qualified=[r for r in ROLES if w["skills"][r] in INDEPENDENT and counts[r]]
        keys += [(w["id"],(r,)) for r in qualified]
        if combine:
            for pair in policy["approved_pairs"]:
                a,b=pair
                # Only cover a single low-load position each; no invented cross-cover.
                if set(pair)<=set(qualified) and counts[a]==counts[b]==1 and plan["fractions"][a]+plan["fractions"][b]<=policy["combined_max_load"]:
                    keys.append((w["id"],tuple(pair)))
    locks=locks or {}
    if any((w,tuple(rs)) not in keys for w,rs in locks.items()):raise ValueError("Pinned assignment not qualified, available or required")
    n=len(keys)+len(ROLES)
    si={r:len(keys)+i for i,r in enumerate(ROLES)}
    wmap={w["id"]:w for w in crew}
    rows=[];low=[];high=[]
    def add(terms,l,h):rows.append(terms);low.append(l);high.append(h)
    for w in crew:add([(i,1) for i,(wid,_) in enumerate(keys) if wid==w["id"]],0,1)
    for r in ROLES:add([(i,1) for i,(_,rs) in enumerate(keys) if r in rs]+[(si[r],1)],counts[r],counts[r])
    for w,rs in locks.items():add([(keys.index((w,tuple(rs))),1)],1,1)
    def run(c):
        ri=[];ci=[];v=[]
        for j,row in enumerate(rows):
            for i,k in row:ri.append(j);ci.append(i);v.append(k)
        m=coo_matrix((v,(ri,ci)),shape=(len(rows),n)).tocsc()
        z=milp(c,integrality=np.ones(n),bounds=Bounds(np.zeros(n),np.array([1]*len(keys)+[counts[r] for r in ROLES])),
          constraints=LinearConstraint(m,low,high),options={"time_limit":10,"mip_rel_gap":0.0})
        if not z.success:raise RuntimeError("allocation optimum not proven")
        return np.rint(z.x).astype(int)
    # First priority-weighted coverage; second maximize number covered; third mode.
    c=np.zeros(n)
    for r in ROLES:c[si[r]]=policy["station"][r]["priority"]
    x=run(c); weighted=int(c@x);add([(i,float(v)) for i,v in enumerate(c) if v],weighted,weighted)
    c=np.zeros(n);c[len(keys):]=1
    x=run(c); gaps=int(c@x);add([(i,1) for i in si.values()],gaps,gaps)
    c=np.zeros(n)
    for i,(wid,rs) in enumerate(keys):
        skill=sum(LEVELS.index(wmap[wid]["skills"][r]) for r in rs)
        keep=int(old.get(wid)==rs)
        # Reserve mode maximizes unassigned crew; continuity retains prior bundles.
        c[i]=(-skill+.2*len(rs)) if mode=="expertise" else (-100*keep-skill*.1) if mode=="continuity" else (100-skill*.1-keep*.01)
    x=run(c)
    allocated=[{"worker":wid,"roles":list(rs),"qualifications":[wmap[wid]["skills"][r] for r in rs],"combined":len(rs)>1} for i,(wid,rs) in enumerate(keys) if x[i]]
    used={a["worker"] for a in allocated}
    reserve=[w["id"] for w in crew if w["id"] not in used]
    missing={r:int(x[si[r]]) for r in ROLES if x[si[r]]}
    # Optional learning opportunity only if no missing stations, standalone expert
    # trainer assigned, and supervisor availability is confirmed by the manager.
    training=[]
    if not missing:
        for w in crew:
            if w["id"] not in reserve:continue
            for a in allocated:
                if a["combined"]:continue
                r=a["roles"][0]; mentor=wmap[a["worker"]]
                if mentor["title"]=="crew_trainer" and mentor["skills"][r]=="expert" and w["skills"][r] in ("verification_training","expert_training") and plan["fractions"][r]<=.55:
                    training.append({"trainee":w["id"],"mentor":mentor["id"],"role":r,"status":"suggestion; manager approval required"})
    alternatives={}
    for r in ROLES:
        placed={a["worker"] for a in allocated if r in a["roles"]}
        alternatives[r]=[{"worker":w["id"],"available_now":w["id"] in reserve} for w in sorted(crew,key=lambda w:(-LEVELS.index(w["skills"][r]),w["id"])) if w["id"] not in placed and w["skills"][r] in INDEPENDENT]
    new={a["worker"]:tuple(a["roles"]) for a in allocated}
    result={"mode":mode,"assignments":allocated,"shortages":missing,"reserve":reserve,"training_options":training,
            "qualified_alternatives":alternatives,"weighted_shortage":weighted,"coverage":sum(counts.values())-gaps,
            "demand":sum(counts.values()),"changed":sum(old.get(k)!=new.get(k) for k in old.keys() | new.keys()) if old else None}
    verify(result,crew,plan,policy)
    return result

def verify(result,crew,plan,policy):
    wmap={w["id"]:w for w in crew};seen=set();covered=Counter()
    for a in result["assignments"]:
        w=a["worker"];rs=a["roles"]
        assert w in wmap and w not in seen and len(rs) in (1,2)
        seen.add(w)
        assert all(wmap[w]["skills"][r] in INDEPENDENT for r in rs)
        if len(rs)==2:
            assert rs in policy["approved_pairs"] and all(plan["counts"][r]==1 for r in rs)
            assert sum(plan["fractions"][r] for r in rs)<=policy["combined_max_load"]
        covered.update(rs)
    assert all(covered[r]+result["shortages"].get(r,0)==plan["counts"][r] for r in ROLES)
    assert set(result["reserve"])==set(wmap)-seen

def bottlenecks(metrics):
    """Triage only: corroboration and flags, never proof of cause or blame."""
    if not metrics:return {"confidence":"unavailable","candidates":[],"flags":["No service measurements supplied"]}
    tts=number(metrics["tts"],"TTS"); delivery=number(metrics["delivery"],"delivery")
    candidates=[];flags=[]
    if delivery>metrics["delivery_target"] and tts<metrics["tts_target"]*.5:
        flags.append("Preparation metric unusually low while delivery is high; check timestamp definitions and order clearing")
    elif delivery<tts:flags.append("Delivery shorter than preparation; verify measurement definitions")
    for r,q in metrics.get("queues",{}).items():
        if r not in ROLES:raise ValueError("unknown queue station")
        waiting=number(q["waiting"],"queue"); age=number(q["oldest_seconds"],"age")
        if waiting>=3 and age>=90:candidates.append({"station":r,"waiting":waiting,"oldest_seconds":age,"reason":"queue count and oldest age elevated"})
    candidates.sort(key=lambda c:(-c["oldest_seconds"],-c["waiting"]))
    return {"confidence":"limited; metric consistency warning" if flags else "observational only","candidates":candidates,"flags":flags,
            "recommendation":"Review highest ranked queue and test a qualified reinforcement; do not infer cause from TTS alone" if candidates else "No station-level queue evidence sufficient to identify a bottleneck"}

def reminders(submissions,plans,now):
    """Derive 15-minute reminders for approved shift starts and first positions."""
    current=minutes(now);out=[]
    for s in submissions:
        if s["status"]!="approved":continue
        start=minutes(s["start"])
        if not start-timedelta(minutes=15)<=current<start:continue
        plan=plans.get(s["start"])
        if not plan:continue
        if s["worker"] in plan.get("absent",[]):continue
        a=next((a for a in plan["assignments"] if a["worker"]==s["worker"]),None)
        if a is None:continue
        out.append({"id":f'{s["worker"]}:{s["start"]}',"worker":s["worker"],"due":(start-timedelta(minutes=15)).isoformat(),
             "message":f'{s["worker"]}: shift starts at {start.strftime("%H:%M")}. Position: {" and ".join(a["roles"])}.'})
    return out

def scenario(data,slot,absent=(),previous_actual=None,manual=None,overrides=None,previous=None,combine=True,duration=30,locks=None):
    f=operational_forecast(data["history"],slot,previous_actual) if manual is None else {"estimates":manual,"method":"manual manager input","confidence":"not a forecast","sample_count":0}
    if duration==60 and manual is None:
        second=operational_forecast(data["history"],(minutes(slot)+timedelta(minutes=30)).isoformat())
        f["estimates"]={k:max(f["estimates"][k],second["estimates"][k]) for k in FIELDS}
        f["method"]="peak of two half-hour forecasts"
        f["sample_count"]=min(f["sample_count"],second["sample_count"])
        f.pop("observed_range",None)
    plan=demand_plan(f["estimates"],data["policy"],overrides)
    crew=active_crew(data["crew"],data["submissions"],slot,absent,duration)
    candidates=[allocate(crew,plan,data["policy"],m,previous,combine,locks) for m in ("expertise","continuity","reserve")]
    return {"slot":slot,"duration":duration,"absent":list(absent),"active":[w["id"] for w in crew],"forecast":f,"demand_plan":plan,"options":candidates,"bottlenecks":bottlenecks(data.get("measurements",{}).get(slot, data.get("metrics") if slot==data.get("demo_slot") else None))}
