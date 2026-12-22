from models import *
def clean(raw):
    s=raw.strip()
    if s.startswith('```') and s.endswith('```'):
        s=re.sub(r'^```[a-zA-Z]*\n','',s)[:-3].strip()
    s=s.strip('`').strip()
    if s.endswith('.'):s=s[:-1].strip()
    return s
def start(size,folder,server):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    local=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    proc=subprocess.Popen([server,'-m',str(Path(folder)/(size+'.gguf')),'--host','127.0.0.1','--port',str(port),'-c','2048','-np','1','--no-webui','--offline'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for _ in range(300):
            if proc.poll() is not None:raise RuntimeError('server stopped')
            try:local.open(url+'/health',timeout=1).read();break
            except OSError:time.sleep(.2)
        with open('proof/repair-'+size+'.jsonl','w') as out:
            for line in Path('proof/model-'+size+'.jsonl').read_text().splitlines():
                r=read_row(line);lang=r['lang'];fn=tasks[r['task']][1]
                status=test(lang,clean(r['raw']),fn);r['clean']=status
                if status!='pass':
                    msg=r['prompt']+'\nPrevious answer: '+r['raw']+'\nFailed '+status+'. Examples: '+', '.join(f'x={x} gives {fn(x)}' for x in xs[:6])+'. Fix the expression. Output only the expression.'
                    req={'messages':[{'role':'user','content':msg}],'max_tokens':64,'temperature':0,'seed':73,'cache_prompt':False}
                    t=time.monotonic()
                    resp=json.load(local.open(urllib.request.Request(url+'/v1/chat/completions',data=json.dumps(req).encode(),headers={'Content-Type':'application/json'}),timeout=60))
                    raw=resp['choices'][0]['message']['content']
                    r['retry']=dict(prompt=msg,raw=raw,seconds=time.monotonic()-t,usage=resp['usage'],status=test(lang,clean(raw),fn))
                out.write(json.dumps(r)+'\n');out.flush()
    finally:proc.terminate();proc.wait(timeout=15)
if __name__=='__main__':
    if len(sys.argv)==3:
        for size in ['0.5','1.5']:start(size,*sys.argv[1:])
    with open('proof/repair.csv','w') as out:
        w=csv.writer(out);w.writerow(['model','lang','strict','clean','after_retry','calls','tokens','model_s'])
        for size in ['0.5','1.5']:
            rows=[read_row(l) for l in Path('proof/repair-'+size+'.jsonl').read_text().splitlines()]
            for lang in langs:
                group=[r for r in rows if r['lang']==lang]
                assert sorted(r['task'] for r in group)==list(range(12))
                if '--recheck' in sys.argv:
                    for r in group:
                        fn=tasks[r['task']][1]
                        assert test(lang,clean(r['raw']),fn)==r['clean']
                        if 'retry' in r:assert test(lang,clean(r['retry']['raw']),fn)==r['retry']['status']
                calls=group+[r['retry'] for r in group if 'retry' in r]
                w.writerow([size,lang,sum(r['status']=='pass' for r in group),sum(r['clean']=='pass' for r in group),sum(r.get('retry',r)['status']=='pass' if 'retry' in r else r['clean']=='pass' for r in group),len(calls),sum(r['usage']['total_tokens'] for r in calls),round(sum(r['seconds'] for r in calls),3)])
