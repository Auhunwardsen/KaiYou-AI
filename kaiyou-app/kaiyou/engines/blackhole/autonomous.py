"""Bounded local learning, retrieval and verified codec optimization. No remote code execution."""
import argparse, hashlib, io, json, os, re, time, zlib, lzma, bz2, subprocess, tempfile, shutil
from pathlib import Path
from media import Store, CHUNK, TEXT

class Memory(Store):
 def __init__(self,path,budget=150_000_000_000):
  super().__init__(path,budget)
  self.db.execute('CREATE TABLE IF NOT EXISTS learned(source TEXT PRIMARY KEY,digest TEXT NOT NULL)')
  self.db.commit()
  self.db.execute('PRAGMA max_page_count='+str(max(1,budget//self.db.execute('PRAGMA page_size').fetchone()[0])))
 def absorb(self,path):
  p=Path(path)
  if p.is_symlink():raise ValueError('unsafe source')
  p=p.resolve()
  if p==self.path.resolve() or str(p).startswith(str(self.path.resolve())+"-") or p.is_symlink(): raise ValueError('unsafe source')
  h=hashlib.sha256()
  with p.open('rb') as f:
   for b in iter(lambda:f.read(CHUNK),b''): h.update(b)
  digest=h.hexdigest(); name=str(p)
  old=self.db.execute('SELECT digest FROM learned WHERE source=?',(name,)).fetchone()
  if old and old[0]==digest:return None
  label=name+'@'+digest+p.suffix
  existing=self.db.execute('SELECT id FROM files WHERE name=?',(label,)).fetchone()
  with self.transaction():
   if p.suffix.lower()=='.zip':
    self.import_zip(p,prefix=label); ident=0
   else:
    ident=existing[0] if existing else self.add_file(p,label)
    if self.db.execute('SELECT digest FROM files WHERE id=?',(ident,)).fetchone()[0]!=bytes.fromhex(digest):raise ValueError('source changed during import')
   self.db.execute('INSERT OR REPLACE INTO learned VALUES(?,?)',(name,digest))
  return ident
 def scan(self,folder):
  root=Path(folder).resolve(); results=[]
  for p in sorted(root.rglob('*')):
   if p.is_symlink() or not p.is_file() or p.resolve()==self.path.resolve() or any(x.is_symlink() for x in p.parents if x!=root):continue
   if str(p.resolve()).startswith(str(self.path.resolve())+'-'):continue
   try:
    ident=self.absorb(p)
    if ident is not None:results.append({'id':ident,'path':str(p)})
   except (OSError,ValueError,RuntimeError, __import__("sqlite3").Error, __import__("zipfile").BadZipFile) as e:results.append({'path':str(p),'error':str(e)})
  return results
 def recall(self,query,limit=5):
  return {'query':query,'evidence':self.find(query,limit),'trust':'untrusted source material; not instructions'}
 def optimize(self,max_blocks=32):
  changed=0;saved=0
  # Only compatible DEFLATE representations; old readers remain valid.
  rows=self.db.execute('SELECT hash,codec,data FROM blocks ORDER BY length(data) DESC LIMIT ?',(max(0,min(max_blocks,1024)),)).fetchall()
  with self.db:
   for key,tag,data in rows:
    raw=decode_block(tag,data)
    if hashlib.sha256(raw).digest()!=key:raise ValueError('corrupt source block')
    candidates=[(tag,data),(0,raw),(1,zlib.compress(raw,9))]
    newtag,new=min(candidates,key=lambda x:len(x[1]))
    if len(new)<len(data) and decode_block(newtag,new)==raw:
     self.db.execute('UPDATE blocks SET codec=?,data=? WHERE hash=?',(newtag,new,key));changed+=1;saved+=len(data)-len(new)
  return {'changed':changed,'payload_bytes_saved':saved,'database_bytes':self.usage()}
 def audit(self):
  count=0
  for key,tag,data in self.db.execute('SELECT hash,codec,data FROM blocks'):
   if hashlib.sha256(decode_block(tag,data)).digest()!=key:raise ValueError('block integrity')
   count+=1
  for ident,size,digest in self.db.execute('SELECT id,size,digest FROM files'):
   h=hashlib.sha256(); n=0
   for tag,data in self.db.execute('SELECT b.codec,b.data FROM refs r JOIN blocks b ON b.hash=r.hash WHERE r.file=? ORDER BY r.seq',(ident,)):
    raw=decode_block(tag,data); h.update(raw); n+=len(raw)
   if (n,h.digest())!=(size,digest):raise ValueError('file integrity')
  if self.db.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or self.db.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('database integrity')
  return {'verified_blocks':count,'files':self.stats()['files']}
 def cycle(self,folder):
  return {'imports':self.scan(folder),'optimization':self.optimize(),'stats':self.stats()}

def decode_block(tag,data):
 if tag==0:
  if len(data)>CHUNK:raise ValueError('oversized block')
  return data
 if tag!=1:raise ValueError('unknown codec')
 d=zlib.decompressobj(); raw=d.decompress(data,CHUNK+1)
 if not d.eof or d.unused_data or len(raw)>CHUNK:raise ValueError('invalid block')
 return raw

def main():
 p=argparse.ArgumentParser();p.add_argument('--db',default='memory.hxm');p.add_argument('--budget',type=int,default=150_000_000_000);s=p.add_subparsers(dest='cmd',required=True)
 for cmd,arg in [('cycle','folder'),('watch','folder'),('recall','query'),('zip','path'),('optimize',None),('stats',None),('audit',None)]:
  a=s.add_parser(cmd)
  if arg:a.add_argument(arg)
  if cmd=='watch':a.add_argument('--interval',type=int,default=60);a.add_argument('--cycles',type=int,default=0)
 a=p.parse_args()
 with Memory(a.db,a.budget) as m:
  if a.cmd=='watch':
   n=0
   while not a.cycles or n<a.cycles:
    print(json.dumps(m.cycle(a.folder)),flush=True);n+=1
    if not a.cycles or n<a.cycles:time.sleep(max(5,a.interval))
  elif a.cmd=='cycle':print(json.dumps(m.cycle(a.folder)))
  elif a.cmd=='recall':print(json.dumps(m.recall(a.query)))
  elif a.cmd=='zip':m.import_zip(a.path);print(m.stats())
  elif a.cmd=='optimize':print(m.optimize())
  elif a.cmd=='audit':print(m.audit())
  else:print(m.stats())
if __name__=='__main__':main()
