#!/bin/sh
set -eu
cd "$(dirname "$0")"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
sdk=$(xcrun --show-sdk-path)
version=$(sw_vers -productVersion)
link_arm(){
    as -arch arm64 -o "$d/unit.o" "$1"
    ld -arch arm64 -platform_version macos "$version" "$version" -syslibroot "$sdk" -lSystem -o "$2" "$d/unit.o"
}
link_arm seed.s "$d/start"
for n in 1 2 3; do
    "$d/start" < compiler.vkn > "$d/next.s"
    cmp seed.s "$d/next.s"
    link_arm "$d/next.s" "$d/start"
    echo "PASS native generation $n"
done
"$d/start" < count.vkn > "$d/count.s"
link_arm "$d/count.s" "$d/count"
result=$(printf 'Veknori v0.18 / 2026' | "$d/count")
test "$result" = 7
echo "PASS digit count $result"
