from fixture import *
from compact import compact
with tempfile.TemporaryDirectory() as d:
    path=Path(d);log=path/'data.aof'
    sp.run([sys.executable,'veknori.py','build','database.vkn',path/'db'],check=True)
    with start(path) as p,connect(p) as s:
        try:compact(log)
        except BlockingIOError:pass
        else:raise AssertionError('active log')
        check(s,wire('MSET','a','0','b','0'),b'+OK\r\n')
        gate=threading.Barrier(6)
        def race(i):
            with connect(p) as c:
                f=c.makefile('rb')
                gate.wait(10)
                for j in range(2000):
                    if i<3:
                        v=str(i*2000+j)
                        c.sendall(wire('MSET','ab'[i%2],v,'ba'[i%2],v))
                        assert f.readline()==b'+OK\r\n'
                    else:
                        c.sendall(wire('MGET','a','b'))
                        assert f.readline()==b'*2\r\n'
                        size=f.readline();v=f.readline()
                        assert size.startswith(b'$') and f.readline()==size and f.readline()==v and v.strip().isdigit()
        with ThreadPoolExecutor(6) as pool:list(pool.map(race,range(6)))
        check(s,wire('MSET','a','end','b','end'),b'+OK\r\n')
        check(s,wire('MSET','a','bad','x'*65,'bad'),b'-ERR invalid arguments\r\n')
        check(s,wire('MGET','a','b'),b'*2\r\n'+bulk('end')*2)
        check(s,wire('SET','tmp','v','PX',100),b'+OK\r\n')
    with log.open('ab') as f:f.write(b'T a broken b')
    time.sleep(.15)
    for _ in range(2):
        with start(path) as p,connect(p) as s:
            check(s,wire('MGET','a','b'),b'*2\r\n'+bulk('end')*2)
            check(s,wire('GET','tmp'),b'$-1\r\n')
        assert compact(log)==2
    print('PASS 6000 MSET 6000 MGET reversed lock order; invalid key; active log refused; truncated transaction; TTL; recovery before and after compaction')
    with start(path) as p,connect(p) as s,connect(p) as other:
        ok=b'+OK\r\n';queued=b'+QUEUED\r\n'
        check(s,wire('MULTI')+wire('SET','a','new')+wire('DEL','b'),ok+queued*2)
        check(other,wire('MGET','a','b'),b'*2\r\n'+bulk('end')*2)
        check(s,wire('EXEC'),b'*2\r\n+OK\r\n:1\r\n')
        check(s,wire('MULTI')+wire('DEL','a')+wire('DISCARD'),ok+queued+ok)
        check(s,wire('MULTI')+wire('DEL','a')+wire('GET','a')+wire('EXEC'),ok+queued+b'-ERR transaction requires up to eight SET or DEL\r\n-EXECABORT invalid transaction\r\n')
        check(s,wire('MULTI')+wire('DEL','a'),ok+queued)
    for _ in range(2):
        with start(path) as p,connect(p) as s:
            check(s,wire('MGET','a','b'),b'*2\r\n'+bulk('new')+b'$-1\r\n')
        assert compact(log)==1
    print('PASS MULTI isolation EXEC DISCARD invalid batch abort disconnect rollback replay compact')
