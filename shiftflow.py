"""Coverage-first, human-reviewed shift allocation on an explicit time grid."""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix


def validate(data):
    slots = data["slots"]
    roles = data["roles"]
    workers = data["workers"]
    demand = data["demand"]
    def unique_strings(items):
        return isinstance(items, list) and bool(items) and all(isinstance(x, str) and x for x in items) and len(set(items)) == len(items)
    if not unique_strings(slots) or not unique_strings(roles):
        raise ValueError("slots and roles must contain unique nonempty strings")
    if not isinstance(workers, list) or not workers or not unique_strings([w["id"] for w in workers]):
        raise ValueError("unique worker IDs required")
    for w in workers:
        if not set(w["skills"]) <= set(roles) or not set(w["available"]) <= set(slots):
            raise ValueError("unknown skill or availability slot")
        for field in ("max_slots", "max_consecutive"):
            if type(w[field]) is not int or w[field] < 0 or w[field] > len(slots):
                raise ValueError(f"invalid {field}")
    if set(demand) != set(slots):
        raise ValueError("demand must include every time slot")
    for d in demand.values():
        if set(d) != set(roles) or any(type(v) is not int or v < 0 for v in d.values()):
            raise ValueError("each demand row must contain nonnegative counts for every role")
    if len(slots) > 96 or len(workers) > 100 or len(roles) > 20:
        raise ValueError("lab limit: 96 slots, 100 workers, 20 roles")
    return slots, roles, workers, demand


def solve(data, previous=None, absent=(), time_limit=30):
    slots, roles, workers, demand = validate(data)
    ids = {w["id"] for w in workers}
    absent = set(absent)
    if not absent <= ids:
        raise ValueError("unknown absent worker")
    if previous is not None:
        old = {}
        for a in previous:
            key = (a["worker"], a["slot"])
            if key in old or a["worker"] not in ids or a["slot"] not in slots or a["role"] not in roles:
                raise ValueError("invalid previous assignment")
            old[key] = a["role"]
    else:
        old = {}
    # Integer variables: binary eligible assignments and nonnegative unmet demand.
    keys = [(w["id"], t, r) for w in workers if w["id"] not in absent
            for t in slots if t in w["available"] for r in roles
            if r in w["skills"] and demand[t][r] > 0]
    ix = {key: i for i, key in enumerate(keys)}
    shortages = [(t, r) for t in slots for r in roles]
    si = {key: len(keys)+i for i,key in enumerate(shortages)}
    n = len(keys)+len(shortages)
    upper = np.array([1]*len(keys)+[demand[t][r] for t,r in shortages], dtype=float)
    rows, cols, vals, lows, highs = [], [], [], [], []
    def add(indices, low, high):
        row = len(lows)
        for i,v in indices:
            rows.append(row); cols.append(i); vals.append(v)
        lows.append(low); highs.append(high)
    by_person_slot = {(w["id"],t): [] for w in workers for t in slots}
    by_role_slot = {(t,r): [] for t,r in shortages}
    for (w,t,r),i in ix.items():
        by_person_slot[w,t].append(i)
        by_role_slot[t,r].append(i)
    for t,r in shortages:
        add([(i,1) for i in by_role_slot[t,r]]+[(si[t,r],1)], demand[t][r], demand[t][r])
    for w in workers:
        pid=w["id"]
        for t in slots:
            add([(i,1) for i in by_person_slot[pid,t]], 0, 1)
        add([(i,1) for t in slots for i in by_person_slot[pid,t]],0,w["max_slots"])
        length=w["max_consecutive"]+1
        for start in range(len(slots)-length+1):
            add([(i,1) for t in slots[start:start+length] for i in by_person_slot[pid,t]],0,length-1)
    def run(c):
        matrix=coo_matrix((vals,(rows,cols)),shape=(len(lows),n)).tocsc()
        result=milp(c,integrality=np.ones(n),bounds=Bounds(np.zeros(n),upper),
                    constraints=LinearConstraint(matrix,lows,highs),
                    options={"time_limit":time_limit,"mip_rel_gap":0.0})
        if not result.success or result.x is None:
            raise RuntimeError("optimal solution not proven: "+result.message)
        return np.rint(result.x).astype(int)
    c=np.zeros(n); c[len(keys):]=1
    x=run(c)
    best=int(x[len(keys):].sum())
    add([(i,1) for i in si.values()],best,best)
    # With coverage fixed, minimize changed worker-slot assignments relative to
    # the old plan. A role change counts once, not as both removal and addition.
    if previous is not None:
        # Cost = constant (old occupied slots) + sum(assign costs).
        # Retaining a role subtracts 1, switching costs 0, newly occupied costs 1.
        c=np.zeros(n)
        for (w,t,r),i in ix.items():
            if old.get((w,t)) == r: c[i]=-1
            elif (w,t) not in old: c[i]=1
        x=run(c)
    assignments=[{"worker":w,"slot":t,"role":r} for (w,t,r),i in ix.items() if x[i]]
    new={(a["worker"],a["slot"]):a["role"] for a in assignments}
    gaps=[{"slot":t,"role":r,"missing":int(x[i])} for (t,r),i in si.items() if x[i]]
    total=sum(sum(d.values()) for d in demand.values())
    changes=sum(old.get(k)!=new.get(k) for k in old.keys()|new.keys()) if previous is not None else None
    disruptions=sum(old.get(k)!=new.get(k) for k in old.keys()|new.keys() if k[0] not in absent) if previous is not None else None
    result={"status":"optimal","demanded_worker_slots":total,"covered_worker_slots":len(assignments),
            "unfilled_worker_slots":best,"coverage_percent":round(100*len(assignments)/total,2) if total else None,
            "changed_worker_slots":changes,"changed_non_absent_worker_slots":disruptions,
            "absent_workers":sorted(absent),"assignments":assignments,"gaps":gaps}
    assert_valid(data,result,absent)
    return result


