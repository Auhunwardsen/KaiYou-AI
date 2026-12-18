"""Self-configuring local creative learning pilot. Only built-in experiments execute."""
import argparse, hashlib, json, os, platform, shutil, sqlite3, subprocess, tempfile, time
from pathlib import Path
from autonomous import Memory

TOOLS = {'ffmpeg':['-version'], 'ffprobe':['-version'], 'blender':['--version'], 'ollama':['--version'], 'tesseract':['--version']}

def run(args, timeout=30):
    return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors='replace', timeout=timeout, check=True)

def discover(root):
    root=Path(root); root.mkdir(parents=True,exist_ok=True)
    disk=shutil.disk_usage(root)
    info={'os':platform.system(),'architecture':platform.machine(),'cpu':platform.processor(),'threads':os.cpu_count() or 1,'disk_free':disk.free,'disk_total':disk.total,'ram':None,'available_ram':None,'cpu_load':None,'gpu':[],'tools':{},'network':None}
    try:
        import psutil
        m=psutil.virtual_memory(); info.update(ram=m.total,available_ram=m.available,cpu_load=psutil.cpu_percent(interval=.2))
        info['network']={k:v.speed for k,v in psutil.net_if_stats().items() if v.isup and v.speed>0}
    except ImportError: pass
    for name,args in TOOLS.items():
        exe=shutil.which(name)
        if not exe and name=='blender' and platform.system()=='Windows':
            base=Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Blender Foundation'
            exe=next((str(p) for p in sorted(base.glob('Blender*/blender.exe'),reverse=True)),None)
        if exe:
            try: info['tools'][name]={'path':str(Path(exe).resolve()),'version':run([exe,*args],10).stdout.splitlines()[0][:300]}
            except (OSError,subprocess.SubprocessError,IndexError): pass
    exe=shutil.which('nvidia-smi')
    if exe:
        try:
            for line in run([exe,'--query-gpu=name,memory.total,memory.free,utilization.gpu','--format=csv,noheader,nounits'],10).stdout.splitlines():
                name,total,free,load=line.rsplit(',',3);info['gpu'].append(dict(name=name.strip(),vram_mib=int(total),free_mib=int(free),load=int(load)))
        except (OSError,ValueError,subprocess.SubprocessError):pass
    return info

