import unittest,tempfile,json
from pathlib import Path
from operations import backup,restore,Metrics
from server import Store
class OperationsTests(unittest.TestCase):
 def test_backup_restore_and_no_overwrite(self):
  with tempfile.TemporaryDirectory() as temp:
   p=Path(temp);s=Store(p/'source.json');s.save()
   digest=backup(p/'source.json',p/'backup.json')
   self.assertEqual(restore(p/'backup.json',p/'restored.json'),digest)
   self.assertEqual((p/'source.json').read_bytes(),(p/'restored.json').read_bytes())
   with self.assertRaises(FileExistsError):restore(p/'backup.json',p/'restored.json')
 def test_corrupted_backup(self):
  with tempfile.TemporaryDirectory() as temp:
   p=Path(temp);s=Store(p/'source.json');s.save();backup(p/'source.json',p/'backup.json')
   (p/'backup.json').write_text('{}')
   with self.assertRaisesRegex(ValueError,'checksum'):restore(p/'backup.json',p/'restored.json')
   self.assertFalse((p/'restored.json').exists())
 def test_metrics(self):
  m=Metrics();m.record(200,.01,'plan');m.record(400,.03);s=m.snapshot()
  self.assertEqual(s['requests'],2);self.assertEqual(s['mean_response_ms'],20);self.assertEqual(s['successful_actions'],{'plan':1})
if __name__=='__main__':unittest.main()
