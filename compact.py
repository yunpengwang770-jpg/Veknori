"""Offline only. Refuse active logs, preserve absolute deadlines."""
import fcntl,os,tempfile,time,sys
from pathlib import Path
def compact(path):
    path=Path(path)
    with path.open('rb') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if not os.path.samestat(os.fstat(f.fileno()),path.stat()):raise ValueError('log changed')
        now=time.time_ns()//1000000
        live={}
        for line in f:
            if not line.endswith(b'\n'):break
            parts=line.split()
            if parts[0]==b'X':
                if (len(parts)-1)%3:raise ValueError('incomplete transaction')
                for i in range(1,len(parts),3):
                    op,k,v=parts[i:i+3]
                    if op==b'S':live[k]=(0,v)
                    elif op==b'D':live.pop(k,None)
                    else:raise ValueError('bad transaction')
            elif parts[0]==b'T':
                _,k,v,k2,v2=parts;live[k]=(0,v);live[k2]=(0,v2)
            else:
                d,k,v=parts;d=int(d)
                if d and d<=now:live.pop(k,None)
                else:live[k]=(d,v)
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as out:
            for k,(d,v) in live.items():out.write(b'%d %s %s\n'%(d,k,v))
            out.flush();os.fsync(out.fileno())
            os.replace(out.name,path)
        return len(live)
if __name__=='__main__':print(compact(sys.argv[1]))
