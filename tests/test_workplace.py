import json,unittest,tempfile
from pathlib import Path
from workplace import *
from server import Store

class WorkplaceTests(unittest.TestCase):
 def setUp(self):
  self.data=json.loads((ROOT/'examples/operations.json').read_text());self.slot=self.data['demo_slot']
 def test_forecast(self):
  f=forecast(self.data['history'],self.slot);self.assertEqual(f['sample_count'],8);self.assertGreater(f['estimates']['burgers'],0)
 def test_baseline(self):
  p=scenario(self.data,self.slot);self.assertTrue(all(o['coverage']==o['demand'] for o in p['options']))
 def test_absence(self):
  p=scenario(self.data,self.slot,['A','B']);self.assertLess(p['options'][0]['coverage'],p['options'][0]['demand']);self.assertTrue(all(a['worker'] not in ['A','B'] for o in p['options'] for a in o['assignments']))
 def test_new_crew_no_independent_coverage(self):
  p=scenario(self.data,self.slot,manual={k:0 for k in FIELDS});self.assertTrue(all(q in INDEPENDENT for o in p['options'] for a in o['assignments'] for q in a['qualifications']))
 def test_combining_policy(self):
  p=scenario(self.data,self.slot,manual={k:5 for k in FIELDS});self.assertTrue(any(a['combined'] for a in p['options'][2]['assignments']))
  q=scenario(self.data,self.slot,manual={k:5 for k in FIELDS},combine=False);self.assertFalse(any(a['combined'] for o in q['options'] for a in o['assignments']))
 def test_pending(self):
  for s in self.data['submissions']:s['status']='pending'
  self.assertEqual(scenario(self.data,self.slot)['options'][0]['coverage'],0)
 def test_break(self):
  self.data['submissions'][0]['breaks']=[{'start':self.slot,'end':(minutes(self.slot)+timedelta(minutes=30)).isoformat()}]
  self.assertNotIn(self.data['submissions'][0]['worker'],scenario(self.data,self.slot)['active'])
 def test_metric_warning(self):
  x=bottlenecks(self.data['metrics']);self.assertTrue(x['flags']);self.assertEqual(x['candidates'][0]['station'],'assembly')
 def test_reminder(self):
  p=scenario(self.data,self.slot)['options'][0]
  now=(minutes(self.slot)-timedelta(minutes=15)).isoformat()
  self.assertTrue(reminders(self.data['submissions'],{self.slot:p},now))
  self.assertFalse(reminders(self.data['submissions'],{self.slot:p},self.slot))
 def test_workflow(self):
  with tempfile.TemporaryDirectory() as t:
   store=Store(Path(t)/'state.json');s=store.action('submit',{'worker':'A','start':'2027-01-08T15:00:00+09:00','end':'2027-01-08T17:00:00+09:00'});sid=s['submissions'][-1]['id']
   self.assertEqual(s['submissions'][-1]['status'],'pending');store.action('review',{'id':sid,'status':'approved'})
   store.action('plan',{'slot':self.slot});store.action('publish',{'index':0})
   self.assertIn(self.slot,Store(Path(t)/'state.json').state['published'])
   store.action('qualify',{'worker':'A','role':'assembly','level':'verified','evidence':'observed demonstration'})
   self.assertTrue(store.state['published'][self.slot]['stale'])
   self.assertIsNone(store.state['draft'])
 def test_record_completed_period(self):
  with tempfile.TemporaryDirectory() as t:
   store=Store(Path(t)/'state.json')
   previous=(minutes(self.slot)-timedelta(minutes=30)).isoformat()
   volumes={k:50 for k in FIELDS}
   store.action('record',{'slot':previous,'volumes':volumes})
   result=store.action('plan',{'slot':self.slot})['draft']['forecast']
   self.assertTrue(any(r['slot']==previous and r['guests']==50 for r in store.state['history']))
   self.assertLessEqual(result['adjustment'],1.3)
 def test_shortage_confirmation(self):
  with tempfile.TemporaryDirectory() as t:
   store=Store(Path(t)/'state.json');store.action('plan',{'slot':self.slot,'absent':['A','B']})
   with self.assertRaises(ValueError):store.action('publish',{'index':0})
   self.assertFalse(store.state['published'])

if __name__=='__main__':unittest.main()
