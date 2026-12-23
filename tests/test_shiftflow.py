import json
import unittest
from pathlib import Path
from shiftflow import solve, assert_valid

ROOT=Path(__file__).resolve().parents[1]

class TestShiftFlow(unittest.TestCase):
    def setUp(self):
        self.data=json.loads((ROOT/'examples/lunch.json').read_text())
    def test_baseline(self):
        result=solve(self.data)
        self.assertEqual(result['unfilled_worker_slots'],0)
        assert_valid(self.data,result)
    def test_absence(self):
        old=solve(self.data)
        absent=['W01']
        new=solve(self.data,old['assignments'],absent)
        self.assertEqual(new['unfilled_worker_slots'],0)
        assert_valid(self.data,new,absent)
        self.assertGreaterEqual(new['changed_worker_slots'],1)
    def test_no_changes(self):
        old=solve(self.data)
        new=solve(self.data,old['assignments'])
        self.assertEqual(new['changed_worker_slots'],0)
    def test_infeasible_coverage(self):
        res=solve(self.data,absent=[w['id'] for w in self.data['workers']])
        self.assertEqual(res['unfilled_worker_slots'],res['demanded_worker_slots'])
        self.assertEqual(res['assignments'],[])
    def test_skill_and_break(self):
        d={'slots':['a','b','c'],'roles':['A','B'],'demand':{t:{'A':1,'B':1} for t in 'abc'},
           'workers':[{'id':'x','skills':['A'],'available':['a','b','c'],'max_slots':3,'max_consecutive':1}]}
        r=solve(d)
        self.assertEqual(r['covered_worker_slots'],2)
        self.assertEqual(r['unfilled_worker_slots'],4)
    def test_unknown_absence(self):
        with self.assertRaises(ValueError): solve(self.data,absent=['W99'])
    def test_negative_demand(self):
        self.data['demand']['11:00']['counter']=-1
        with self.assertRaises(ValueError): solve(self.data)
    def test_no_demand(self):
        for d in self.data['demand'].values():
            for r in d:d[r]=0
        self.assertIsNone(solve(self.data)['coverage_percent'])
    def test_previous_role_switch_counted_once(self):
        d={'slots':['a'],'roles':['A','B'],'demand':{'a':{'A':0,'B':1}},
           'workers':[{'id':'x','skills':['A','B'],'available':['a'],'max_slots':1,'max_consecutive':1}]}
        r=solve(d,[{'worker':'x','slot':'a','role':'A'}])
        self.assertEqual(r['changed_worker_slots'],1)

if __name__=='__main__': unittest.main()
