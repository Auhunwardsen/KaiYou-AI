import unittest,tempfile,shutil
from pathlib import Path
from genesis import Genesis,discover,policy
class GenesisTests(unittest.TestCase):
 def test_discovery(self):
  with tempfile.TemporaryDirectory() as d:
   i=discover(d);self.assertGreater(i['threads'],0);self.assertGreater(i['disk_total'],0)
 def test_unknown(self):
  self.assertFalse(policy(dict(available_ram=None,cpu_load=None,disk_free=10**10,threads=8))['experiment'])
 def test_busy(self):
  self.assertFalse(policy(dict(available_ram=10**10,cpu_load=90,disk_free=10**10,threads=8))['experiment'])
 def test_budget(self):
  self.assertEqual(policy(dict(available_ram=10**10,cpu_load=0,disk_free=10**10,threads=8))['budget'],2500000000)
 @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'media tools absent')
 def test_real_learning(self):
  with tempfile.TemporaryDirectory() as d:
   g=Genesis(d);g.policy['experiment']=True
   try:
    r=g.learn();self.assertTrue(r['selected']);self.assertEqual(len(r['trials']),2);self.assertTrue(all(x['valid'] for x in r['trials']));self.assertEqual(g.learn()['trials'],[])
   finally:g.close()
   g=Genesis(d)
   try:self.assertIsNotNone(g.recipe())
   finally:g.close()
