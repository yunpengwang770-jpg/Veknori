"""Installed CLI acceptance on Windows, Linux and macOS."""
from pathlib import Path
import subprocess as sp,sys,os,tempfile,shutil,json,random,csv
cli=sys.argv[1] if len(sys.argv)>1 else 'veknori'
root=Path(__file__).resolve().parents[1]
if not __debug__:raise RuntimeError('assertions required')
def run(*args,data='',fail=False):
    p=sp.run([cli,*args],input=data,capture_output=True,encoding='utf8',timeout=60)
    if bool(p.returncode)!=fail:raise AssertionError((args,p.stdout,p.stderr))
    return p.stderr if fail else p.stdout
from contextlib import contextmanager

@contextmanager
def workspace():
    previous=Path.cwd()
    with tempfile.TemporaryDirectory() as temp:
        try:
            yield temp
        finally:
            os.chdir(previous)

with workspace() as temp:
    os.chdir(temp)
    print(run('--version').strip())
    run('init','demo')
    assert json.loads(run('test','demo'))['passed']==2
    print('PASS project creation and tests')
    os.chdir('demo')
    Path('discount.vkn').write_text('fn half x:int -> int [x / 2] end')
    run('add','discount.vkn')
    Path('main.vkn').write_text('use deps/discount\nfn main -> int read @half end')
    assert run('run',data='100')=='50\n'
    run('deps')
    Path('deps/discount.vkn').write_text('fn half x:int -> int 0 end')
    assert 'dependency changed' in run('check',fail=True)
    print('PASS import, SHA-256 lock, modified dependency rejected')
    os.chdir(temp)
    shutil.copytree(root/'examples/repair','bug')
    print(run('repair','bug','--to','new.json').strip())
    assert run('run','new.json',data='8')=='24\n'
    assert run('run','bug',data='8')=='11\n'
    Path('bug/main.vkn').write_text('fn main -> int read =x [x + 1] end')
    for values,reason in [([(0,0),(1,1)],'ambiguous'),([(0,99),(1,99)],'no passing')]:
        Path('bug/tests.json').write_text(json.dumps([dict(input=str(x),output=str(y)+'\n') for x,y in values]))
        assert reason in run('repair','bug','--to','bad.json',fail=True)
        assert not Path('bad.json').exists()
    print('PASS unseen input, source preserved, ambiguity and no-solution refused')
    shutil.copytree(root/'examples/orders','sales')
    os.chdir('sales')
    run('build','main.vkn','orders')
    exe=Path('orders.exe' if os.name=='nt' else 'orders').resolve()
    def execute(ok=True):
        p=sp.run([exe],capture_output=True,timeout=10)
        assert (p.returncode==0)==ok,p.stderr
    execute()
    out=Path('summary.json')
    assert json.loads(out.read_bytes())==dict(shop='维诺里小店',rows=2,net_cents=4050)
    original=out.read_bytes();execute(False);assert out.read_bytes()==original
    out.unlink()
    Path('orders.csv').write_text('name,cents,quantity\n"bad,5,2\n')
    execute(False)
    assert not out.exists()
    rng=random.Random(25);total=0
    with open('orders.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['name','cents','quantity'])
        for i in range(100000):
            price=rng.randint(1,100000);n=rng.randint(1,100)
            w.writerow(['大杯,"茶"\n绿',price,n]);total+=price*n
    execute()
    assert json.loads(out.read_bytes())==dict(shop='维诺里小店',rows=100000,net_cents=total*90//100)
    print('PASS malformed CSV refused, output preserved, BOM, CRLF, multiline quoted fields and 100000 orders',total*90//100)
    os.chdir(temp)
