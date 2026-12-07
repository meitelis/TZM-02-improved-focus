"""Build the clean-custom control unit with bounded negotiation snapshots."""
import argparse,json,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"clean"))
import build_clean as clean
dock,firmware=clean.dock,clean.firmware
LITERALS={**clean.LITERALS,0x8904:(0x5c75,"logged_service"),
          0x5da8:(0x55e5,"receive"),0x55d4:(0x5e89,"stage"),
          0x58c4:(0x5e89,"stage"),0x5bf4:(0x5e89,"stage")}
CALLS=clean.CALLS
NAMES={name for _,name in (*LITERALS.values(),*CALLS.values())}
START=clean.START
def apply(stock,spec):
    code=bytes.fromhex(spec["code"]);entries=spec["entries"]
    if spec["format"]!=1 or set(entries)!=NAMES:
        raise ValueError("unrecognized negotiation manifest")
    if not 0<len(code)<=dock.ROW_END-START or any(v%2!=1 or not START<=v-1<START+len(code) for v in entries.values()):
        raise ValueError("code or entry outside safe extent")
    out=bytearray(stock)
    firmware.extension(out,START,code)
    for address,(old,name) in LITERALS.items():
        firmware.replace(out,address,firmware.word(old),firmware.word(entries[name]))
    for address,(old,name) in CALLS.items():
        firmware.replace(out,address,bytes.fromhex(old),clean.bl(address,entries[name]))
    firmware.replace(out,0x61a8,firmware.word(0x20000e24),firmware.word(0x20001300))
    firmware.replace(out,clean.FOCAL_ADDRESS,firmware.word(750),firmware.word(580))
    return bytes(out)
def compile_code():
    with tempfile.TemporaryDirectory() as td:
        def run(*cmd):return subprocess.check_output(cmd,cwd=td,text=True)
        for source,obj in ((ROOT/"clean/control.c","control.o"),(ROOT/"negotiation/log.c","log.o")):
            run("clang","--target=arm-none-eabi","-mcpu=cortex-m0plus","-mthumb","-Oz",
                "-ffreestanding","-fno-builtin","-fomit-frame-pointer","-fno-stack-protector",
                "-fno-unwind-tables","-Wall","-Wextra","-Werror","-c",str(source),"-o",obj)
        run("ld.lld","--no-undefined","-T",str(ROOT/"clean/control.ld"),"control.o","log.o","-o","control.elf")
        run("llvm-objcopy","-O","binary","--only-section=.text","control.elf","control.bin")
        entries={}
        for line in run("llvm-nm","--defined-only","control.elf").splitlines():
            p=line.split()
            if p[-1] in NAMES:entries[p[-1]]=int(p[0],16)|1
        return {"format":1,"code":(Path(td)/"control.bin").read_bytes().hex(),"entries":entries}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("specimens",type=Path);p.add_argument("manifest",type=Path)
    a=p.parse_args()
    _,images=firmware.images(a.specimens/"TZM02-backup-20261126-165713",a.specimens/"TZM-02-VER-1-3-0.bin")
    spec=compile_code()
    spec["image_sha256"]=dock.digest(apply(images["stock"],spec))
    a.manifest.write_text(json.dumps(spec,indent=2)+"\n")
    print("NEGOTIATION_MANIFEST",json.dumps(spec,separators=(",",":")),flush=True)
if __name__=="__main__":main()
