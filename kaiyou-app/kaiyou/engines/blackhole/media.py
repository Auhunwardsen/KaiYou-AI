"""Local single-writer multimodal store. No downloaded code is executed."""
import argparse, hashlib, io, json, os, re, sqlite3, subprocess, tempfile, zipfile, zlib
from pathlib import Path, PurePosixPath
from contextlib import closing, contextmanager
CHUNK=1024*1024
TEXT={'.txt','.md','.py','.c','.cpp','.h','.js','.json','.html','.csv','.srt','.vtt','.java','.rs','.xml','.yaml','.sql'}
VIDEO={'.mp4','.mkv','.mov','.webm','.avi'}
IMAGE={'.jpg','.jpeg','.png','.webp','.gif','.bmp'}
class Store:
 def __init__(self,path,budget=150_000_000_000):
  self.path=Path(path); self.budget=budget; self.db=sqlite3.connect(path)
  self.db.executescript('''PRAGMA foreign_keys=ON; PRAGMA journal_mode=DELETE;
  CREATE TABLE IF NOT EXISTS blocks(hash BLOB PRIMARY KEY, codec INTEGER, data BLOB) WITHOUT ROWID;
  CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY,name TEXT UNIQUE,size INTEGER,digest BLOB,kind TEXT,metadata TEXT);
  CREATE TABLE IF NOT EXISTS refs(file INTEGER REFERENCES files(id),seq INTEGER,hash BLOB REFERENCES blocks(hash),PRIMARY KEY(file,seq)) WITHOUT ROWID;
  CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(name,body);'''); self.db.commit()
 @contextmanager
 def transaction(self):
  self.db.execute("SAVEPOINT hexbin_write")
  try:
   yield
  except BaseException:
   self.db.execute("ROLLBACK TO hexbin_write"); self.db.execute("RELEASE hexbin_write"); raise
  else: self.db.execute("RELEASE hexbin_write")
 def close(self): self.db.close()
 def __enter__(self): return self
 def __exit__(self,*a): self.close()
 def usage(self): return self.db.execute('PRAGMA page_count').fetchone()[0]*self.db.execute('PRAGMA page_size').fetchone()[0]
 def add(self,name,stream,limit=8*1024**3,metadata=None):
  if not name or '\x00' in name: raise ValueError('invalid name')
  ext=Path(name).suffix.lower(); kind='text' if ext in TEXT else 'video' if ext in VIDEO else 'image' if ext in IMAGE else 'binary'
  h=hashlib.sha256(); total=0; sample=bytearray(); refs=[]
  with self.transaction():
   if self.db.execute('SELECT 1 FROM files WHERE name=?',(name,)).fetchone(): raise ValueError('name already exists; use a versioned name')
   for seq,b in enumerate(iter(lambda:stream.read(CHUNK),b'')):
    total+=len(b)
    if total>limit: raise ValueError('input limit')
    h.update(b); key=hashlib.sha256(b).digest(); refs.append((seq,key))
    if kind=='text' and len(sample)<256*1024: sample.extend(b[:256*1024-len(sample)])
    if not self.db.execute('SELECT 1 FROM blocks WHERE hash=?',(key,)).fetchone():
     c=zlib.compress(b,6); tag=int(len(c)<len(b)); self.db.execute('INSERT INTO blocks VALUES(?,?,?)',(key,tag,c if tag else b))
    if self.usage()>self.budget: raise ValueError('storage budget')
   meta=json.dumps(metadata or {},ensure_ascii=False)
   ident=self.db.execute('INSERT INTO files(name,size,digest,kind,metadata) VALUES(?,?,?,?,?)',(name,total,h.digest(),kind,meta)).lastrowid
   self.db.executemany('INSERT INTO refs VALUES(?,?,?)',((ident,s,k) for s,k in refs))
   self.db.execute('INSERT INTO search(rowid,name,body) VALUES(?,?,?)',(ident,name,sample.decode('utf-8','replace')+' '+meta))
   if self.usage()>self.budget: raise ValueError('storage budget')
  return ident
 def add_file(self,path,name=None):
  p=Path(path); meta={}; ext=p.suffix.lower()
  if ext in VIDEO|IMAGE:
   try:
    r=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration:stream=codec_name,width,height,codec_type','-of','json',str(p.resolve())],capture_output=True,timeout=15,check=True);meta=json.loads(r.stdout)
   except (OSError,subprocess.SubprocessError,ValueError): pass
  with p.open('rb') as f:return self.add(name or p.name,f,metadata=meta)
 def import_zip(self,path,limit=8*1024**3,prefix=None):
  with self.transaction(), zipfile.ZipFile(path) as z:
   entries=[i for i in z.infolist() if not i.is_dir()]
   if len(entries)>10000 or sum(i.file_size for i in entries)>limit:raise ValueError('ZIP limits')
   names=set()
   for i in entries:
    p=PurePosixPath(i.filename.replace('\\','/'))
    if p.is_absolute() or '..' in p.parts or ':' in i.filename or p.as_posix() in names or (i.external_attr>>16)&0o170000==0o120000:raise ValueError('unsafe ZIP entry')
    names.add(p.as_posix())
   for i in entries:
    with z.open(i) as f:self.add((prefix or Path(path).name)+'/'+PurePosixPath(i.filename.replace('\\','/')).as_posix(),f,limit=i.file_size)
 def find(self,q,limit=10):
  terms=re.findall(r'\w+',q)[:20]
  if not terms:return []
  return [dict(id=r[0],name=r[1],kind=r[2],size=r[3],snippet=r[4]) for r in self.db.execute("SELECT f.id,f.name,f.kind,f.size,snippet(search,1,'[',']','…',24) FROM search JOIN files f ON f.id=search.rowid WHERE search MATCH ? ORDER BY bm25(search) LIMIT ?",(' OR '.join('"'+t+'"' for t in terms),min(100,max(1,limit))))]
 def annotate(self,ident,text):
  if len(text)>256*1024:raise ValueError('annotation limit')
  with self.transaction():
   if not self.db.execute('SELECT 1 FROM files WHERE id=?',(ident,)).fetchone():raise KeyError(ident)
   self.db.execute('UPDATE search SET body=body||? WHERE rowid=?',('\n'+text,ident))
   if self.usage()>self.budget:raise ValueError('storage budget')
 def restore(self,ident,destination):
  row=self.db.execute('SELECT size,digest FROM files WHERE id=?',(ident,)).fetchone()
  if row is None:raise KeyError(ident)
  dest=Path(destination)
  if dest.resolve()==self.path.resolve() or str(dest.resolve()).startswith(str(self.path.resolve())+'-'):raise ValueError('protected database path')
  h=hashlib.sha256(); n=0; tmp=None
  try:
   with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as f:
    tmp=Path(f.name)
    for key,tag,data in self.db.execute('SELECT b.hash,b.codec,b.data FROM refs r JOIN blocks b ON b.hash=r.hash WHERE r.file=? ORDER BY r.seq',(ident,)):
     if tag==1:
      d=zlib.decompressobj(); b=d.decompress(data,CHUNK+1)
      if not d.eof or d.unused_data or len(b)>CHUNK:raise ValueError('bad block')
     elif tag==0:
      if len(data)>CHUNK:raise ValueError("oversized block")
      b=data
     else:raise ValueError('unknown codec')
     if hashlib.sha256(b).digest()!=key:raise ValueError('block integrity')
     h.update(b);n+=len(b);f.write(b)
    if (n,h.digest())!=row:raise ValueError('file integrity')
    f.flush();os.fsync(f.fileno())
   os.replace(tmp,dest)
  finally:
   if tmp and tmp.exists():tmp.unlink()
 def stats(self):
  return dict(database_bytes=self.usage(),logical_bytes=self.db.execute('SELECT coalesce(sum(size),0) FROM files').fetchone()[0],unique_blocks=self.db.execute('SELECT count(*) FROM blocks').fetchone()[0],files=self.db.execute('SELECT count(*) FROM files').fetchone()[0])
def main():
 p=argparse.ArgumentParser();p.add_argument('--db',default='memory.hxm');p.add_argument('--budget',type=int,default=150_000_000_000);s=p.add_subparsers(dest='cmd',required=True)
 for cmd,args in [('import',['path']),('search',['query']),('restore',['id','output']),('annotate',['id','text']),('stats',[])]:
  a=s.add_parser(cmd)
  for x in args:a.add_argument(x,type=int if x=='id' else str)
 a=p.parse_args()
 with Store(a.db,a.budget) as m:
  if a.cmd=='import':
   path=Path(a.path)
   if path.is_dir():
    for f in sorted(path.rglob('*')):
     if f.is_file() and not f.is_symlink() and f.resolve()!=m.path.resolve():m.add_file(f,path.name+'/'+f.relative_to(path).as_posix())
   elif path.suffix.lower()=='.zip':m.import_zip(path)
   else:m.add_file(path)
   print(m.stats())
  elif a.cmd=='search':print(json.dumps(m.find(a.query),indent=2))
  elif a.cmd=='restore':m.restore(a.id,a.output)
  elif a.cmd=='annotate':m.annotate(a.id,a.text)
  else:print(m.stats())
if __name__=='__main__':main()
