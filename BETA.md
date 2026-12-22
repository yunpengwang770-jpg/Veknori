# Veknori 0.25 Beta 1 试用指南

公开测试版，采用 Apache License 2.0。适合在 macOS 上编写小型数据工具和试验受测试约束的代码修改。不要运行不可信源码、程序 IR 或修复候选。文件访问使用当前用户权限，测试进程没有沙箱。

## 三分钟体验

Apple Silicon Mac 请先具备 Python 3.9+ 和 Clang。解压后在源码目录运行 ./快速体验.command。它在临时目录处理示例，不修改原始数据。独立安装时请在解压包根目录执行：

    python3 -m venv .venv
    source .venv/bin/activate
    python3 -m pip install --no-index ./veknori-0.25.0b1-py3-none-any.whl
    veknori doctor
    veknori init demo
    veknori test demo
    echo "25 4" | veknori run demo

预期两项测试通过，最后输出 100。已安装的工具在虚拟环境中可用。无需安装时，在源码目录用 ./veknori 替代 veknori。以下命令假定已安装工具，在源码目录中运行。

## 0.20 数据处理

    cd examples/orders
    veknori run main.vkn
    cat summary.json

示例从当前工作目录读配置和订单，按总价折扣后向零取整，生成 {"shop":"维诺里小店","rows":2,"net_cents":4050}。summary.json 已存在时拒绝再次写入，请另存旧报表再试。不要在保存唯一数据的目录运行不熟悉的程序。

| 栈输入和指令 | 结果 |
|---|---|
| a b text.join、s text.trim | 拼接或去掉两端 ASCII 空白 |
| s text.int、n text.of | 十进制字符串与有符号 64 位整数互转 |
| path file.read、path content file.create | 文本读取或独占创建，无法覆盖已有路径 |
| object key json.get | 区分大小写的顶层键，字符串返回解码内容，其余返回 JSON 文本 |
| s json.quote | 按 JSON 字符串转义并加引号 |
| text csv.parse、table csv.rows | 解析逗号分隔文本为句柄、查询行数 |
| table row csv.columns、table row col csv.cell | 列数、单元格，行列从零开始 |

采用 C 字符串，使用无空字符的 UTF-8 文本，JSON 不支持内嵌 NUL，数字按 cJSON 双精度处理。文件上限 16 MiB，文本分配累计上限 64 MiB，每进程至多 31 张表，每张最多 1048576 个单元格。文本和表格持有到进程退出。适合短批处理。数据错误会终止程序。JSON 实现引用 Dave Gamble 及贡献者的 cJSON v1.7.19，源码与 MIT 许可位于 src/veknori/vendor，来源 https://github.com/DaveGamble/cJSON/tree/v1.7.19 。该第三方许可仅适用于对应组件。

## 0.21 本地依赖

    mkdir toolkit
    cd toolkit
    echo 'fn half x:int -> int [x / 2] end' > half.vkn
    veknori add half.vkn
    veknori deps
    printf 'use deps/half\nfn main -> int 100 @half end\n' > main.vkn
    veknori run

应输出 50。add 复制本地单文件模块并记录 SHA-256 到 veknori.lock。入口目录中所有已锁定模块在编译前校验。依赖来源与授权需自行确认，锁文件只用于检测变更。尚无在线仓库、版本求解或传递依赖。

## 0.22 VS Code

在扩展面板的菜单选择 Install from VSIX，选中发布包里的 Veknori-0.25-beta1.vsix。打开 .vkn 文件，输入 csv. 或 @ 后触发补全。vmain 和 vfn 可插入代码片段。仅提供文本高亮、内置词和当前文件的符号补全。无远程服务。editor/host-test.js 是扩展宿主测试。

## 0.23 自动修复

    veknori context examples/repair
    veknori repair examples/repair --to candidate.json
    echo 8 | veknori run candidate.json

示例将 x + 3 改成 x * 3，结果 24。命令枚举一次算术或比较符替换，用项目 tests.json 验收，原程序必须失败，至少有两条测试，最多 32 个候选。只有单个通过者才输出新 JSON，原始文件保留。多解、无解或目标已存在均拒绝写入。测试期间会多次实际执行程序，副作用不能回滚，请仅用于可信、无副作用的项目。工具不调用大模型，测试通过不代表对所有输入正确。

## 0.24 与 0.25 验收界限

- macOS ARM64 实测安装和运行。python3 tests/beta.py veknori 检查新能力，./复测.command 复测旧功能。证据见 proof/beta.txt、install.txt、core.txt。
- VS Code 1.151.1 在隔离路径安装 VSIX，开发宿主激活与补全测试见 proof/vsix.txt 和 host.txt。未逐项人工核对配色。
- Zig 0.13.0 为收支和订单示例生成 Linux x86_64 ELF、Windows x86_64 PE 文件，见 proof/cross.txt。复现命令为 ZIG=/path/to/zig ./tests/cross.sh。未在两种操作系统原生执行。远程测试状态请查看 GitHub Actions。数据库使用 POSIX，独立原生子集仅适合 Apple ARM64。
- 0.19 的模型实验记录保留用于历史对照，未在本版重跑。欢迎反馈最小可复现程序、版本、系统、预期和实际输出，请勿附上私人业务数据。
