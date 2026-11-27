#!/usr/bin/env bash
# Exact tested toolchain: clang/LLD 17.0.0 (Swift LLVM build 10999b6d).
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
clang --target=arm-none-eabi -mcpu=cortex-m0plus -mthumb -Os -ffreestanding -fno-builtin -fno-unwind-tables -fno-asynchronous-unwind-tables -c controller.c -o "$tmp/ext.o"
ld.lld -Ttext=0xa040 --defsym=sensor=0x8d19 --defsym=shutdown_stock=0x8a95 --defsym=pos_a=0x8af1 --defsym=pos_b=0x8b91 --defsym=neg_a=0x8b41 --defsym=neg_b=0x8be1 --defsym=save_stock=0x5c35 --defsym=stock_driver=0x8c31 --entry=service "$tmp/ext.o" -o "$tmp/ext.elf"
llvm-objcopy -O binary --only-section=.text "$tmp/ext.elf" "$tmp/ext.bin"
python - "$tmp/ext.bin" <<'PY'
from pathlib import Path
import sys
from build import PAYLOAD
assert Path(sys.argv[1]).read_bytes()==PAYLOAD
print('PASS: independently rebuilt exact compiled payload')
PY
