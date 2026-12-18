"""Blackhole: bounded local learning, media evidence, and verified recipe promotion."""
import argparse, hashlib, json, math, os, re, sqlite3, subprocess, sys, tempfile, time, zipapp
from pathlib import Path
from genesis import Genesis, run

IMAGE={'.png','.jpg','.jpeg','.webp','.bmp','.tiff'}
VIDEO={'.mp4','.mkv','.mov','.webm','.avi'}

def tokens(s): return set(re.findall(r'\w+',s.casefold()))
def relevance(query,text):
    q=tokens(query); return len(q & tokens(text))/max(1,len(q))
def valid_trial(score,size,seconds):
    return all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) for x in (score,size,seconds)) and 0<=score<=1 and size>=0 and seconds>=0

def compile_self(destination):
    """Build local source into a zipapp; no downloaded code is executed."""
    dest=Path(destination).resolve()
    if dest.exists(): raise FileExistsError(dest)
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        for p in Path(__file__).resolve().parent.glob('*.py'):
            if not p.name.startswith('test_'):
                source=p.read_bytes(); compile(source,p.name,'exec'); (root/p.name).write_bytes(source)
        (root/'__main__.py').write_text('from blackhole import main\nmain()\n')
        zipapp.create_archive(root,dest,compressed=True)
    return hashlib.sha256(dest.read_bytes()).hexdigest()

class Blackhole(Genesis):
    def __init__(self,root):
        super().__init__(root)
        self.state.executescript('CREATE TABLE IF NOT EXISTS evidence(digest TEXT, source TEXT, text TEXT, PRIMARY KEY(digest,source)); CREATE TABLE IF NOT EXISTS recipes(skill TEXT, version TEXT, recipe TEXT, score REAL, bytes INTEGER, seconds REAL, PRIMARY KEY(skill,version));')
    def promote(self,skill,version,recipe,score,size,seconds):
        if not valid_trial(score,size,seconds) or score<1: return False
        encoded=json.dumps(recipe,sort_keys=True,allow_nan=False)
        with self.state:
            old=self.state.execute('SELECT score,bytes,seconds FROM recipes WHERE skill=? AND version=?',(skill,version)).fetchone()
            if old and (-score,size,seconds)>=(-old[0],old[1],old[2]):return False
            self.state.execute('INSERT OR REPLACE INTO recipes VALUES(?,?,?,?,?,?)',(skill,version,encoded,score,size,seconds))
        return True
    def analyze(self,path):
        p=Path(path)
        if p.is_symlink() or not p.is_file() or p.stat().st_size>512*1024**2: return None
        suffix=p.suffix.lower(); tools=self.info['tools']; notes=[]
        if suffix not in IMAGE|VIDEO:return None
        h=hashlib.sha256()
        with p.open('rb') as f:
            for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
        key=h.hexdigest(); source=str(p.resolve())
        if self.state.execute('SELECT 1 FROM evidence WHERE digest=? AND source=?',(key,source)).fetchone():return None
        if 'ffprobe' in tools:
            notes.append(run([tools['ffprobe']['path'],'-v','error','-show_entries','format=duration:stream=codec_name,width,height','-of','json',source],20).stdout[:8000])
        if 'tesseract' in tools:
            if suffix in IMAGE:notes.append(run([tools['tesseract']['path'],source,'stdout'],30).stdout[:16000])
            elif 'ffmpeg' in tools:
                with tempfile.TemporaryDirectory(dir=self.root) as d:
                    frame=Path(d)/'frame.png'
                    for sec in (0,2,5):
                        if frame.exists():frame.unlink()
                        run([tools['ffmpeg']['path'],'-nostdin','-v','error','-ss',str(sec),'-i',source,'-frames:v','1','-vf','scale=640:-2','-threads','1',str(frame)],30)
                        if frame.exists():notes.append(f'{sec}s: '+run([tools['tesseract']['path'],str(frame),'stdout'],30).stdout[:4000])
        if not notes:return None
        with self.state:self.state.execute('INSERT INTO evidence VALUES(?,?,?)',(key,source,'\n'.join(notes)))
        return source
    def recall(self,query):
        result=super().recall(query)
        rows=self.state.execute('SELECT source,text FROM evidence LIMIT 10000').fetchall()
        result['media_evidence']=[{'source':s,'text':t,'score':relevance(query,t)} for s,t in sorted(rows,key=lambda r:relevance(query,r[1]),reverse=True)[:5] if relevance(query,t)>0]
        return result
    def cycle(self):
        result=super().cycle()
        if result.get('skipped'):return result
        result['media_analysis']=[]
        for p in list(self.inbox.rglob('*'))[:100]:
            try:
                x=self.analyze(p)
                if x:result['media_analysis'].append(x)
            except (OSError,ValueError,subprocess.SubprocessError) as e:result['media_analysis'].append({'error':str(e),'source':str(p)})
        result['applications']=self.info['tools']
        return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',default='blackhole_workspace');p.add_argument('command',choices=['bootstrap','cycle','start','recall','build']);p.add_argument('args',nargs='*');p.add_argument('--interval',type=int,default=60);a=p.parse_args()
    if a.command=='build':print(compile_self(a.args[0]));return
    g=Blackhole(a.root)
    try:
        if a.command=='bootstrap':print(json.dumps(g.info))
        elif a.command=='recall':print(json.dumps(g.recall(' '.join(a.args))))
        elif a.command=='cycle':print(json.dumps(g.cycle()))
        else:
            while True:print(json.dumps(g.cycle()),flush=True);time.sleep(max(10,a.interval))
    except KeyboardInterrupt:pass
    finally:g.close()
if __name__=='__main__':main()
