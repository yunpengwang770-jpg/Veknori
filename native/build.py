import subprocess as sp,sys,tempfile,os,hashlib
from pathlib import Path
base=Path(__file__).resolve().parent
def run(*args,**kw):return sp.run(args,check=True,stdout=sp.PIPE,**kw).stdout
def assemble(asm,dest):
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'app.s';path.write_bytes(asm)
        obj=path.with_suffix('.o')
        run('as','-arch','arm64','-o',obj,path)
        version=run('sw_vers','-productVersion').decode().strip()
        run('ld','-arch','arm64','-platform_version','macos',version,version,'-syslibroot',run('xcrun','--show-sdk-path').decode().strip(),'-lSystem','-o',dest,obj)
def emit(exe,src):
    asm=run(exe,input=src.read_bytes())
    if not asm.endswith(b'0\n'):raise ValueError('invalid compiler result')
    return asm
def bootstrap(folder):
    src=base/'compiler.vkn'
    last=folder/'seed'
    run(sys.executable,base.parent/'veknori.py','build',src,last)
    stages=[]
    for n in (1,2,3):
        asm=emit(last,src)
        last=folder/f'stage{n}'
        last.with_suffix('.s').write_bytes(asm)
        assemble(asm,last)
        print('stage',n,len(asm),hashlib.sha256(asm).hexdigest(),flush=True)
        stages.append(asm)
    if len(set(stages))!=1:raise ValueError('no fixed point')
    return last
if __name__=='__main__':
    dest=Path(sys.argv[1]).resolve();dest.mkdir(exist_ok=True)
    compiler=bootstrap(dest)
    if len(sys.argv)>2:
        src=Path(sys.argv[2])
        run(sys.executable,base.parent/'veknori.py','check',src)
        assemble(emit(compiler,src),dest/'app')