def assert_valid(data,result,absent=()):
    slots,roles,workers,demand=validate(data)
    ws={w["id"]:w for w in workers}
    used=set(); counts=Counter(); person_slots=Counter()
    for a in result["assignments"]:
        w,t,r=a["worker"],a["slot"],a["role"]
        assert w not in absent and t in ws[w]["available"] and r in ws[w]["skills"]
        assert (w,t) not in used
        used.add((w,t)); counts[t,r]+=1; person_slots[w]+=1
    for w in workers:
        assert person_slots[w["id"]] <= w["max_slots"]
        streak=0
        for t in slots:
            streak=streak+1 if (w["id"],t) in used else 0
            assert streak<=w["max_consecutive"]
    assert all(counts[t,r]<=demand[t][r] for t in slots for r in roles)
    assert sum(demand[t][r]-counts[t,r] for t in slots for r in roles)==result["unfilled_worker_slots"]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path); p.add_argument("--previous",type=Path)
    p.add_argument("--absent",action="append",default=[]); p.add_argument("--output",type=Path)
    p.add_argument("--csv",type=Path)
    a=p.parse_args()
    try:
        destinations=[p.resolve() for p in (a.output,a.csv) if p]
        sources={p.resolve() for p in (a.input,a.previous) if p}
        if sources.intersection(destinations) or len(set(destinations))!=len(destinations):
            raise ValueError("output must be distinct from inputs and other output")
        data=json.loads(a.input.read_text())
        prev=json.loads(a.previous.read_text())["assignments"] if a.previous else None
        result=solve(data,prev,a.absent)
        output=json.dumps(result,indent=2)+"\n"
        if a.output: a.output.write_text(output)
        else: print(output,end="")
        if a.csv:
            with a.csv.open("w",newline="") as f:
                writer=csv.DictWriter(f,fieldnames=["worker","slot","role"])
                writer.writeheader(); writer.writerows(result["assignments"])
        return 0
    except (ValueError,KeyError,TypeError,OSError,RuntimeError) as e:
        print(f"error: {e}",file=sys.stderr); return 2


if __name__=="__main__":
    raise SystemExit(main())
