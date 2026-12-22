from pathlib import Path
import tempfile, subprocess as sp,sys
def run(*args):
    return sp.run([sys.executable,'veknori.py',*args],capture_output=True,text=True,timeout=60)
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)/'invalid.vkn'
    for body,msg in [('0 load.x.int 0 load.x.text64','pool type mismatch'),('0 "a" save.x.int 0','expected int'),('-1 load.x.int','pool index out of bounds'),('16777216 load.x.int','pool index out of bounds'),('0 "'+'a'*65+'" save.x.text64 0','pool string too long')]:
        p.write_text('fn main -> int '+body+' end')
        r=run('run',str(p))
        if not r.returncode or msg not in r.stderr:raise RuntimeError(r)
        print('PASS rejection',msg)
    r=run('run','stress.vkn')
    if r.returncode or r.stdout.strip()!='1000000':raise RuntimeError(r)
    print('PASS collision, middle removal, expiry, 1000000 insert/delete cycles, high water 3, page boundary')
    code=run('c','stress.vkn').stdout
    exe=Path(tmp)/'check'
    sp.run(['clang','-O1','-fwrapv','-fsanitize=address,undefined','-fno-sanitize-recover=all','-x','c','-','-o',exe],input=code,text=True,check=True)
    sp.run([exe],check=True)
    print('PASS ASan + UBSan standalone index')
