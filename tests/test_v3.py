import unittest,tempfile
from pathlib import Path
from server import Store,monitor_payload,hourly_status
from compliance import check

class Rules(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.store=Store(Path(self.tmp.name)/'state.json')
  self.d=self.store.state;self.d['submissions']=[]
 def shift(self,w,start,end,bs=None,be=None):
  return {'worker':w,'start':start+'+09:00','end':end+'+09:00','break_start':bs+'+09:00' if bs else None,'break_end':be+'+09:00' if be else None}
 def test_exact_six(self):
  self.store.action('submit',self.shift('A','2027-01-04T09:00','2027-01-04T15:00'))
 def test_six_one_blocked(self):
  with self.assertRaisesRegex(ValueError,'60-minute'):self.store.action('submit',self.shift('A','2027-01-04T09:00','2027-01-04T15:01'))
 def test_sixty_break(self):
  s=self.store.action('submit',self.shift('A','2027-01-04T09:00','2027-01-04T16:01','2027-01-04T12:00','2027-01-04T13:00'))
  self.assertEqual(s['submissions'][-1]['compliance']['paid_minutes'],361)
 def test_student_rolling_external(self):
  self.d['compliance_profiles']['A']['external_minutes']={'2027-01-03':360,'2027-01-04':360,'2027-01-05':360,'2027-01-06':360}
  with self.assertRaisesRegex(ValueError,'28h'):self.store.action('submit',self.shift('A','2027-01-07T09:00','2027-01-07T15:00'))
 def test_vacation_40(self):
  p=self.d['compliance_profiles']['A'];p['vacations']=[{'start':'2027-01-01','end':'2027-01-31'}];p['external_minutes']={f'2027-01-0{d}':480 for d in range(2,7)}
  with self.assertRaisesRegex(ValueError,'40h'):self.store.action('submit',self.shift('A','2027-01-07T09:00','2027-01-07T10:00'))
 def test_vacation_daily(self):
  self.d['compliance_profiles']['A']['vacations']=[{'start':'2027-01-01','end':'2027-01-31'}]
  with self.assertRaisesRegex(ValueError,'daily 8-hour'):self.store.action('submit',self.shift('A','2027-01-07T09:00','2027-01-07T18:01','2027-01-07T12:00','2027-01-07T13:00'))
 def test_minor_night(self):
  with self.assertRaisesRegex(ValueError,'Minor'):self.store.action('submit',self.shift('B','2027-01-07T21:00','2027-01-07T22:01'))
 def test_unverified(self):
  self.d['compliance_profiles']['A']['permission_confirmed']=False
  with self.assertRaisesRegex(ValueError,'permission'):self.store.action('submit',self.shift('A','2027-01-07T09:00','2027-01-07T10:00'))
 def test_overtime_review(self):
  r=self.store.action('submit',self.shift('C','2027-01-07T09:00','2027-01-07T18:01','2027-01-07T12:00','2027-01-07T13:00'))
  sid=r['submissions'][-1]['id']
  with self.assertRaisesRegex(ValueError,'Overtime'):self.store.action('review',{'id':sid,'status':'approved'})
  self.store.action('review',{'id':sid,'status':'approved','authorize_overtime':True})
 def test_actual_noncompliance_preserved(self):
  s=self.store.action('submit',self.shift('A','2025-01-07T09:00','2025-01-07T15:00'))['submissions'][-1]
  self.store.action('review',{'id':s['id'],'status':'approved'})
  p=self.shift('A','2025-01-07T09:00','2025-01-07T15:01');p['id']=s['id']
  a=self.store.action('actual',p)['submissions'][-1]['actual'];self.assertTrue(a['compliance']['blockers']);self.assertEqual(a['variance_minutes'],1)
 def test_revision_consent(self):
  s=self.store.action('submit',self.shift('A','2027-01-07T09:00','2027-01-07T10:00'))['submissions'][-1]
  p=self.shift('A','2027-01-07T10:00','2027-01-07T12:00');p['id']=s['id']
  r=self.store.action('revise',p)['submissions'][-1];self.assertEqual(r['status'],'revision_proposed');self.assertIn('09:00',r['original']['start'])
  r=self.store.action('revision_decision',{'id':s['id'],'decision':'accept'})['submissions'][-1];self.assertEqual(r['status'],'approved')
 def test_revision_decline(self):
  s=self.store.action('submit',self.shift('A','2027-01-07T09:00','2027-01-07T10:00'))['submissions'][-1]
  p=self.shift('A','2027-01-07T10:00','2027-01-07T12:00');p['id']=s['id']
  self.store.action('revise',p);self.store.action('revision_decision',{'id':s['id'],'decision':'decline'})
  self.assertEqual(self.store.state['submissions'][-1]['status'],'rejected')
class Floor(unittest.TestCase):
 def test_publish_monitor_check(self):
  with tempfile.TemporaryDirectory() as t:
   store=Store(Path(t)/'state.json');slot=store.state['demo_slot']
   with self.assertRaisesRegex(ValueError,'attendance'):store.action('plan',{'slot':slot,'duration':60})
   s=store.action('plan',{'slot':slot,'duration':60,'attendance_confirmed':True})
   self.assertEqual(s['draft']['duration'],60)
   s=store.action('publish',{'index':0,'acknowledge_shortage':True})
   p=monitor_payload(s,'kitchen',slot);self.assertTrue(p['assignments']);self.assertFalse(hourly_status(s,slot)['due'])
   self.assertTrue(all(set(x['roles'])<= {'initiator','assembly','grill','fryer'} for x in p['assignments']))
   self.assertEqual(p['status'],'awaiting_manager_check')
   s=store.action('floor_check',{'slot':slot,'revision_id':p['revision_id'],'confirmed':True});self.assertEqual(monitor_payload(s,'all',slot)['status'],'manager_checked')
 def test_manual_pin(self):
  with tempfile.TemporaryDirectory() as t:
   store=Store(Path(t)/'state.json');slot=store.state['demo_slot']
   s=store.action('plan',{'slot':slot,'locks':{'A':['assembly']}})
   self.assertTrue(all(any(a['worker']=='A' and a['roles']==['assembly'] for a in o['assignments']) for o in s['draft']['options']))
   with self.assertRaisesRegex(ValueError,'Pinned'):store.action('plan',{'slot':slot,'absent':['A'],'locks':{'A':['assembly']}})
if __name__=='__main__':unittest.main()
