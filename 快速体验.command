#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
root="$PWD"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
./veknori --version
./veknori doctor
echo '收支流水示例'
./veknori run examples/ledger < examples/ledger/sample.txt
echo '订单报表（金额为分）'
cp -R examples/orders "$d/orders"
(cd "$d/orders"; "$root/veknori" run main.vkn)
echo '修改错误的加法，并在新输入上验证'
./veknori repair examples/repair --to "$d/fixed.json"
printf '8\n' | ./veknori run "$d/fixed.json"
echo '体验完成。订单净额应为 4050，修复后 8 乘 3 应为 24。'
if [ -t 0 ]; then read -p '回车关闭' answer; fi
