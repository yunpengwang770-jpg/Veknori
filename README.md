# Veknori 0.25 Beta 1 · 维诺里

面向开发者和 AI Agent 的小型编译语言。支持在同一程序中混用中缀表达式和栈操作，导出带源码位置的 JSON 程序，按节点验证修改。适用于本地整数计算、数据流处理和语言实验。当前为开发预览版。

**[下载 Beta 1](https://github.com/yunpengwang770-jpg/Veknori/releases/tag/v0.25.0-beta.1)** · [试用指南](BETA.md) · [数据库与原生编译实验](LAB.md) · [Apache 2.0](LICENSE)

## Veknori 能做什么

假设一个 Agent 把「乘以 3」写成了「加 3」。Veknori 可以定位运算符所在的程序节点，逐个尝试替换，再运行项目测试。只有一个候选通过时才会另存结果。出现多解时，工具会停下来，让开发者补充测试。

| 任务 | 可用功能 | 示例 |
|---|---|---|
| 理解一处改动 | 导出带源码行号的 JSON，列出显式依赖和受影响的调用者 | `veknori context demo --function total` |
| 修复计算错误 | 检查节点旧值，测试单个运算符替换，保留原文件 | [修复示例](examples/repair) |
| 汇总订单 | 读取 CSV 和 JSON 配置，按整数分计算折扣并生成报表 | [订单程序](examples/orders/main.vkn) |
| 编写和测试工具 | 创建项目、锁定本地依赖、运行测试、通过 Clang 生成可执行文件 | [流水统计](examples/ledger/main.vkn) |
| 编辑源码 | VS Code 高亮、代码片段、当前文件内的变量与函数补全 | [编辑器插件](editor) |

### 试一次自动修复

在源码目录运行下列命令。第一次输出 11，修复后的程序对同一输入输出 24。

```sh
echo 8 | python3 veknori.py run examples/repair
python3 veknori.py repair examples/repair --to candidate.json
echo 8 | python3 veknori.py run candidate.json
```

修复器在本机枚举候选，无需模型 API。测试只能覆盖已列出的情况。请只对可信且无副作用的程序执行修复，因为每次尝试都会运行代码。

### 测试范围

在 Apple Silicon Mac 上，订单示例处理了 10 万行含中文、逗号、引号和换行的 CSV，金额与 Python 独立计算一致。[查看验收记录](proof/beta.txt)。Windows 和 Linux 已完成两个示例的交叉编译，原生验证进度见 [Actions](https://github.com/yunpengwang770-jpg/Veknori/actions)。完整编译链依赖 Python 和 Clang，ARM64 自举限于语言子集。

## 快速开始

已在 Apple Silicon macOS、Python 3.9.6 和 Clang 上实测。需要 Python 3.9 或更新版本和 Clang。源码解压后进入根目录即可执行以下命令，无需安装。若下载的文件缺少执行权限，请先运行 `chmod +x veknori *.command native/standalone.sh`。

    ./veknori doctor
    ./veknori init demo
    ./veknori test demo
    echo '25 4' | ./veknori run demo
    ./veknori build demo demo/total
    echo '25 4' | ./demo/total

两个运行结果都应为 100。编译生成的程序可以在本机独立运行。已有输出文件默认拒绝覆盖。确认是自己的旧构建产物后可加 --force。

使用单独提供的 wheel 时，可在安装包所在目录执行以下命令。安装后将示例中的 ./veknori 换成 veknori。wheel 包含编译器和运行时头文件，示例、研究工具和实验记录在源码包里。

    python3 -m venv .venv
    source .venv/bin/activate
    python3 -m pip install --no-index ./veknori-0.25.0b1-py3-none-any.whl
    veknori --version

## 例子与语法

    fn subtotal unit:int count:int -> int
      [unit * count]
    end
    fn main -> int
      read =unit read =count
      [subtotal(unit, count) + 50]
    end

每个函数最后留下一个返回值。main 的整数结果自动输出并附加换行。read 读取空白分隔的有符号整数，hasinput 跳过空白并检测是否还有输入。write 输出字符串，say 额外换行，print 输出整数并换行。双引号字符串遵循 JSON 转义。# 开头的注释延续到行末。use math 在入口目录加载 math.vkn。

单行方括号内支持变量、函数调用、括号、整数四则运算、取余和单次比较。除法向零截断，余数随被除数。整型是 64 位有符号值，溢出加减乘按二进制回绕。建议使用普通十进制，避免保留字。方括号外继续支持 2 3 + 这样的栈操作。分支用 条件 if ... else ... end，循环体结束处须再次留下布尔条件。静态检查不能取代构建或运行测试。

### 流水汇总

    ./veknori test examples/ledger
    ./veknori run examples/ledger < examples/ledger/sample.txt

每项为整数分，负数表示支出，输入结束时输出笔数、收入、支出及净额。单笔绝对值不超过十亿分，最多一亿笔。内置样例净额 1700 分。非法输入返回非零状态。tests/smoke.py 还会用固定随机种子生成 10 万笔数据，与 Python 独立计算核对。

## Agent 开发流程

    ./veknori check demo
    ./veknori context demo --function total
    ./veknori ir demo > demo/program.json
    printf '%s\n' '{"id":"total.2","old":"*","new":"+"}' > demo/edit.json
    ./veknori patch demo/program.json demo/edit.json --verify-to demo/candidate.json

示例故意将乘法改成加法。原项目测试应拒绝它并返回非零状态。--verify-to 只有全部通过才新建候选 JSON，原始源码和程序均保持不变。省略此选项只做静态校验并输出 JSON。旧节点值必须吻合，结构节点不允许直接替换。候选 IR 仍需自行审查，不能自动同步回 .vkn。

context 输出目标函数、显式依赖和受影响的上游函数，不能完整反映运行时隐式回调。词级类型错误和中缀错误提供文件及行号，部分全局错误只有 JSON 消息。test 读取入口同目录下的 tests.json，使用 input、output 及可选的 exit、stderr，每项独立进程限时 5 秒。工具没有沙箱，仅运行可信项目。

## 复现与发布状态

- python3 tests/smoke.py 及 python3 tests/expressions.py 检查项目流程、中缀语法与兼容性。不要用 -O 禁用断言。
- ./复测.command 执行并行、事务、索引、千万次读写、ARM64 子集自举与差分验证。数据库是本机实验服务，不要存唯一副本。详情见 LAB.md。
- proof/install.txt 为干净虚拟环境安装后运行测试的记录，proof/core.txt 是核心复测输出。GitHub Actions 配置位于 .github/workflows/ci.yml。
- 0.19 历史新旧语法实测见 proof/models.csv。Veknori infix 是中缀，Veknori 是原栈式。分别用两款同系列 Qwen2.5-Coder Instruct Q4_K_M 模型各做 12 题。中缀公式由测试框架添加外层方括号。每次首答限制 64 输出 Token，温度 0，种子 73，41 个输入必须全对。每组 24 题，中缀与栈式均对 3 题，Python 5 题，Rust 2 题。不能推导完整软件开发成本或语言优劣。安装 rustc 后，在副本中执行 python3 models.py --recheck 可复判。原始模型权重不随包提供。
