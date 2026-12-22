#!/bin/sh
set -eu
: "${ZIG:=zig}"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
for name in ledger orders; do
  python3 veknori.py c examples/$name > "$d/$name.c"
  for target in x86_64-linux-musl x86_64-windows-gnu; do
    out="$d/$name-$target"
    case "$target" in *windows*) out="$out.exe";; esac
    "$ZIG" cc -std=c11 -O2 -fwrapv -target "$target" "$d/$name.c" -o "$out"
    echo "$name $target"
    file -b "$out"
  done
done
