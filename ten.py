from fixture import *
from compact import compact
with tempfile.TemporaryDirectory() as d:
    path=Path(d);log=path/'data.aof'
    sp.run([sys.executable,'veknori.py','build','database.vkn',path/'db'],check=True)
    with start(path) as p:
        def worker(i):
            with connect(p) as s:
                for j in range(0,125000,100):
                    w,a,r,b=batch(i,j)
                    check(s,w,a);check(s,r,b)
        begin=time.perf_counter()
        with ThreadPoolExecutor(4) as pool:
            for n in range(10):
                list(pool.map(worker,range(4)))
                print(n+1,'million operations verified, seconds',time.perf_counter()-begin,flush=True)
    before=log.stat().st_size;t=time.perf_counter()
    assert compact(log)==500000
    print('compact bytes',before,log.stat().st_size,'seconds',time.perf_counter()-t)
    with start(path) as p,connect(p) as s:
        for i in range(4):
            for j in range(0,125000,100):
                _,_,r,b=batch(i,j);check(s,r,b)
        print('PASS post-compaction restart verified 500000')
