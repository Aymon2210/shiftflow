"""Compare the mathematical solver against independent exhaustive enumeration."""
import itertools
import random
import unittest
from shiftflow import solve


class TestOptimality(unittest.TestCase):
    def test_tiny_cases(self):
        rng=random.Random(319)
        for case in range(12):
            slots=['a','b','c']; roles=['X','Y']
            workers=[dict(id=w,skills=[r for r in roles if rng.random()<.8],
                          available=[t for t in slots if rng.random()<.85],
                          max_slots=rng.randint(1,3),max_consecutive=rng.randint(1,3))
                     for w in ['p','q']]
            demand={t:{r:rng.randint(0,1) for r in roles} for t in slots}
            data=dict(slots=slots,roles=roles,workers=workers,demand=demand)
            prior=[{'worker':'p','slot':'a','role':'X'},{'worker':'q','slot':'b','role':'Y'}]
            old={(x['worker'],x['slot']):x['role'] for x in prior}
            best=None
            for raw in itertools.product([None,*roles],repeat=6):
                assignments={}; counts={}
                ok=True
                for idx,w in enumerate(workers):
                    streak=worked=0
                    for j,t in enumerate(slots):
                        r=raw[idx*3+j]
                        if r is None:streak=0;continue
                        streak+=1;worked+=1
                        if r not in w['skills'] or t not in w['available'] or streak>w['max_consecutive'] or worked>w['max_slots']:
                            ok=False;break
                        counts[t,r]=counts.get((t,r),0)+1
                        if counts[t,r]>demand[t][r]:ok=False;break
                        assignments[w['id'],t]=r
                    if not ok:break
                if not ok:continue
                changes=sum(old.get(k)!=assignments.get(k) for k in old.keys()|assignments.keys())
                score=(-len(assignments),changes)
                if best is None or score<best:best=score
            result=solve(data,prior)
            self.assertEqual((-result['covered_worker_slots'],result['changed_worker_slots']),best,msg=f'case {case}')