def policy(info):
    # Conservative when telemetry is unavailable; no invented bandwidth measurement.
    ready=info['available_ram'] is not None and info['available_ram']>=1024**3 and info['cpu_load'] is not None and info['cpu_load']<35 and info['disk_free']>=512*1024**2
    return {'experiment':ready,'threads':max(1,min(2,info['threads']//4)),'network_enabled':False,'budget':min(150_000_000_000,info['disk_free']//4),'reason':'resources available' if ready else 'busy or telemetry unavailable'}

class Genesis:
    def __init__(self,root):
        self.root=Path(root).resolve();self.root.mkdir(parents=True,exist_ok=True);self.inbox=self.root/'inbox';self.inbox.mkdir(exist_ok=True)
        self.info=discover(self.root);self.policy=policy(self.info)
        self.state=sqlite3.connect(self.root/'skills.sqlite');self.state.execute('CREATE TABLE IF NOT EXISTS trials(tool TEXT, version TEXT, recipe TEXT, seconds REAL, bytes INTEGER, valid INTEGER, PRIMARY KEY(tool,version,recipe))');self.state.commit()
    def close(self):self.state.close()
    def learn(self):
        if not self.policy['experiment']:return {'skipped':self.policy['reason']}
        tool=self.info['tools'].get('ffmpeg');probe=self.info['tools'].get('ffprobe')
        if not tool or not probe:return {'skipped':'FFmpeg and ffprobe not detected'}
        version=tool['version']+' '+probe['version'];results=[]
        # Lossless video candidates evaluated against a common decoded pixel hash.
        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            tmp=Path(tmp); source=tmp/'source.mkv'
            base=[tool['path'],'-nostdin','-v','error','-threads',str(self.policy['threads']),'-filter_threads','1','-y']
            run(base+['-f','lavfi','-i','testsrc2=size=128x96:rate=10','-t','1','-c:v','ffv1',str(source)])
            def digest(p):return run(base+['-i',str(p),'-map','0:v:0','-pix_fmt','yuv420p','-f','hash','-hash','sha256','-']).stdout.strip()
            expected=digest(source)
            for level in ('1','3'):
                if self.state.execute('SELECT 1 FROM trials WHERE tool=? AND version=? AND recipe=?',('ffmpeg',version,level)).fetchone():continue
                out=tmp/f'{level}.mkv';start=time.monotonic()
                try:
                    run(base+['-i',str(source),'-c:v','ffv1','-level',level,str(out)]);valid=int(digest(out)==expected);size=out.stat().st_size
                except (OSError,subprocess.SubprocessError):valid=0;size=0
                elapsed=time.monotonic()-start
                self.state.execute('INSERT INTO trials VALUES(?,?,?,?,?,?)',('ffmpeg',version,level,elapsed,size,valid));self.state.commit();results.append({'level':level,'valid':bool(valid),'bytes':size})
        return {'trials':results,'selected':self.recipe()}
    def recipe(self):
        t=self.info['tools']; version=t.get('ffmpeg',{}).get('version','')+' '+t.get('ffprobe',{}).get('version','')
        row=self.state.execute('SELECT recipe,bytes FROM trials WHERE tool=? AND version=? AND valid=1 ORDER BY bytes,seconds LIMIT 1',('ffmpeg',version)).fetchone()
        return {'codec':'ffv1','level':row[0],'benchmark_bytes':row[1]} if row else None
    def cycle(self):
        self.info=discover(self.root);self.policy=policy(self.info)
        if not self.policy['experiment']:return {'policy':self.policy,'skipped':True}
        with Memory(self.root/'memory.hxm',self.policy['budget']) as m:
            result=m.cycle(self.inbox)
        return {'policy':self.policy,'memory':result,'learning':self.learn()}
    def recall(self,query):
        with Memory(self.root/'memory.hxm') as m:return m.recall(query)
    def encode(self,source,destination):
        recipe=self.recipe()
        if not recipe:raise RuntimeError('no validated recipe')
        source=Path(source).resolve();destination=Path(destination).resolve()
        if destination.exists() or source==destination:raise ValueError('destination must be new')
        # Explicit video-only export; source untouched. No automatic destructive replacement.
        exe=self.info['tools']['ffmpeg']['path'];base=[exe,'-nostdin','-v','error','-threads','1']
        with tempfile.TemporaryDirectory(dir=destination.parent) as d:
            out=Path(d)/'output.mkv';run(base+['-i',str(source),'-map','0:v:0','-an','-c:v','ffv1','-level',recipe['level'],str(out)],120)
            def digest(p):return run(base+['-i',str(p),'-map','0:v:0','-f','hash','-hash','sha256','-'],120).stdout.strip()
            if digest(source)!=digest(out):raise ValueError('decoded video differs')
            with destination.open('xb') as f, out.open('rb') as s:shutil.copyfileobj(s,f)
        return str(destination)

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',default='hexbin_workspace');p.add_argument('command',choices=['bootstrap','start','cycle','recall','encode']);p.add_argument('args',nargs='*');p.add_argument('--interval',type=int,default=60);a=p.parse_args();g=Genesis(a.root)
    try:
        if a.command=='bootstrap':print(json.dumps({'hardware':g.info,'policy':g.policy},indent=2))
        elif a.command=='recall':print(json.dumps(g.recall(' '.join(a.args))))
        elif a.command=='encode':print(g.encode(*a.args))
        elif a.command=='cycle':print(json.dumps(g.cycle()))
        else:
            while True:
                print(json.dumps(g.cycle()),flush=True);time.sleep(max(10,a.interval))
    except KeyboardInterrupt:pass
    finally:g.close()
if __name__=='__main__':main()
