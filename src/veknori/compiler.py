"""Veknori Core Beta 0.25 | typed postfix source -> editable structured IR -> portable C11."""
import sys,re,json,subprocess,tempfile,hashlib
from pathlib import Path

from .syntax import Error,expand
def need(ok,msg):
    if not ok: raise Error(msg)

def name(s):
    need(isinstance(s,str) and re.fullmatch('[A-Za-z][A-Za-z0-9_]*',s),'invalid identifier '+str(s))
    return s

def load(file,locations=None):
    root=Path(file).resolve().parent
    done=set();active=set();chunks=[]
    def visit(path):
        path=path.resolve()
        need(root in path.parents,'outside module root')
        need(path not in active,'import cycle '+path.name)
        if path in done:return
        active.add(path);body=[]
        for number,line in enumerate(path.read_text(encoding='utf8').splitlines(),1):
            if line.strip().startswith('use '):
                module=line.strip()[4:].strip()
                need(re.fullmatch(r'[A-Za-z0-9_]+(?:/[A-Za-z0-9_]+)*',module),'module path')
                target=root/(module+'.vkn')
                old=root/(module+'.aion')
                visit(old if not target.exists() and old.exists() else target)
            else:
                try: expanded=expand(line)
                except Error as e:
                    e.location=(str(path.relative_to(root)),number)
                    raise
                body.append((expanded,number))
        for expanded,number in body:
            chunks.append(expanded)
            if locations is not None:locations.append((str(path.relative_to(root)),number))
        active.remove(path);done.add(path)
    visit(Path(file))
    return '\n'.join(chunks)

def parse(src,locations=None):
    current=[None]
    def scan():
        for i,line in enumerate(src.split('\n')):
            for token in re.findall(r'"(?:[^"\\\n]|\\.)*"|#[^\n]*|[^\s#]+',line):
                if token.startswith('#'):break
                if locations:current[0]=locations[i]
                yield token
    tokens=scan()
    def take():
        t=next(tokens,None)
        need(t is not None,'unexpected EOF')
        return t
    def block(prefix):
        out=[]
        while True:
            t=take()
            if t in ('end','else'): return out,t
            key=prefix+'.'+str(len(out))
            if t.startswith(':'):
                key=prefix.split('.')[0]+'.tag.'+name(t[1:])
                t=take()
                need(t not in ('if','while','else','end'),'label must precede leaf')
            node={'id':key,'op':t}
            if current[0]:node['source']=current[0]
            if t in ('if','while'):
                node['body'],stop=block(key+'b')
                if stop=='else':
                    need(t=='if','else on loop')
                    node['alt'],stop=block(key+'a')
                    need(stop=='end','double else')
            out.append(node)
    funcs={};records={};enums={};templates={}
    while True:
        start=next(tokens,None)
        if start is None: break
        if start=='enum':
            typ=name(take());values=[]
            need(typ not in types and typ not in records and typ not in enums,'duplicate enum')
            while True:
                v=take()
                if v=='end':break
                need(name(v) not in values,'duplicate variant')
                values.append(v)
            need(values,'empty enum')
            enums[typ]=values
            continue
        if start=='struct':
            typ=name(take())
            need(typ not in records and typ not in types and typ not in enums,'duplicate type '+typ)
            fields={}
            while True:
                tok=take()
                if tok=='end':break
                pair=tok.split(':')
                need(len(pair)==2 and pair[0] not in fields,'invalid field '+tok)
                fields[name(pair[0])]=pair[1]
            need(fields,'empty record')
            records[typ]=fields
            continue
        need(start in ('fn','generic'),'expected fn')
        f=name(take());need(f not in funcs,'duplicate '+f)
        args={}
        while True:
            arg=take()
            if arg=='->':break
            pair=arg.split(':')
            need(len(pair)==2 and pair[0] not in args,'bad parameter')
            args[name(pair[0])]=pair[1]
        result=take()
        body,stop=block(f)
        need(stop=='end','unexpected else')
        need(f not in templates,'duplicate template')
        (templates if start=='generic' else funcs)[f]=dict(args=args,result=result,body=body)
    if templates:
        import copy
        def walk_body(nodes):
            for n in nodes:
                yield n
                for k in ('body','alt'):yield from walk_body(n.get(k,[]))
        pending=list(funcs.values());built=set()
        while pending:
            d=pending.pop()
            for n in walk_body(d['body']):
                token=n['op']
                if not (token.startswith('@') and ':' in token):continue
                base,t=token[1:].split(':',1)
                need(base in templates and (t in records or t in types or t in enums),'unknown specialization '+token)
                label='special_'+base+'_'+t
                n['op']='@'+label
                if (base,t) in built:continue
                need(label not in funcs and label not in templates,'specialization collision')
                built.add((base,t))
                spec=copy.deepcopy(templates[base])
                spec['args']={k:(t if val=='T' else val) for k,val in spec['args'].items()}
                if spec['result']=='T':spec['result']=t
                for node in walk_body(spec['body']):
                    node['id']=label+node['id'][len(base):]
                    word=node['op']
                    if word.startswith(('vec.','@')) and word.endswith(('.T',':T')):node['op']=word[:-1]+t
                funcs[label]=spec;pending.append(spec)
    result=dict(format='veknori/1',functions=funcs)
    if enums:result["enums"]=enums
    if records:result['records']=records
    return result

