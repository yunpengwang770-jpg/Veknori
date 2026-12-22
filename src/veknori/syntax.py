import ast,re
class Error(Exception):pass
OPS={ast.Add:'+',ast.Sub:'-',ast.Mult:'*',ast.Div:'/',ast.Mod:'%',ast.Lt:'<',ast.LtE:'<=',ast.Gt:'>',ast.GtE:'>=',ast.Eq:'==',ast.NotEq:'!='}
def postfix(n):
    if isinstance(n,ast.Name) and re.fullmatch('[A-Za-z][A-Za-z0-9_]*',n.id):return [n.id]
    if isinstance(n,ast.Constant) and type(n.value)==int:return [str(n.value)]
    if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub):return ['0']+postfix(n.operand)+['-']
    if isinstance(n,ast.BinOp) and type(n.op) in OPS:
        return postfix(n.left)+postfix(n.right)+[OPS[type(n.op)]]
    if isinstance(n,ast.Compare) and len(n.ops)==1 and type(n.ops[0]) in OPS:
        return postfix(n.left)+postfix(n.comparators[0])+[OPS[type(n.ops[0])]]
    if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and not n.keywords:
        return [w for arg in n.args for w in postfix(arg)]+['@'+n.func.id]
    raise Error('unsupported infix expression')
def expand(line):
    def replace(m):
        s=m[0]
        if s[0]!='[':return s
        if len(s)>2048 or not s.endswith(']'):raise Error('invalid or unclosed expression')
        try:return ' '+' '.join(postfix(ast.parse(s[1:-1].strip(),mode='eval').body))+' '
        except SyntaxError as e:raise Error('invalid infix expression') from e
    return re.sub(r'"(?:[^"\\]|\\.)*"|#.*|\[[^\]]*\]?',replace,line)
