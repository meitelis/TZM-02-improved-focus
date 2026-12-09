"""One direct stock-image build; no dependency on patched Early Arrival images."""
import argparse, json, struct, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import dock, firmware
START=0xf900
LITERALS={0x5db4:(0x8931,"sample_retry"),0x5db8:(0x8a09,"arrival"),
          0x54bc:(0x8a49,"request"),0x8904:(0x5c75,"service")}
CALLS={0x549e:("074b9847","idle_request"),0x5cc8:("094b9847","timeout")}
ENTRY_NAMES={name for _,name in (*LITERALS.values(),*CALLS.values())}
# Original profile 24 (f/1.4) passes 750 tenths of a mm to stock encoder.
# 570 and 580 both resolve to stock wire code 85 (58 mm). Keep every other
# profile parameter, including alternate/parking behavior, untouched.
FOCAL_ADDRESS=0x5444
def bl(address,entry):
    delta=(entry&~1)-(address+4)
    if not 0<=delta<0x400000 or delta%2:raise ValueError("unexpected BL extent")
    return struct.pack("<HH",0xf000|(delta>>12),0xf800|((delta>>1)&0x7ff))
def apply(stock,spec,custom=False):
    code=bytes.fromhex(spec["code"]);entries=spec["entries"]
    if spec["format"]!=1 or set(entries)!=ENTRY_NAMES:
        raise ValueError("unknown control manifest")
    if not 0<len(code)<=dock.ROW_END-START or any(v%2!=1 or not START<=v-1<START+len(code) for v in entries.values()):
        raise ValueError("code or entry outside safe extent")
    out=bytearray(stock)
    firmware.extension(out,START,code)
    for address,(old,name) in LITERALS.items():
        firmware.replace(out,address,firmware.word(old),firmware.word(entries[name]))
    for address,(old,name) in CALLS.items():
        firmware.replace(out,address,bytes.fromhex(old),bl(address,entries[name]))
    # Exactly four live bytes: RESYNC, SETTLING, PREVIOUS (16-bit).
    firmware.replace(out,0x61a8,firmware.word(0x20000e24),firmware.word(0x20001004))
    if custom:
        firmware.replace(out,FOCAL_ADDRESS,firmware.word(750),firmware.word(580))
    return bytes(out)
def compile_code(new_arrival=False):
    with tempfile.TemporaryDirectory() as td:
        def run(program,*args):
            if sys.platform=="win32": program+=".exe"
            return subprocess.check_output([program,*args],cwd=td,text=True)
        run("clang","--target=arm-none-eabi","-mcpu=cortex-m0plus","-mthumb","-Oz",
            "-ffreestanding","-fno-builtin","-fomit-frame-pointer","-fno-stack-protector",
            "-fno-unwind-tables","-Wall","-Wextra","-Werror","-c",
            *(["-DNEW_ARRIVAL_31"] if new_arrival else []),
            str(ROOT/"clean/control.c"),"-o","control.o")
        run("ld.lld","--no-undefined","-T",str(ROOT/"clean/control.ld"),"control.o","-o","control.elf")
        run("llvm-objcopy","-O","binary","--only-section=.text","control.elf","control.bin")
        entries={}
        for line in run("llvm-nm","--defined-only","control.elf").splitlines():
            p=line.split()
            if p[-1] in ENTRY_NAMES:entries[p[-1]]=int(p[0],16)|1
        return {"format":1,"code":(Path(td)/"control.bin").read_bytes().hex(),"entries":entries}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("specimens",type=Path);p.add_argument("manifest",type=Path)
    p.add_argument("--new-arrival-31",action="store_true",help="build the 3.1 settling candidate")
    a=p.parse_args()
    _,images=firmware.images(a.specimens/"TZM02-backup-20261126-165713",a.specimens/"TZM-02-VER-1-3-0.bin")
    spec=compile_code(a.new_arrival_31)
    spec["image_sha256"]=dock.digest(apply(images["stock"],spec))
    spec["custom_sha256"]=dock.digest(apply(images["stock"],spec,True))
    a.manifest.write_text(json.dumps(spec,indent=2)+"\n")
    print("CLEAN_MANIFEST",json.dumps(spec,separators=(",",":")),flush=True)
if __name__=="__main__":main()
