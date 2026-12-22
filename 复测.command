#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
python3 parallel.py
python3 atomic.py
python3 check.py
python3 ten.py
python3 native/validate.py
./native/standalone.sh
echo '本机核心复测完成。模型与 Redis 对照需额外依赖，详见 README。'
if [ -t 0 ]; then read -p '回车关闭' answer; fi
