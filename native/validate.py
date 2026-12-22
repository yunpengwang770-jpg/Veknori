from build import *
with tempfile.TemporaryDirectory() as d:
    folder=Path(d)
    compiler=bootstrap(folder)
    for name,source,inputs in [
        ('digits',(base/'count.vkn').read_text(),[b'',b'abc13546',bytes(range(256))]),
        ('sum','fn main -> int bytein =i 0 =s i 0 > while i s + =s i 1 - =i i 0 > end s end',[bytes([i]) for i in range(25)]),
        ('math','fn main -> int bytein =x x 48 - 7 / x 48 - 3 % + 11 * end',[bytes([i]) for i in range(0,256,5)]),
        ('echo','fn main -> int bytein =c c 0 >= while c byteout bytein =c c 0 >= end 7 end',[bytes(range(256)),b'hello']),
        ('nested','fn main -> int bytein =x 0 =y x 0 > while x 2 % 0 == if x 10 > if y x + =y end end x 1 - =x x 0 > end y end',[bytes([i]) for i in range(32)])]:
        src=folder/'test.vkn';src.write_text(source)
        run(sys.executable,base.parent/'veknori.py','build',src,folder/'ref','--force')
        assemble(emit(compiler,src),folder/'app')
        for data in inputs:
            ref=run(folder/'ref',input=data,timeout=3)
            got=run(folder/'app',input=data,timeout=3)
            if got!=ref:raise ValueError((name,data,got,ref))
        print('PASS',name,len(inputs))
