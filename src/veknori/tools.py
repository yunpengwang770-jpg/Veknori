"""Single-file vendoring and bounded IR repair."""
import hashlib,json,re,copy,tempfile,contextlib,io
from pathlib import Path
from .compiler import need,Error,lower,patch

def packages(root,source=None):
    lock=root/'veknori.lock'
    data=json.loads(lock.read_text(encoding='utf8')) if lock.exists() else {}
    need(isinstance(data,dict),'invalid lock')
    folder=root/'deps'
    need(not folder.is_symlink() and not lock.is_symlink(),'expected local deps and lock')
    for key,digest in data.items():
        need(re.fullmatch('[A-Za-z][A-Za-z0-9_]*',key),'invalid dependency name')
        f=folder/(key+'.vkn')
        need(not f.is_symlink() and f.is_file(),'missing module '+key)
        need(hashlib.sha256(f.read_bytes()).hexdigest()==digest,'dependency changed: '+key)
    if source is not None:
        key=source.stem
        need(source.suffix=='.vkn' and re.fullmatch('[A-Za-z][A-Za-z0-9_]*',key),'expected module.vkn')
        need(key not in data,'already locked: '+key)
        blob=source.read_bytes()
        need(not re.search(r'^\s*use\s+',blob.decode(),re.M),'only standalone modules supported')
        folder.mkdir(exist_ok=True)
        target=folder/source.name
        with target.open('xb') as f:f.write(blob)
        data[key]=hashlib.sha256(blob).hexdigest()
        try:
            with tempfile.NamedTemporaryFile(dir=root,mode='w',delete=False) as f:
                json.dump(data,f,indent=2,sort_keys=True)
            Path(f.name).replace(lock)
        except Exception:
            target.unlink()
            raise
    return data

def repair(ir,file,dest,build,tests):
    choices=[]
    def walk(nodes):
        for n in nodes:
            for group in (('+','-','*','/','%'),('==','!=','<','>','<=','>=')):
                if n['op'] in group:
                    choices.extend(dict(id=n['id'],old=n['op'],new=o) for o in group if o!=n['op'])
            for k in ('body','alt'):walk(n.get(k,[]))
    for func in ir['functions'].values():walk(func['body'])
    need(len(choices)<=32,'over 32 candidates, narrow the program')
    cases=file.parent/'tests.json'
    need(len(json.loads(cases.read_text(encoding='utf8')))>=2,'at least two test cases required')
    need(not dest.exists(),'destination already exists')
    winners=[]
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'app'
        def passes(candidate):
            build(lower(candidate),exe)
            with contextlib.redirect_stdout(io.StringIO()):
                try:tests(exe,cases)
                except SystemExit:return False
            return True
        need(not passes(ir),'already passes')
        for edit in choices:
            candidate=copy.deepcopy(ir)
            try:patch(candidate,edit)
            except Error:continue
            if passes(candidate):winners.append((edit,candidate))
            if len(winners)>1:break
    need(len(winners)==1,'ambiguous repairs' if winners else 'no passing repair')
    edit,result=winners[0]
    with dest.open('x',encoding='utf8') as out:json.dump(result,out,indent=2)
    return dict(tested=len(choices),edit=edit,candidate=str(dest))
