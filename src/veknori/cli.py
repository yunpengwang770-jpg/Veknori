import argparse,json,sys,tempfile,shutil,subprocess as sp
from pathlib import Path
import os
from .tools import packages,repair
from .compiler import Error,load,parse,lower,patch,need

def project(dst):
    dst.mkdir(parents=True,exist_ok=False)
    (dst/'math.vkn').write_text('fn total price:int count:int -> int\n  [price * count]\nend\n')
    (dst/'main.vkn').write_text('use math\nfn main -> int\n  read =price read =count\n  [total(price, count)]\nend\n')
    cases=[{'input':'25 4','output':'100\n'},{'input':'7 0','output':'0\n'}]
    (dst/'tests.json').write_text(json.dumps(cases,indent=2)+'\n')
    print('Created',dst)

def build(code,dst):
    need(shutil.which('clang'),'Clang required for build, run and test')
    flags=[] if os.name=='nt' else ['-pthread']
    sp.run(['clang','-std=c11',*flags,'-O2','-fwrapv','-x','c','-','-o',dst],input=code,encoding="utf8",check=True)

def tests(exe,path):
    cases=json.loads(path.read_text(encoding='utf8'))
    need(isinstance(cases,list) and cases,'expected nonempty array of tests')
    failures=[]
    for i,case in enumerate(cases,1):
        try:
            p=sp.run([exe],input=case['input'],text=True,capture_output=True,timeout=5)
            if p.returncode!=case.get('exit',0) or p.stdout!=case['output'] or ('stderr' in case and case['stderr']!=p.stderr):
                failures.append(dict(case=i,exit=p.returncode,stdout=p.stdout,stderr=p.stderr,expected=case))
        except sp.TimeoutExpired:failures.append(dict(case=i,error='timeout'))
    print(json.dumps(dict(total=len(cases),passed=len(cases)-len(failures),failures=failures),ensure_ascii=False))
    if failures:raise SystemExit(1)

def context(ir,root):
    funcs=ir['functions']
    need(root in funcs,'unknown function '+root)
    def calls(nodes):
        for n in nodes:
            if n['op'].startswith('@'):yield n['op'][1:]
            elif n['op'].startswith(('parallel.','indexed.','tcp.','listen.')):yield n['op'].split('.')[1]
            for k in ('body','alt'):yield from calls(n.get(k,[]))
    edges={f:set(calls(v['body'])) for f,v in funcs.items()}
    def closure(reverse):
        todo=[root];seen=set()
        while todo:
            f=todo.pop()
            if f in seen:continue
            seen.add(f)
            todo.extend([k for k,v in edges.items() if f in v] if reverse else edges[f])
        return sorted(seen)
    return dict(target=root,affected=closure(True),functions={k:funcs[k] for k in closure(False)})

def main():
    parser=argparse.ArgumentParser(prog='veknori',description='Veknori development tools')
    parser.add_argument('--version',action='version',version='Veknori 0.25.0b1')
    subs=parser.add_subparsers(dest='command',required=True)
    subs.add_parser('doctor')
    subs.add_parser('deps')
    subs.add_parser('add').add_argument('source',type=Path)
    for cmd in ('init','check','ir','c','run','build','test','patch','context','repair'):
        sub=subs.add_parser(cmd)
        if cmd=='init':sub.add_argument('path',type=Path);continue
        sub.add_argument('path',type=Path,nargs='?',default=Path('main.vkn'))
        if cmd=='build':
            sub.add_argument('output',type=Path,nargs='?',default=Path('app'))
            sub.add_argument('--force',action='store_true')
        if cmd=='repair':sub.add_argument('--to',type=Path,required=True)
        if cmd=='context':sub.add_argument('--function',default='main')
        if cmd=='patch':
            sub.add_argument('edit',type=Path)
            sub.add_argument('--verify-to',type=Path)
    a=parser.parse_args();cmd=a.command
    if cmd=='doctor':
        print(json.dumps(dict(python=sys.version.split()[0],clang=shutil.which('clang'))))
        if not shutil.which('clang'):raise SystemExit(1)
        return
    if cmd in ('deps','add'):
        print(json.dumps(packages(Path.cwd(),getattr(a,'source',None)),indent=2));return
    file=a.path
    if cmd=='init':return project(file)
    if file.is_dir():file=file/'main.vkn'
    packages(file.resolve().parent)
    if file.suffix=='.json':ir=json.loads(file.read_text(encoding='utf8'))
    else:
        locations=[]
        ir=parse(load(file,locations),locations)
    code=lower(ir)
    if cmd=='repair':print(json.dumps(repair(ir,file,a.to,build,tests)))
    elif cmd=='check':print('OK')
    elif cmd=='c':print(code,end='')
    elif cmd=='ir':print(json.dumps(ir,indent=2))
    elif cmd=='context':print(json.dumps(context(ir,a.function),indent=2))
    elif cmd=='patch':
        patch(ir,json.loads(a.edit.read_text(encoding='utf8')))
        if a.verify_to:
            with tempfile.TemporaryDirectory() as d:
                exe=Path(d)/('app.exe' if os.name=='nt' else 'app');build(lower(ir),exe)
                tests(exe,file.parent/'tests.json')
            with a.verify_to.open('x') as out:out.write(json.dumps(ir,indent=2)+'\n')
        else:print(json.dumps(ir,indent=2))
    elif cmd=='build':
        dst=a.output.absolute()
        if os.name=='nt' and not dst.suffix:dst=dst.with_suffix('.exe')
        need(not dst.is_symlink() and (not dst.exists() or a.force and dst.is_file() and dst.resolve()!=file.resolve() and dst.suffix not in ('.vkn','.py','.json')),'output exists, use a new path or --force')
        with tempfile.TemporaryDirectory(dir=dst.parent) as d:
            tmp=Path(d)/('app.exe' if os.name=='nt' else 'app');build(code,tmp);tmp.replace(dst)
    else:
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/('app.exe' if os.name=='nt' else 'app');build(code,exe)
            if cmd=='test':tests(exe,file.parent/'tests.json')
            else:raise SystemExit(sp.run([exe]).returncode)

def entry():
    try:main()
    except (Error,KeyError,TypeError,ValueError,OSError,IndexError,RecursionError,sp.CalledProcessError) as e:
        diag=dict(error=str(e),kind=type(e).__name__)
        loc=getattr(e,'location',None)
        if loc:diag.update(file=loc[0],line=loc[1])
        if hasattr(e,'node'):diag['node']=e.node
        print(json.dumps(diag,ensure_ascii=False),file=sys.stderr)
        raise SystemExit(1)
