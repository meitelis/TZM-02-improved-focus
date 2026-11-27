#!/usr/bin/env bash
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
project=$(pwd)
samples="$project/private-inputs/specimens"
stock="$samples/TZM-02-VER-1-3-0.bin"
backup="$samples/TZM02-backup-20261126-165713"
results="$project/af-results"
mkdir -p "$results"
(cd "$samples" && sha256sum --check SHA256SUMS)
cd af-audit
python check_af.py "$stock" "$backup" | tee "$results/af-regression.txt"
python replay_calibration.py "$stock" "$backup/calibration.bin" | tee "$results/prior-calibrated.txt"
python pid_replay.py "$stock" "$backup/calibration.bin" | tee "$results/timeout-reversals.txt"
python history_audit.py "$stock" "$backup/calibration.bin" | tee "$results/patch-history.csv"
python listing.py "$stock" > "$results/instructions.txt"
python rollback_model.py "$stock" "$backup" | tee "$results/rollback.txt"
python ../candidate/test_install_stock_af_recovery.py "$stock" > "$results/prior-rollback.txt"
for script in test_v67_subset test_irq_v67 test_stock_active_gate test_stock_af_research test_stock_endpoint_candidate; do
    python "history/$script.py" "$stock" | tee "$results/$script.txt"
done
scratch=$(mktemp -d)
table="$scratch/Firmware.cs"
curl -fsSL --retry 2 'https://raw.githubusercontent.com/simeonpilgrim/nikon-firmware-tools/de8019ee30db7fe7bc61e520da289078ae82dcaa/firmware%20decode/firmware%20decode/Firmware.cs' -o "$table"
python body_queue.py "$table" "$samples/Z6_2_0170.bin" "$samples/Z_9_0533.bin" "$samples/Z_8_0312.bin" | tee "$results/body-queues.txt"
7z x -so "$samples/F-FTZ-V0110W.exe" 'FTZUpdate/MAFTZ0110.bin' > "$scratch/MAFTZ0110.bin"
cmp "$samples/MAFTZ0110.bin" "$scratch/MAFTZ0110.bin"
python compare_nikkor_50f14.py "$samples/MAFTZ0110.bin" "$samples/MLZ50F140101.bin" "$stock" > "$results/lens-comparison.txt"
mkdir "$scratch/opcode"
rxsrc=https://raw.githubusercontent.com/RTEMS/sourceware-mirror-binutils-gdb/binutils-2_45
curl -fsSL --retry 2 "$rxsrc/opcodes/rx-decode.c" -o "$scratch/rx-decode.c"
curl -fsSL --retry 2 "$rxsrc/include/opcode/rx.h" -o "$scratch/opcode/rx.h"
(cd "$scratch" && sha256sum --check "$project/af-audit/rx-sources.sha256")
echo '#define ARRAY_SIZE(a) (sizeof(a)/sizeof(a[0]))' > "$scratch/sysdep.h"
echo '#define ATTRIBUTE_UNUSED __attribute__((unused))' > "$scratch/ansidecl.h"
touch "$scratch/libiberty.h"
cc -shared -fPIC -O2 -I"$scratch" "$scratch/rx-decode.c" -o "$scratch/rx.so"
python lens_trace.py "$scratch/rx.so" "$samples/MAFTZ0110.bin" "$samples/MLZ50F140101.bin" | tee "$results/lens-rx-trace.txt"
python -c 'import sys; from pathlib import Path; from candidate import build; Path(sys.argv[2]).write_bytes(build(Path(sys.argv[1]).read_bytes()))' "$stock" "$results/gated-feedback.offline-image"
(cd "$results" && sha256sum *.txt *.csv *.offline-image > SHA256SUMS)
