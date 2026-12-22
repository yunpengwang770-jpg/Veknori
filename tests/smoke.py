import sys,subprocess as sp,tempfile,json,random,os
from pathlib import Path
root=Path(__file__).resolve().parents[1]
exe=sys.argv[1] if len(sys.argv)>1 else str(root/'veknori')
def run(*args,data='',status=0):
    r=sp.run([exe,*args],input=data,text=True,capture_output=True,timeout=30)
    if r.returncode!=status:raise AssertionError(r)
    return r.stdout if not status else r.stderr
if not __debug__:raise RuntimeError('Assertions required')
with tempfile.TemporaryDirectory() as d:
    os.chdir(d)
    print(run('--version'),run('doctor'))
    run('init','demo');run('init','demo',status=1)
    os.chdir('demo')
    assert json.loads(run('test'))['passed']==2
    assert run('run',data='23 7')=='161\n'
    run('build')
    assert sp.check_output(['./app'],input=b'8 9')==b'72\n'
    assert json.loads(run('context','--function','total'))['affected']==['main','total']
    ir=json.loads(run('ir'));Path('src.json').write_text(json.dumps(ir))
    assert run('run','src.json',data='3 4')=='12\n'
    patch=dict(id='total.2',old='*',new='+')
    Path('edit.json').write_text(json.dumps(patch))
    Path('new.json').write_text(run('patch','src.json','edit.json'))
    assert run('run','new.json',data='3 4')=='7\n'
    assert 'stale' in run('patch','new.json','edit.json',status=1)
    Path('math.vkn').write_text('fn total price:int count:int -> int\n [price * cout]\nend')
    diag=json.loads(run('check',status=1))
    assert diag['file']=='math.vkn' and diag['line']==2
    print('PASS init, test, build, context, patch, stale patch, location',diag)
    run('check',root/'database.vkn')
    run('build',root/'database.vkn','server')
    run('build',root/'compute.vkn','compute')
    assert json.loads(run('test',root/'examples/ledger'))['passed']==6
    rng=random.Random(42)
    amounts=[rng.randint(-100000,100000) for _ in range(100000)]
    result=run('run',root/'examples/ledger',data='\n'.join(map(str,amounts)))
    assert result==f'records=100000\nincome_cents={sum(x for x in amounts if x>=0)}\nexpense_cents={-sum(x for x in amounts if x<0)}\nnet_cents={sum(amounts)}\n'
    print('PASS database build, parallel build, 6 ledger tests, 100000 transactions checked against Python',result)
    run('build',root/'compute.vkn','app',status=1)
    assert sp.check_output(['./app'],input=b'8 9')==b'72\n'
    run('patch','src.json','edit.json','--verify-to','rejected.json',status=1)
    assert not Path('rejected.json').exists()
    Path('tests.json').write_text('[{"input":"3 4","output":"7\\n"}]')
    run('patch','src.json','edit.json','--verify-to','accepted.json')
    assert run('run','accepted.json',data='3 4')=='7\n'
    assert run('run','src.json',data='3 4')=='12\n'
    print('PASS existing app preserved, failing patch rejected, passing patch saved separately')
