import sys,tempfile,subprocess as sp,socket,threading,time,os,platform,json,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
if not __debug__:raise RuntimeError("Use Python without -O")
root=Path(__file__).resolve().parent
os.chdir(root)
def wire(*a):
    return ('*%d\r\n'%len(a)+''.join('$%d\r\n%s\r\n'%(len(str(x)),x) for x in a)).encode()
def bulk(v):return ('$%d\r\n%s\r\n'%(len(v),v)).encode()
def connect(port):
    s=socket.create_connection(('127.0.0.1',port),timeout=30)
    s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    return s
def check(s,data,expected):
    s.sendall(data)
    got=s.recv(len(expected),socket.MSG_WAITALL)
    if got!=expected:raise AssertionError((got[:80],expected[:80]))
@contextmanager
def start(folder,redis=None):
    if redis:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        command=[redis,'--port',str(port),'--bind','127.0.0.1','--appendonly','yes','--appendfsync','everysec','--save','','--auto-aof-rewrite-percentage','0']
    else:command=[str(folder/'db')]
    proc=sp.Popen(command,cwd=folder,stdout=sp.PIPE,text=True,env=dict(os.environ,VEKNORI_LOG='data.aof'))
    try:
        if redis:
            for line in proc.stdout:
                if 'Ready to accept connections' in line:break
            else:raise RuntimeError('Redis failed to start')
        else:port=int(proc.stdout.readline())
        yield port
    finally:
        if proc.poll() is None:proc.kill()
        proc.wait();proc.stdout.close()
def functional(folder):
    with start(folder) as p:
        with connect(p) as s:
            def query(expected,*a):check(s,wire(*a),expected)
            query(b'+PONG\r\n','PING')
            query(b'$-1\r\n','GET','absent')
            query(b'+OK\r\n','SET','a','one')
            query(b':-1\r\n','PTTL','a')
            query(b':1\r\n','PEXPIRE','a',80)
            time.sleep(.12)
            query(b':-2\r\n','PTTL','a')
            query(b'+OK\r\n','SET','a','two','PX',80)
            query(b'+OK\r\n','SET','a','three')
            query(b'+OK\r\n','SET','b','gone')
            query(b':1\r\n','DEL','b')
            query(b':0\r\n','DEL','b')
            query(b'-ERR invalid arguments\r\n','SET','x','v','PX',0)
            query(b'+OK\r\n','SET','race','v')
            gate=threading.Barrier(8)
            def race(i):
                with connect(p) as c:
                    gate.wait(10);c.sendall(wire('DEL','race'));return c.recv(4,socket.MSG_WAITALL)
            with ThreadPoolExecutor(8) as pool:
                assert sorted(pool.map(race,range(8)))==[b':0\r\n']*7+[b':1\r\n']
            query(b'+OK\r\n','SET','timer','gone','PX',150)
            query(b'+OK\r\n','SET','keep','v','PX',60000)
    time.sleep(.2)
    with open(folder/'data.aof','ab') as f:f.write(b'0 truncated')
    with start(folder) as p,connect(p) as c:
        for k,v in [('a','three'),('b',None),('race',None),('timer',None),('keep','v')]:
            check(c,wire('GET',k),bulk(v) if v else b'$-1\r\n')
        check(c,wire('SET','new','ok'),b'+OK\r\n')
    with start(folder) as p,connect(p) as c:check(c,wire('GET','new'),bulk('ok'))
    print('PASS TTL overwrite DEL collision(8 clients) SIGKILL restart expiry truncated tail second restart',flush=True)
def batch(worker,j):
    pairs=[('k%d-%06d'%(worker,i),'value%08d'%(worker*125000+i)) for i in range(j,j+100)]
    return (b''.join(wire('SET',k,v) for k,v in pairs),b'+OK\r\n'*100,
            b''.join(wire('GET',k) for k,v in pairs),b''.join(bulk(v) for k,v in pairs))
def benchmark(folder,redis):
    name='Redis' if redis else 'Veknori'
    with start(folder,redis) as p:
        gate=threading.Barrier(5)
        def worker(i):
            with connect(p) as s:
                gate.wait(30)
                for j in range(0,125000,100):
                    w,a,r,b=batch(i,j);check(s,w,a);check(s,r,b)
            return time.perf_counter()
        with ThreadPoolExecutor(4) as pool:
            jobs=[pool.submit(worker,i) for i in range(4)]
            begin=time.perf_counter();gate.wait(30)
            elapsed=max(job.result() for job in jobs)-begin
        print(json.dumps(dict(engine=name,writes=500000,reads=500000,clients=4,pipeline=100,seconds=elapsed,ops_s=round(1000000/elapsed))),flush=True)
    begin=time.perf_counter()
    with start(folder,redis) as p,connect(p) as s:
        ready=time.perf_counter()-begin
        for i in range(4):
            for j in range(0,125000,100):
                _,_,r,b=batch(i,j);check(s,r,b)
        print(json.dumps(dict(engine=name,restart_s=ready,verified_after_kill=500000)),flush=True)
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    print(platform.platform(),sys.version,sp.check_output(['clang','--version'],text=True).splitlines()[0])
    sp.run([sys.executable,'veknori.py','build','database.vkn',folder/'db'],check=True)
    for file in ['veknori.py','database.vkn','store.h','index.vkn','pages.h','verify.py']:
        print(file,hashlib.sha256(Path(file).read_bytes()).hexdigest())
    with tempfile.TemporaryDirectory() as tests:
        path=Path(tests);(path/'db').symlink_to(folder/'db');functional(path)
    benchmark(folder,None)
    if len(sys.argv)>1:
        redis=str(Path(sys.argv[1]).resolve())
        print(sp.check_output([redis,'--version'],text=True))
        with tempfile.TemporaryDirectory() as other:benchmark(Path(other),redis)
