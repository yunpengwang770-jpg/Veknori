from fixture import *
with tempfile.TemporaryDirectory() as d:
    exe=Path(d)/'compute'
    sp.run([sys.executable,'veknori.py','build','compute.vkn',exe],check=True)
    def run(n,w):return int(sp.check_output([exe],input=f'{n} {w}',text=True))
    for n in [0,1,10003]:
        for w in [1,4,8]:
            assert run(n,w)==sum((i*i%7919*31+17)%1009 for i in range(n))
    bad=Path(d)/'bad.vkn'
    bad.write_text('fn bad i:int -> int i load.p.int end fn main -> int 8 2 parallel.bad end')
    assert 'shared state' in sp.run([sys.executable,'veknori.py','check',bad],capture_output=True,text=True).stderr
    print('PASS uneven slices, empty range, shared pool rejected')
    ref=None
    for w in [1,4,4,1,1,4]:
        t=time.perf_counter();x=run(100000000,w);dt=time.perf_counter()-t
        if ref is None:ref=x
        assert ref==x
        print(json.dumps(dict(workers=w,sum=x,seconds=dt)))
