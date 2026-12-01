"""Compile fixed upper row write and erase probes from pinned Early Arrival."""
import argparse,hashlib,json,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import dock,firmware
ROW=0x14000
CAPACITY=0x20000
START=0xfb00
EXPECTED="cc40ad065187dfe035f4b18194b7da37984bf2adf040044e49839ae0727527e7"
PATTERN=bytes((17+i*29)%256 for i in range(256))
def sha(b):return hashlib.sha256(b).hexdigest()
def build(clear):
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);o=d/"probe.o";elf=d/"probe.elf";code=d/"probe.bin"
        subprocess.run(["clang","--target=arm-none-eabi","-mcpu=cortex-m0plus","-mthumb","-Oz","-std=c11",
            "-ffreestanding","-fno-builtin","-fno-unwind-tables","-fno-asynchronous-unwind-tables",
            "-fno-stack-protector","-fomit-frame-pointer","-Wall","-Wextra","-Werror",
            "-DPROBE_CLEAR="+str(int(clear)),"-c",str(ROOT/"upper_probe/probe.c"),"-o",str(o)],check=True)
        subprocess.run(["ld.lld","--no-undefined","-T",str(ROOT/"upper_probe/probe.ld"),str(o),"-o",str(elf)],check=True)
        subprocess.run(["llvm-objcopy","-O","binary","--only-section=.text",str(elf),str(code)],check=True)
        syms=subprocess.check_output(["llvm-nm","--defined-only",str(elf)],text=True)
        entry=int(next(x.split()[0] for x in syms.splitlines() if x.split()[-1]=="probe_service"),16)|1
        data=code.read_bytes()
    return {"code":data.hex(),"code_sha256":sha(data),"entry":entry}
def apply(base,spec):
    data=bytes.fromhex(spec["code"])
    if sha(data)!=spec["code_sha256"] or spec["entry"]!=START|1 or not 0<len(data)<=dock.ROW_END-START:
        raise ValueError("unrecognized probe payload")
    out=bytearray(base)
    firmware.extension(out,START,data)
    firmware.replace(out,0x8904,firmware.word(0x5c75),firmware.word(spec["entry"]))
    firmware.replace(out,0x61a8,firmware.word(0x20000e24),firmware.word(0x20001300))
    return bytes(out)
def base_images(backup,stock):
    prefix,images=firmware.images(backup,stock)
    base=images["early-arrival"]
    full=prefix+base+b"\xff"*(CAPACITY-dock.READ_END)
    if sha(full)!=EXPECTED:raise ValueError("exact physical backup reconstruction mismatch")
    return prefix,base,full
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--backup",type=Path,required=True);p.add_argument("--stock",type=Path,required=True)
    p.add_argument("--bundle",type=Path,required=True)
    a=p.parse_args()
    _,base,_=base_images(a.backup,a.stock)
    manifest={"format":1}
    for name in ("write","clear"):
        spec=build(name=="clear");spec["image_sha256"]=sha(apply(base,spec));manifest[name]=spec
    a.bundle.write_text(json.dumps(manifest,indent=2)+"\n")
    print("UPPER_PROBE_BUNDLE",json.dumps(manifest,separators=(",",":")),flush=True)
if __name__=="__main__":main()
