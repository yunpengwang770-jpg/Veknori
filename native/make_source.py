"""Expand assembly string constants to ordinary Veknori byte output instructions."""
from pathlib import Path
def text(s):return ' '.join(f'{ord(c)} byteout' for c in s)+' '
def digit(expr):return f'{expr} 48 + byteout '
def number(expr):
    return f'{expr} =z '+''.join(f'z {n} >= if '+digit(f'z {n} / 10 %')+'end ' for n in (10000,1000,100,10))+digit('z 10 %')
def match(token):
    return 'h '+str(ord(token[0]))+''.join(f' 128 * {ord(c)} +' for c in token[1:])+' == '
push='str x9,[sp,#-16]!\n'
pop='ldr x9,[sp],#16\n'
pre=""".text
.globl _main
.p2align 2
_main:
stp x29,x30,[sp,#-16]!
mov x29,sp
sub sp,sp,#224
"""
post=pop+"""str x9,[sp]
adrp x0,Lfmt@PAGE
add x0,x0,Lfmt@PAGEOFF
bl _printf
mov w0,#0
mov sp,x29
ldp x29,x30,[sp],#16
ret
Lbad:
mov w0,#3
bl _exit
.section __TEXT,__cstring,cstring_literals
Lfmt: .asciz "%lld\\n"
"""
src='fn main -> int\n0 =c 0 =h 0 =n 0 =f 0 =v 0 =z 0 =d 0 =w 0 =a 0 =b 0 =t 0 =r 0 =j\n'
src+=text(pre)+'\nbytein =c c 0 >= while\n c 32 > if\n  c =f 0 =h 0 =n 0 =v 0 =r 0 =j\n c 32 > while\n c =b h 128 * c + =h n 1 + =n v 10 * c + 48 - =v bytein =c c 32 > end\n'
src+='t 1 + =t\n'
for i,word in enumerate(['fn','main','->','int'],1):
    src+=f't {i} == '+match(word)+'and if 1 =r end\n'
src+='\n'
def rule(test,body):
    global src
    src+=test+'if 1 =r '+body+'end\n'
rule('f 48 >= f 57 <= and ',text('mov x9,#')+number('v')+text('\n'+push))
rule('n 1 == f 97 >= and f 122 <= and ',text('ldur x9,[x29,#-')+number('f 96 - 8 *')+text(']\n'+push))
rule('n 2 == f 61 == and b 97 >= and b 122 <= and ',text(pop+'stur x9,[x29,#-')+number('b 96 - 8 *')+text(']\n'))
for op,asm in [('bytein','bl _getchar\nsxtw x9,w0\n'+push),('byteout',pop+'and w0,w9,#255\nbl _putchar\n'),('not',pop+'eor x9,x9,#1\n'+push)]:
    rule(match(op),text(asm))
ops={'+':'add x9,x9,x10','-':'sub x9,x9,x10','*':'mul x9,x9,x10','/':'cbz x10,Lbad\nsdiv x9,x9,x10','%':'cbz x10,Lbad\nsdiv x11,x9,x10\nmsub x9,x11,x10,x9','and':'and x9,x9,x10','or':'orr x9,x9,x10'}
for op,cc in zip(['<','>','<=','>=','==','!='],['lt','gt','le','ge','eq','ne']):ops[op]='cmp x9,x10\ncset x9,'+cc
for op,asm in ops.items():rule(match(op),text('ldr x10,[sp],#16\n'+pop+asm+'\n'+push))
for op,loop in [('if',0),('while',1)]:
    rule(match(op),f'd 1 + =d w 2 * {loop} + =w '+text(pop+'cbz x9,')+digit('d 1 -')+text('f\n')+(digit('d 4 +')+text(':\n') if loop else ''))
rule(match('end'), 'd 0 == if '+text(post)+'1 =j end d 0 > if w 2 % 1 == if '+text(pop+'cbnz x9,')+digit('d 4 +')+text('b\n')+'end '+digit('d 1 -')+text(':\n')+'w 2 / =w d 1 - =d end ')
src+='r 0 == d 5 > or if '+text('.error "unsupported"\n')+'end end c 32 <= c 0 >= and if bytein =c end c 0 >= end 47 byteout 47 byteout 0 end\n'
Path(__file__).with_name('compiler.vkn').write_text(src)
