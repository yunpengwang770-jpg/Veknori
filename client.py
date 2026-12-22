import socket,sys
def request(*args):
    raw=[str(s).encode('ascii') for s in args]
    return b'*%d\r\n'%len(raw)+b''.join(b'$%d\r\n'%len(s)+s+b'\r\n' for s in raw)
def receive(f):
    line=f.readline()
    if not line:raise EOFError('server closed connection')
    if line.startswith(b'$') and int(line[1:])>=0:line+=f.read(int(line[1:])+2)
    return line
if __name__=='__main__':
    with socket.create_connection(('127.0.0.1',int(sys.argv[1])),timeout=5) as s:
        s.sendall(request(*sys.argv[2:]))
        print(receive(s.makefile('rb')).decode().strip())
