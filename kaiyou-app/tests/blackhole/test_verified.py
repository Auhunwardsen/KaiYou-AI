import unittest,tempfile,zipfile,io
from pathlib import Path
from autonomous import Memory
class Verified(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory(); self.root=Path(self.t.name); self.m=Memory(self.root/'db'); self.inbox=self.root/'inbox';self.inbox.mkdir()
 def tearDown(self):self.m.close();self.t.cleanup()
 def archive(self,entries):
  p=self.inbox/'media.zip'
  with zipfile.ZipFile(p,'w') as z:
   for name,data in entries:z.writestr(name,data)
  return p
 def test_watch_zip(self):
  self.archive([('code.py','motor PWM'),('photo.png',b'abc')]);self.assertEqual(len(self.m.scan(self.inbox)),1);self.assertEqual(self.m.scan(self.inbox),[]);self.assertEqual(self.m.stats()['files'],2);self.assertTrue(self.m.recall('PWM')['evidence']);self.assertEqual(self.m.audit()['files'],2)
 def test_atomic_zip(self):
  p=self.archive([('a.txt','a'),('b.txt','b')]);self.m.add('media.zip/b.txt',io.BytesIO(b'old'));self.assertRaises(ValueError,self.m.import_zip,p);self.assertEqual(self.m.stats()['files'],1)
 def test_alias_zip(self):
  p=self.archive([('a/b.txt','a'),('a\\b.txt','b')]);self.assertRaises(ValueError,self.m.import_zip,p);self.assertEqual(self.m.stats()['files'],0)
 def test_audit_corrupt(self):
  self.m.add('a',io.BytesIO(b'a'));self.m.db.execute("UPDATE blocks SET data=x'62'");self.m.db.commit();self.assertRaises(ValueError,self.m.audit)
 def test_audit_empty(self):
  self.m.add('empty',io.BytesIO(b''));self.assertEqual(self.m.audit()['files'],1)
 def test_zip_versions(self):
  p=self.archive([('a.txt','first')]);self.m.absorb(p);self.archive([('a.txt','second')]);self.m.absorb(p);self.assertEqual(self.m.stats()['files'],2)