types={'int':'int64_t','bool':'bool','str':'const char *'}
def ctype(t):
    need(t in types,'unknown type '+str(t))
    return types[t]
runtime=r'''#if defined(__APPLE__)
#define _DARWIN_C_SOURCE
#endif
#include <stdint.h>
#include <ctype.h>
#include <errno.h>
#include <string.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
static void *grow_array(void *old, int64_t *cap, size_t size){
 if(*cap>=1048576){fputs("capacity exceeded\n",stderr);exit(6);}
 int64_t next=*cap?*cap*2:8;
 if(size>SIZE_MAX/(size_t)next)exit(6);
 void *p=realloc(old,size*next);
 if(!p)exit(6);
 *cap=next;return p;
}
#if defined(__APPLE__)
#define NEXT_BYTE() getc_unlocked(stdin)
#else
#define NEXT_BYTE() getchar()
#endif
static bool has_input(void){
 int c;
 do {c=NEXT_BYTE();}while(c!=EOF && isspace((unsigned char)c));
 if(c==EOF){if(ferror(stdin))exit(3);return false;}
 if(ungetc(c,stdin)==EOF)exit(3);
 return true;
}
static int64_t input_value(void){
 int c;
 do { c=NEXT_BYTE(); } while(c==' ' || (c>=9 && c<=13));
 bool neg=c=='-';
 unsigned n=neg || c=='+';
 if(n)c=NEXT_BYTE();
 if(c<'0'||c>'9')goto invalid;
 uint64_t x=0;
 do {
  unsigned digit=(unsigned)(c-'0');
  if(++n>63 || x>922337203685477580ULL ||
     (x==922337203685477580ULL && digit>(neg?8u:7u))) goto invalid;
  x=x*10+digit;
  c=NEXT_BYTE();
 }while(c>='0'&&c<='9');
 if(c!=EOF && c!=' ' && !(c>=9&&c<=13))goto invalid;
 if(neg && x==9223372036854775808ULL)return INT64_MIN;
 return neg?-(int64_t)x:(int64_t)x;
invalid:
 fputs("input error\n",stderr);exit(3);
}
static int64_t idx(int64_t x,int64_t n){
 if(x<0 || x>=n){fputs("bounds error\n",stderr);exit(4);}
 return x;
}
static int64_t divide(int64_t x,int64_t y,bool mod){
 if(!y || (x==INT64_MIN && y==-1)){fputs("arithmetic error\n",stderr);exit(2);}
 return mod ? x%y : x/y;
}
'''
def lower(ir,units=False):
    need(ir['format'] in ('veknori/1','aion/1'),'IR version')
    funcs=ir['functions']
    need('main' in funcs and not funcs['main']['args'] and funcs['main']['result']=='int','main must be () -> int')
    records=ir.get('records',{})
    known=dict(types)
    def ctype(t):
        need(t in known,'unknown or forward type '+str(t))
        return known[t]
    declarations=[runtime]
    def allops(nodes):
        for n in nodes:
            yield n['op']
            for k in ('body','alt'):yield from allops(n.get(k,[]))
    effects={f:set(allops(d['body'])) for f,d in funcs.items()}
    if any(o.startswith('parallel.') for ops in effects.values() for o in ops):
        declarations.append((Path(__file__).parent/'parallel.h').read_text(encoding='utf8'))
    pools={}
    for ops in effects.values():
        for op in sorted(ops):
            if not op.startswith(('save.','load.')):continue
            parts=op.split('.')
            need(len(parts)==3 and parts[2] in ('int','text64','text256'),'pool syntax')
            k=name(parts[1])
            need(pools.setdefault(k,parts[2])==parts[2],'pool type mismatch '+k)
    if pools:
        need(not units,'pools require single translation unit')
        declarations.append((Path(__file__).parent/'pages.h').read_text(encoding='utf8'))
        for k,t in sorted(pools.items()):
            declarations.append(f'PAGES({k},{dict(int=8,text64=65,text256=257)[t]})')
    prim={'map.has':(['str'],'bool','has_key'),'map.get':(['str'],'str','get_value'),
          'map.time':(['str'],'int','get_deadline'),'map.put':(['str','str','int'],None,'put_value'),
          'map.del':(['str'],None,'erase_key'),'reply':(['str'],None,'reply_text'),
          'bulk':(['str'],None,'reply_bulk'),'integer':(['int'],None,'reply_int'),
          'nil':([],None,'reply_nil'),'clockms':([],'int','now_ms')}
    if any(op in prim or op.startswith(('tcp.','indexed.')) for ops in effects.values() for op in ops):
        need(not units,'TCP requires single translation unit')
        declarations.append((Path(__file__).parent/('store.h' if any(o.startswith('indexed.') for ops in effects.values() for o in ops) else 'legacy.h')).read_text(encoding='utf8'))
    data_ops={
        'text.join':(['str','str'],'str','vk_join'),'text.trim':(['str'],'str','vk_trim'),
        'text.int':(['str'],'int','vk_int'),'text.of':(['int'],'str','vk_text'),
        'file.read':(['str'],'str','vk_read'),'file.create':(['str','str'],None,'vk_create'),
        'json.quote':(['str'],'str','vk_quote'),'json.get':(['str','str'],'str','vk_json'),
        'csv.parse':(['str'],'int','vk_csv'),'csv.rows':(['int'],'int','vk_rows'),
        'csv.columns':(['int','int'],'int','vk_columns'),'csv.cell':(['int','int','int'],'str','vk_cell')}
    if any(op in data_ops for ops in effects.values() for op in ops):
        need(not units,'data operations require single translation unit')
        base=Path(__file__).parent
        header=(base/'vendor/cJSON.h').read_text(encoding='utf8')
        declarations.append((base/'vendor/cJSON.c').read_text(encoding='utf8').replace('#include "cJSON.h"',header))
        declarations.append((base/'data.h').read_text(encoding='utf8'))
        prim.update(data_ops)
    for fn,words in effects.items():
        if 'price' in funcs[fn]['args'] or '=price' in words:
            words.discard('price')
    if any(op in ('price','catalog') or op.startswith('listen.') for ops in effects.values() for op in ops):
        need(not units,'service requires single translation unit')
        declarations.append((Path(__file__).parent/'service/runtime.h').read_text(encoding='utf8'))
        for fn,ops in effects.items():
            for op in ops:
                if op=='catalog' or op.startswith('listen.'):need(fn=='main','service setup restricted to main')
                if not op.startswith('listen.'):continue
                h=op[7:];need(h in funcs and list(funcs[h]['args'].values())==['int','int'] and funcs[h]['result']=='int','handler must be (int,int)->int')
                pending=[h];seen=set()
                while pending:
                    k=pending.pop()
                    if k in seen:continue
                    seen.add(k)
                    for word in effects.get(k,()):
                        need(word not in ('read','hasinput','write','print','say','bytein','byteout','fail','catalog') and not word.startswith('listen.'),'worker I/O forbidden '+k)
                        if word.startswith('@'):pending.append(word[1:])
    enums=ir.get('enums',{})
    for typ,values in enums.items():
        need(name(typ) not in known and values and len(set(values))==len(values),'invalid enum')
        for variant in values:name(variant)
        known[typ]='int64_t'
    for typ,fields in records.items():
        need(typ not in known and fields,'invalid record')
        body=' '.join(ctype(t)+' m_'+name(k)+';' for k,t in fields.items())
        known[typ]='rec_'+name(typ)
        declarations.append('typedef struct { '+body+' } '+known[typ]+';')
    lines=declarations.copy();ids=set()
    def sig(f):
        d=funcs[f]
        args=', '.join(ctype(t)+' v_'+name(a) for a,t in d['args'].items())
        return 'static '+ctype(d['result'])+' fn_'+name(f)+'('+(args or 'void')+')'
    for f in funcs: lines.append(sig(f)+';')
    pieces={}
    for f,d in funcs.items():
        start=len(lines)
        env=dict(d['args']);s=[];num=0;arrays={};vectors={};loans={};retired=set()
        lines.append(sig(f)+' {')
        def emit(expr,t):
            nonlocal num
            num+=1;tmp='t'+str(num)
            lines.append(ctype(t)+' '+tmp+' = '+expr+';')
            s.append((tmp,t))
        def run(nodes,depth):
            for n in nodes:
                key=n['id'];op=n['op']
                need(key not in ids and re.fullmatch(r'[A-Za-z0-9_.]+',key),'bad or repeated node id')
                ids.add(key)
                def check(ok,msg):
                    if not ok:
                        error=Error(key+' '+op+' '+msg)
                        error.location=n.get('source')
                        error.node=key
                        raise error
                def pop(t=None):
                    check(s,'stack underflow')
                    x,u=s.pop();check(t is None or t==u,'expected '+str(t)+', got '+u)
                    return x,u
                lines.append('/* '+key+' */')
                if re.fullmatch('-?[0-9]+',op):
                    val=int(op);check(abs(val)<2**63,'integer range')
                    emit(str(val)+'LL','int')
                elif op in ('true','false'):emit(op,'bool')
                elif op in ('+','-','*','/','%','<','>','<=','>=','==','!=','and','or'):
                    t='bool' if op in ('and','or') else 'int'
                    b=pop(t)[0];a=pop(t)[0]
                    if op in ('/','%'):emit('divide('+a+','+b+','+str(int(op=='%'))+')','int')
                    else:emit(a+' '+{'and':'&&','or':'||'}.get(op,op)+' '+b,'int' if op in ('+','-','*') else 'bool')
                elif op=='not':emit('!'+pop('bool')[0],'bool')
                elif op.startswith('"'):
                    value=json.loads(op)
                    check(isinstance(value,str) and '\x00' not in value,'invalid string')
                    emit('"'+''.join('\\%03o'%b for b in value.encode())+'"','str')
                elif op=='say':lines.append('puts('+pop('str')[0]+');')
                elif op=='bytes':emit('(int64_t)strlen('+pop('str')[0]+')','int')
                elif op=='same':
                    b=pop('str')[0];a=pop('str')[0]
                    emit('strcmp('+a+','+b+')==0','bool')
                elif op=='byteat':
                    i=pop('int')[0];v=pop('str')[0]
                    emit(f'(unsigned char){v}[idx({i},strlen({v}))]','int')
                elif op=='bytein':emit('getchar()','int')
                elif op=='byteout':
                    x=pop('int')[0];lines.append('if(putchar((unsigned char)'+x+')==EOF)exit(7);')
                elif op=='fail':
                    x=pop('str')[0];lines.append('fprintf(stderr,"%s\\n",'+x+');exit(5);')
                elif op.startswith('enum.'):
                    parts=op.split('.')
                    check(len(parts)==3 and parts[2] in enums.get(parts[1],[]),'invalid enum member')
                    emit(str(enums[parts[1]].index(parts[2])),parts[1])
                elif op=='is':
                    b,t=pop();check(t in enums,'expected enum')
                    a=pop(t)[0];emit(a+'=='+b,'bool')
                elif op.startswith('vec.'):
                    parts=op.split('.')
                    check(len(parts)==3 and not depth,'vector declarations only at function scope')
                    var=name(parts[1]);t=parts[2]
                    check(var not in vectors and var not in retired and var not in loans,'duplicate vector')
                    vectors[var]=t
                    lines.append(f'{ctype(t)} *arr_{var}=NULL; int64_t len_{var}=0, cap_{var}=0;')
                elif op.startswith(('move.','view.','mut.')):
                    parts=op.split('.')
                    check(not depth and len(parts)==3,'expected unconditional owner and alias')
                    kind,owner,dest=parts;name(dest)
                    check(vectors.get(owner),'unavailable owner')
                    check(dest not in vectors and dest not in loans and dest not in retired,'duplicate alias')
                    active=[mode for origin,mode in loans.values() if origin==owner]
                    if kind=='move':
                        check(not active,'move while borrowed')
                        t=vectors[owner];vectors[dest]=t;vectors[owner]=None
                        lines.append(f'{ctype(t)} *arr_{dest}=arr_{owner}; int64_t len_{dest}=len_{owner}, cap_{dest}=cap_{owner};')
                    else:
                        check(not active or (kind=='view' and 'mut' not in active),'conflicting borrow')
                        loans[dest]=(owner,kind)
                elif op.startswith('release.'):
                    alias=op[8:]
                    check(not depth and alias in loans,'invalid release')
                    del loans[alias];retired.add(alias)
                elif op.startswith(('push.','at.','len.','set.','drop.')):
                    kind,v=op.split('.',1)
                    if v in loans:
                        v,mode=loans[v]
                        check(kind in ('len','at') or (mode=='mut' and kind=='set'),'borrow access denied')
                    else:
                        active=[mode for origin,mode in loans.values() if origin==v]
                        check(not active or (kind in ('len','at') and 'mut' not in active),'owner borrowed')
                    check(v in vectors and vectors[v] is not None,'unavailable vector')
                    typ=vectors[v];arr='arr_'+v;length='len_'+v;cap='cap_'+v
                    if kind=='push':
                        val=pop(typ)[0]
                        lines.append(f'if({length}=={cap}){arr}=grow_array({arr},&{cap},sizeof(*{arr}));')
                        lines.append(f'{arr}[{length}++]={val};')
                    elif kind=='len':emit(length,'int')
                    elif kind=='drop':
                        check(depth==0,'drop must be unconditional')
                        lines.append('free('+arr+');');vectors[v]=None
                    else:
                        if kind=='set':val=pop(typ)[0]
                        i=pop('int')[0];cell=f'{arr}[idx({i},{length})]'
                        if kind=='at':emit(cell,typ)
                        else:lines.append(cell+'='+val+';')
                elif op=='catalog':
                    check(depth==0,'catalog requires top level')
                    emit('load_prices('+pop('str')[0]+')','int')
                elif op=='price' and 'price' in effects[f]:emit('lookup('+pop('int')[0]+')','int')
                elif op.startswith('listen.'):
                    check(depth==0,'listener requires top level')
                    count=pop('int')[0];workers=pop('int')[0]
                    emit('serve('+workers+','+count+',fn_'+name(op[7:])+')','int')
                elif op.startswith('parallel.'):
                    target=name(op[9:])
                    check(f=='main' and target in funcs,'parallel callback')
                    cb=funcs[target]
                    check(list(cb['args'].values())==['int'] and cb['result']=='int','expected int -> int')
                    todo=[target];seen=set()
                    while todo:
                        k=todo.pop()
                        if k in seen:continue
                        seen.add(k)
                        for word in effects[k]:
                            if word.startswith('@'):
                                check(word[1:] in funcs,'unknown worker');todo.append(word[1:])
                            else:
                                check(word not in prim and word not in ('bytein','byteout','say','fail','read','hasinput','write','print','catalog','price') and not word.startswith(('parallel.','listen.','tcp.','indexed.','load.','save.')),'shared state or I/O in worker')
                    workers=pop('int')[0];count=pop('int')[0]
                    emit('reduce_sum('+count+','+workers+',fn_'+target+')','int')
                elif op.startswith(('load.','save.')):
                    action,k,kind=op.split('.')
                    t='int' if kind=='int' else 'str'
                    if action=='save':v=pop(t)[0]
                    at=pop('int')[0]
                    ptr=f'page_{k}({at})'
                    if action=='load':
                        emit(('*(int64_t*)' if t=='int' else '(const char*)')+ptr,t)
                    elif t=='int':lines.append(f'*(int64_t*){ptr}={v};')
                    else:lines.append(f'page_copy({ptr},{v},{int(kind[4:])});')
                elif op in prim:
                    types,result,cname=prim[op]
                    args=[pop(t)[0] for t in reversed(types)]
                    call=cname+'('+','.join(reversed(args))+')'
                    if result:emit(call,result)
                    else:lines.append(call+';')
                elif op.startswith(('tcp.','indexed.')):
                    target=name(op.split(".",1)[1])
                    check(f=='main' and not depth and target in funcs,'callback required in main')
                    cb=funcs[target]
                    check(list(cb['args'].values())==['str','str','str','int'] and cb['result']=='int','bad callback')
                    emit('run_tcp(fn_'+target+')','int')
                elif op=='hasinput':emit('has_input()','bool')
                elif op=='write':lines.append('fputs('+pop('str')[0]+',stdout);')
                elif op=='read':emit('input_value()','int')
                elif op.startswith('buf.'):
                    parts=op.split('.')
                    check(len(parts)==3 and parts[2].isdigit(),'buffer syntax')
                    var=name(parts[1]);size=int(parts[2])
                    check(depth==0 and var not in arrays and 0<size<=8192 and sum(arrays.values())+size<=8192,'buffer declaration')
                    arrays[var]=size
                    lines.append(f'int64_t a_{var}[{size}] = {{0}};')
                elif op.startswith(('get.','put.')):
                    var=op[4:];check(var in arrays,'unknown buffer')
                    if op.startswith('put.'):value=pop('int')[0]
                    i=pop('int')[0]
                    cell=f'a_{var}[idx({i},{arrays[var]})]'
                    if op.startswith('get.'):emit(cell,'int')
                    else:lines.append(cell+' = '+value+';')
                elif op.startswith('make.'):
                    typ=op[5:];check(typ in records,'unknown record')
                    vals=[pop(t)[0] for t in reversed(list(records[typ].values()))]
                    emit('('+ctype(typ)+'){'+','.join(reversed(vals))+'}',typ)
                elif op.startswith('field.'):
                    k=op[6:];x,t=pop()
                    check(k in records.get(t,{}),'no field '+k+' in '+t)
                    emit(x+'.m_'+name(k),records[t][k])
                elif op=='print':lines.append('printf("%lld\\n",(long long)'+pop('int')[0]+');')
                elif op.startswith('@'):
                    target=op[1:];check(target in funcs,'unknown function')
                    callee=funcs[target]
                    args=[pop(t)[0] for t in reversed(list(callee['args'].values()))]
                    emit('fn_'+target+'('+','.join(reversed(args))+')',callee['result'])
                elif op.startswith('='):
                    var=name(op[1:]);x,t=pop()
                    check(var in env or depth==0,'declare before control flow')
                    check(env.get(var,t)==t,'assignment type')
                    lines.append(('' if var in env else ctype(t)+' ')+'v_'+var+' = '+x+';')
                    env[var]=t
                elif op in ('if','while'):
                    cond=pop('bool')[0];check(not s,'control needs clean stack')
                    lines.append(('if ('+cond+') {' if op=='if' else 'while ('+cond+') {'))
                    run(n['body'],depth+1)
                    if op=='while':
                        again=pop('bool')[0];lines.append(cond+' = '+again+';')
                    elif 'alt' in n:
                        check(not s,'branch leaks values')
                        lines.append('} else {');run(n['alt'],depth+1)
                    check(not s,'body leaks values');lines.append('}')
                else:
                    check(op in env,'unknown word');emit('v_'+name(op),env[op])
        run(d['body'],0)
        need(len(s)==1 and s[0][1]==d['result'],f+' wrong return stack')
        need(not loans,f+' unreleased borrow '+','.join(loans))
        for v,t in vectors.items():
            if t:lines.append('free(arr_'+v+');')
        lines.append('return '+s.pop()[0]+'; }')
        if units:pieces[f]='\n'.join(lines[start:]).removeprefix('static ')
    if units:
        return '\n'.join(declarations+[sig(f).removeprefix('static ')+';' for f in funcs]),pieces
    lines.append('int main(void){printf("%lld\\n",(long long)fn_main());return 0;}')
    return '\n'.join(lines)+'\n'

def patch(ir,p):
    lower(ir)
    def visit(nodes):
        for n in nodes:
            if n['id']==p['id']:
                need(n['op']==p['old'],'stale edit')
                need(not ({n['op'],p['new']}&{'if','while','end','else'}),'structural edit')
                n['op']=p['new'];return True
            if any(visit(n[k]) for k in ('body','alt') if k in n):return True
        return False
    need(any(visit(d['body']) for d in ir['functions'].values()),'node missing')
    lower(ir)

