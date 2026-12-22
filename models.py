import ast,sys,re,subprocess,tempfile,time,urllib.request,socket,random,os,json,csv
from pathlib import Path
def read_row(line):
    row=json.loads(line)
    if row['lang']=='AION':row['lang']='Veknori'
    return row
tasks=[
('charge 12 cents per unit plus a fixed 35 cents',lambda x:12*x+35),
('remaining supply after consuming 6 per unit from 940',lambda x:940-x*6),
('square of the sum of x and 4',lambda x:(x+4)**2),
('number of full boxes of 13 items',lambda x:x//13),
('leftovers after filling boxes of 9 items',lambda x:x%9),
('minimum number of 12-seat tables for x guests',lambda x:(x+11)//12),
('pay 83 percent of x cents rounded down',lambda x:83*x//100),
('per complete group of 7 items earn 5 credits',lambda x:x//7*5),
('product of x plus 8 and x plus 3',lambda x:(x+8)*(x+3)),
('add 19 percent tax to x cents rounding tax down',lambda x:x+x*19//100),
('largest multiple of 6 no greater than x',lambda x:x//6*6),
('fixed cost of 20 plus 9 per started batch of 8 items',lambda x:20+9*((x+7)//8))]
xs=[0,1,5,7,12,26]+list(range(27,57))+[99,100,999,1001,4096]
langs={'Veknori infix':'infix integer arithmetic. Example for (x+2)*3: (x+2)*3 . Division is /','Veknori':'postfix stack words separated by spaces. Example for (x+2)*3: x 2 + 3 * . Division is /',
'Rust':'infix i64 arithmetic. Example for (x+2)*3: (x+2)*3 . Division is /',
'Python':'infix integer arithmetic. Example for (x+2)*3: (x+2)*3 . Division is //'}
def test(lang,expr,fn):
    if not re.fullmatch(r'[x0-9 +*/%()\-]{1,140}',expr):return 'format'
    if lang=='Veknori':
        if any(not re.fullmatch(r'x|[0-9]{1,3}|[+*/%\-]',s) for s in expr.split()):return 'syntax'
    else:
        try:t=ast.parse(expr,mode='eval')
        except SyntaxError:return 'syntax'
        for z in ast.walk(t):
            if not isinstance(z,(ast.Expression,ast.BinOp,ast.Name,ast.Load,ast.Constant,ast.Add,ast.Sub,ast.Mult,ast.Mod,ast.FloorDiv if lang=='Python' else ast.Div)):return 'syntax'
            if isinstance(z,ast.Constant) and z.value>999:return 'syntax'
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);app=p/'app';cmd=[app]
        if lang.startswith('Veknori'):
            if lang=='Veknori infix':expr='['+expr+']'
            src=p/'task.vkn';src.write_text('fn main -> int read =x '+expr+' end')
            build=[sys.executable,'veknori.py','build',src,app]
        elif lang=='Rust':
            src=p/'task.rs';src.write_text('fn main(){for x in ['+','.join(str(i)+'i64' for i in xs)+'] {let y:i64='+expr+';println!("{}",y);}}')
            build=['rustc','-O',src,'-o',app]
        else:
            src=p/'task.py';src.write_text('for x in '+repr(xs)+': print('+expr+')')
            cmd=[sys.executable,src];build=[sys.executable,'-m','py_compile',src]
        if subprocess.run(build,capture_output=True,timeout=20).returncode:return 'build'
        answers=[]
        for x in xs if lang.startswith('Veknori') else [0]:
            r=subprocess.run(cmd,input=str(x),capture_output=True,text=True,timeout=3)
            if r.returncode:return 'runtime'
            answers+=list(map(int,r.stdout.split()))
        return 'pass' if answers==[fn(x) for x in xs] else 'wrong'
def trial(size,folder,server,prefix='',single=False):
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    local=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    proc=subprocess.Popen([server,'-m',str(Path(folder)/(size+'.gguf')),'--host','127.0.0.1','--port',str(port),'-c','2048','-np','1','--no-webui','--offline'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    def attempt(msg,fn):
        req={'messages':[{'role':'user','content':msg}],'max_tokens':64,'temperature':0,'seed':73,'cache_prompt':False}
        t=time.monotonic()
        resp=json.load(local.open(urllib.request.Request(url+'/v1/chat/completions',data=json.dumps(req).encode(),headers={'Content-Type':'application/json'}),timeout=60))
        dt=time.monotonic()-t
        return resp['choices'][0]['message']['content'],dt,resp['usage']
    try:
        for _ in range(300):
            if proc.poll() is not None:raise RuntimeError('server stopped')
            try:local.open(url+'/health',timeout=1).read();break
            except OSError:time.sleep(.2)
        cases=[(i,l) for i in range(len(tasks)) for l in langs]
        random.Random(73).shuffle(cases)
        with open('proof/model-'+size+'.jsonl','w') as out:
            for i,lang in cases:
                q,fn=tasks[i]
                msg=f'Write just one {lang.split()[0]} expression using x (nonnegative integer) for this task: {q}. Use {langs[lang]}. Only x, integers 0 through 999, addition, subtraction, multiplication, integer division, remainder. No explanation or code fences.'
                raw,secs,usage=attempt(msg,fn)
                t=time.monotonic();status=test(lang,raw.strip(),fn)
                out.write(json.dumps(dict(model=size,task=i,lang=lang,prompt=msg,raw=raw,usage=usage,seconds=secs,status=status,check_s=time.monotonic()-t))+'\n');out.flush()
    finally:proc.terminate();proc.wait(timeout=15)
if __name__=='__main__':
    if len(sys.argv)==3:
        for size in ['0.5','1.5']:trial(size,*sys.argv[1:])
    with open('proof/models.csv','w') as out:
        w=csv.writer(out);w.writerow(['model','language','pass','total','prompt_tokens','output_tokens','model_seconds','check_seconds'])
        for size in ['0.5','1.5']:
            rows=[read_row(l) for l in Path('proof/model-'+size+'.jsonl').read_text().splitlines()]
            for lang in langs:
                a=[r for r in rows if r['lang']==lang]
                assert sorted(r['task'] for r in a)==list(range(len(tasks)))
                if '--recheck' in sys.argv:
                    for r in a:assert test(lang,r['raw'].strip(),tasks[r['task']][1])==r['status']
                w.writerow([size,lang,sum(r['status']=='pass' for r in a),len(a),*[sum(r['usage'][k+'_tokens'] for r in a) for k in ('prompt','completion')],*[round(sum(r[k] for r in a),3) for k in ('seconds','check_s')]])
