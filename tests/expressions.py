from pathlib import Path
import tempfile,subprocess as sp
cli=Path(__file__).resolve().parents[1]/'veknori'
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/'main.vkn'
    for expr,expected in [('2+3*4',14),('(-8+2)/4',-1),('-5%2',-1),('twice(twice(4)+2)',20),('1+2*3',7)]:
        path.write_text(f'fn twice x:int -> int [x*2] end\nfn main -> int [{expr}] end')
        assert int(sp.check_output([cli,'run',path]))==expected
    for expr in ['x.y','3**2','1/','(1+2','[4]','1.1']:
        path.write_text(f'fn main -> int [{expr}] end')
        assert sp.run([cli,'check',path],capture_output=True).returncode!=0
    path.write_text('fn main -> int "[abc]" say 3 4 + end # [broken')
    assert sp.check_output([cli,'run',path])==b'[abc]\n7\n'
    print('PASS precedence, division, remainder, nested calls, invalid forms, quoted brackets, legacy syntax')
