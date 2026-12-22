## 0.14 并行归约和数据库分片

compute.vkn 中的 read read parallel.work 读取项数和线程数，调用单参数函数并将分段结果求和。支持 1 至 64 个 pthread 工作线程，禁止工作函数及其调用链使用共享池或常见 I/O。范围为空、不能整除和共享访问的检查见 parallel.py。工作函数仍须避免溢出、递归失控等风险。proof/core.txt 的耗时包含进程启动。

数据库以键选 8 个存储分区，同一区的操作串行，跨区按编号加锁。每个分区持有独立的分页池，日志仍是共享文件。C 提供线程、锁、分页和协议，Veknori 提供桶索引、查找、删除和过期等逻辑。并行计算成绩不可外推到数据库。

## 0.15 事务和压缩

    python3 veknori.py build database.vkn db
    VEKNORI_LOG="$PWD/data.aof" ./db

服务输出回环端口，另开终端用 python3 client.py 端口 SET a 123 和 python3 client.py 端口 GET a 访问。支持 RESP2 数组形式的 PING、GET、SET 可选 PX、DEL、PTTL、PEXPIRE。键和值分别限 64、256 字节非空可见 ASCII，不含空格。只在可信本机使用，无鉴权。最多 64 个客户端，约 30 秒空闲关闭。请使用新日志，不要让旧版本读取新版事务日志。

MSET a 1 b 2 与 MGET a b 固定双键。事务需保持同一连接，在 MULTI 后排队最多八个无 TTL 的 SET 或单键 DEL，EXEC 一次提交，DISCARD 放弃。错误队列拒绝提交，断开未提交连接自动丢弃。EXEC 短时锁住全部分区。示例和验收见 atomic.py。命令处理与事务日志在 src/veknori/store.h。无需 Redis 即可运行。

服务停止后执行 python3 compact.py data.aof。先备份重要文件。工具会保留最新未过期的记录，通过临时文件替换旧日志。操作需独占，压缩期间不要启动服务。每次事务写成一行，回复前刷新文件缓冲，后台约每秒同步。只测试了进程终止与不完整尾行，未验证断电、损坏或磁盘写满。未实现通用事务或在线压缩。

ten.py 使用四连接，每批 100 条，50 万键反复覆盖 10 轮，每轮各 50 万次写读并逐字节验证，压缩后再读全部键。重复值相同，另有 atomic.py 的变值检查。verify.py 可附加 Redis 7.2.7 可执行文件路径运行百万次对照，仅一次，不能作为全面排名。

## 0.16 ARM64 后端与 0.17 自举

    python3 native/compile.py native/count.vkn ./count
    printf 'Veknori v0.18 / 2026' | ./count
    ./native/standalone.sh

示例输出 7。compile.py 使用旧前端检查类型，再从 seed.s 组装编译器，由其直接发出 Apple ARM64 汇编，系统 as、ld 和 libSystem 完成链接。只支持一个 fn main -> int、单个小写字母命名的局部变量、0 至 65535 整数、加减乘除余数、比较、布尔运算、if 无 else、while、bytein 和 byteout。最多五层控制流，按空白分词。不要直接将不可信源码送给裸编译器，裸入口没有完整语法与类型检查。完整数据库、并发、模块、字符串、通用函数仍走原 Python/C11 编译路径。

native/compiler.vkn 是参与自编译的实际源码。make_source.py 是可读的代码生成模板，用于将汇编字符串展开为 byteout 指令。native/validate.py 使用原编译器生成初始种子，再连续自编译三代并比较汇编，另对 5 个程序共 114 个输入与原路径做差分。standalone.sh 从附带的 seed.s 开始，三轮都不调用 Python 或 C 前端。比较的是汇编文本，未声称整个工具链自举。build.py 是内部测试驱动，对自定义程序使用 compile.py。

