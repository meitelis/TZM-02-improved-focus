"""Build the Early Arrival 2.0 patch manifest without USB access."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import dock
import firmware

START = 0xfa10
HOOKS = {
    0x5da8: (0x55e5, "receive"),
    0x55d4: (0x5e89, "stage"),
    0x58c4: (0x5e89, "stage"),
    0x5bf4: (0x5e89, "stage"),
    0x5db8: (0x8a09, "arrival"),
    0x8904: (0x5c75, "service"),
    0x54bc: (0x8a49, "request"),
    0xf9c0 + len(firmware.IDLE) - 4: (0x8a49, "request"),
}
def compile_code(maintenance=False):
    with tempfile.TemporaryDirectory() as temp:
        dest = Path(temp)
        def run(*cmd):
            program, *args = cmd
            if sys.platform == "win32":
                program += ".exe"
            return subprocess.check_output([program, *args], cwd=dest, text=True)
        run("clang", "--target=arm-none-eabi", "-mcpu=cortex-m0plus", "-mthumb",
            "-Oz", "-ffreestanding", "-fno-builtin", "-fomit-frame-pointer",
            "-fno-stack-protector", "-fno-unwind-tables", "-Wall", "-Wextra",
            "-Werror", "-c", HERE/("clear.c" if maintenance else "control.c"), "-o", "control.o")
        script = ROOT/"upper_probe/probe.ld" if maintenance else HERE/"control.ld"
        run("ld.lld", "--no-undefined", "-T", script, "--entry=service", "control.o", "-o", "control.elf")
        run("llvm-objcopy", "-O", "binary", "--only-section=.text", "control.elf", "control.bin")
        symbols = {}
        for line in run("llvm-nm", "--defined-only", "control.elf").splitlines():
            fields = line.split()
            if fields[-1] in {v[1] for v in HOOKS.values()}:
                symbols[fields[-1]] = int(fields[0], 16) | 1
        return {"format": 1, "code": (dest/"control.bin").read_bytes().hex(), "entries": symbols}

def apply(base, spec, maintenance=False):
    code = bytes.fromhex(spec["code"])
    entries = spec["entries"]
    hooks = {0x8904: (0x5c75, "service")} if maintenance else HOOKS
    start = 0xfb00 if maintenance else START
    if spec["format"] != 1 or set(entries) != {v[1] for v in hooks.values()}:
        raise ValueError("unrecognized patch format")
    if any(not (start <= v-1 < start+len(code) and v%2) for v in entries.values()):
        raise ValueError("entry outside code")
    image = bytearray(base["early-arrival" if maintenance else "v2"])
    firmware.extension(image, start, code)
    for address, (old, name) in hooks.items():
        firmware.replace(image, address, firmware.word(old), firmware.word(entries[name]))
    firmware.replace(image, 0x61a8, firmware.word(0x20000e24), firmware.word(0x20001300))
    return bytes(image)

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("specimens", type=Path)
    p.add_argument("bundle", type=Path)
    p.add_argument("--maintenance", action="store_true")
    args = p.parse_args()
    _, images = firmware.images(args.specimens/"TZM02-backup-20261126-165713",
                                args.specimens/"TZM-02-VER-1-3-0.bin")
    spec = compile_code(args.maintenance)
    spec["image_sha256"] = dock.digest(apply(images, spec, args.maintenance))
    args.bundle.write_text(json.dumps(spec, indent=2)+"\n")
    print("Compiled", len(bytes.fromhex(spec["code"])), "bytes.", spec["image_sha256"])
