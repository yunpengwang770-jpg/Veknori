"""Checked ARM64 subset entrypoint. Only assembly is passed to the system toolchain."""
from build import *
import re
def compile_native(src,dst):
    s=src.read_text()
    tokens=s.split()
    if not s.isascii() or tokens[:4]!=['fn','main','->','int'] or tokens[-1]!='end':
        raise ValueError('expected one ASCII fn main -> int ... end')
    depth=0
    for token in tokens[4:-1]:
        if token in ('if','while'):depth+=1
        elif token=='end':depth-=1
        elif not (token in 'bytein byteout not and or + - * / % < > <= >= == !='.split() or
                  re.fullmatch('=?[a-z]',token) or token.isdigit() and len(token)<=5 and int(token)<=65535):
            raise ValueError('unsupported word '+token)
        if not 0<=depth<=5:raise ValueError('control depth outside 0..5')
    if depth:raise ValueError('unclosed control flow')
    run(sys.executable,base.parent/'veknori.py','check',src)
    with tempfile.TemporaryDirectory() as tmp:
        compiler=Path(tmp)/'compiler'
        assemble((base/'seed.s').read_bytes(),compiler)
        assemble(emit(compiler,src),dst)
if __name__=='__main__':
    compile_native(Path(sys.argv[1]),Path(sys.argv[2]).resolve())
