"""Local service operations: health checks, aggregate counters and durable backup."""
from pathlib import Path
import argparse,hashlib,json,os,tempfile,threading,time
from collections import Counter

def verify_state(data):
    required={'crew','submissions','policy','history'}
    if not isinstance(data,dict) or not required<=data.keys():raise ValueError('invalid state schema')
    if not isinstance(data['crew'],list) or not isinstance(data['submissions'],list) or not isinstance(data['policy'],dict) or not isinstance(data['history'],list):raise ValueError('invalid state types')
    from workplace import validate_crew
    validate_crew(data['crew'])
    return data

def atomic_write_new(path,content):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    # Exclusive file creation: never overwrite existing snapshot or destination.
    with p.open('xb') as f:
        try:f.write(content);f.flush();os.fsync(f.fileno())
        except Exception:p.unlink(missing_ok=True);raise

def backup(source,destination):
    source=Path(source);destination=Path(destination)
    raw=source.read_bytes();verify_state(json.loads(raw))
    digest=hashlib.sha256(raw).hexdigest()
    if destination.exists() or destination.with_suffix(destination.suffix+'.sha256').exists():raise FileExistsError('backup destination exists')
    atomic_write_new(destination,raw)
    atomic_write_new(destination.with_suffix(destination.suffix+'.sha256'),(digest+'\n').encode())
    return digest

def restore(source,destination):
    source=Path(source)
    raw=source.read_bytes();expected=source.with_suffix(source.suffix+'.sha256').read_text().strip()
    if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('backup checksum mismatch')
    verify_state(json.loads(raw));atomic_write_new(destination,raw)
    return expected

class Metrics:
    def __init__(self):self.lock=threading.Lock();self.started=time.monotonic();self.counts=Counter();self.total_ms=0;self.actions=Counter()
    def record(self,status,elapsed,action=None):
        with self.lock:
            self.counts[str(status)]+=1;self.total_ms+=elapsed*1000
            if action:self.actions[action]+=1
    def snapshot(self):
        with self.lock:
            total=sum(self.counts.values())
            return {'uptime_seconds':round(time.monotonic()-self.started,2),'requests':total,'status_counts':dict(self.counts),'mean_response_ms':round(self.total_ms/max(total,1),3),'successful_actions':dict(self.actions)}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('operation',choices=['backup','restore']);p.add_argument('source');p.add_argument('destination');a=p.parse_args()
    try:print((backup if a.operation=='backup' else restore)(a.source,a.destination))
    except (ValueError,OSError) as e:p.exit(1,str(e)+'\n')
