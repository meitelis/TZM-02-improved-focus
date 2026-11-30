"""Build the bounded diagnostic from a pinned, independently verified factory image."""
import argparse,hashlib,json,struct,subprocess,tempfile
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import dock,firmware
START=0xf900
LOG=0xfd00
END=0xff00
SIZE=END-LOG
RAM=0x20001000
SYMBOLS=("trace_rx","trace_stage","trace_periodic","trace_service")
# Actual stock PC-relative loads followed by BLX r3 verified in recorder_sites.
# The separate initialization literal 0x88f4 is intentionally untouched.
HOOKS={0x5da8:(0x55e5,"trace_rx"),0x55d4:(0x5e89,"trace_stage"),
       0x58c4:(0x5e89,"trace_stage"),0x5bf4:(0x5e89,"trace_stage"),
       0x5f8c:(0x69f9,"trace_periodic"),0x8904:(0x5c75,"trace_service")}
def sha(b):return hashlib.sha256(b).hexdigest()
def compile_bundle():
    with tempfile.TemporaryDirectory() as d:
        d=Path(d);o=d/"trace.o";elf=d/"trace.elf";code=d/"trace.bin"
        subprocess.run(["clang","--target=arm-none-eabi","-mcpu=cortex-m0plus","-mthumb","-Oz","-std=c11",
                        "-ffreestanding","-fno-builtin","-fno-unwind-tables","-fno-asynchronous-unwind-tables",
                        "-fno-stack-protector","-fomit-frame-pointer","-Wall","-Wextra","-Werror","-c",str(ROOT/"diagnostic/trace.c"),"-o",str(o)],check=True)
        subprocess.run(["ld.lld","--no-undefined","-T",str(ROOT/"diagnostic/trace.ld"),str(o),"-o",str(elf)],check=True)
        subprocess.run(["llvm-objcopy","-O","binary","--only-section=.text",str(elf),str(code)],check=True)
        text=subprocess.check_output(["llvm-nm","--defined-only",str(elf)],text=True)
        syms={line.split()[-1]:int(line.split()[0],16)|1 for line in text.splitlines() if line.split()[-1] in SYMBOLS}
        payload=code.read_bytes()
    assert set(syms)==set(SYMBOLS)
    return dict(format=1,code=payload.hex(),code_sha256=sha(payload),symbols=syms)
def apply(stock,bundle):
    code=bytes.fromhex(bundle["code"]);syms=bundle["symbols"]
    if bundle["format"]!=1 or sha(code)!=bundle["code_sha256"] or not 0<len(code)<=LOG-START:raise ValueError("invalid code")
    if set(syms)!=set(SYMBOLS) or any(not v&1 or not START<=v-1<START+len(code) for v in syms.values()):raise ValueError("invalid symbol")
    if stock[START-dock.APP:END-dock.APP]!=b"\xff"*(END-START):raise ValueError("extension not erased")
    out=bytearray(stock)
    for addr,(old,name) in HOOKS.items():firmware.replace(out,addr,firmware.word(old),firmware.word(syms[name]))
    firmware.replace(out,0x61a8,firmware.word(0x20000e24),firmware.word(0x20001300))
    firmware.extension(out,START,code)
    if out[LOG-dock.APP:END-dock.APP]!=b"\xff"*SIZE:raise ValueError("log not erased")
    return bytes(out)
def checksum(raw):
    h=2166136261
    for i,w in enumerate(struct.unpack("<128I",raw)):
        if i!=3:h=((h^w)*16777619)&0xffffffff
    return h
def decode(raw):
    if len(raw)!=SIZE:raise ValueError("wrong log size")
    if raw==b"\xff"*SIZE:return {"status":"erased"}
    a=struct.unpack_from("<20I4H",raw)
    magic,version,armed,hash_,done,pre,post,rx_count,periodic,*rest=a
    headers=rest[:3]
    orphan,stage_total,idle,next_,slot,exact,search,other=rest[3:11]
    ep_pos,ep_target,stop_pos,stop_target=rest[11:]
    if magic!=0x364d5a54 or version!=1 or armed!=2 or done!=1 or hash_!=checksum(raw) or slot or next_ not in (0,14,16,18):
        raise ValueError("invalid or incomplete capture")
    if exact+search+other!=post or stage_total>post or pre+post>rx_count or sum(headers)<post-1:raise ValueError("invalid counters")
    retained=[]
    def record(seq,i,period):
        r=struct.unpack_from("<18s8s5H4B",raw,192+40*i)
        request,reply,pos,target,ref,phase,txlen,rawlen,mode,stages,flags=r
        if rawlen not in (14,16,18) or phase>=2000 or stages>2 or (not stages and txlen):
            raise ValueError("invalid event")
        retained.append(dict(period=period,sequence=seq,request=request[:rawlen].hex(),
            request_checksum_ok=sum(request[:rawlen])%256==0,staged_reply=reply[:min(8,txlen)].hex(),
            staged_length=txlen,staging_calls_minimum=stages,position=pos,target=target,reference=ref,
            mode=mode,phase=phase,active_flags=flags))
    if pre:record(0,0,"before_stop")
    if pre>1:record(pre-1,1,"before_stop")
    for n in list(range(min(post,3)))+list(range(max(3,post-3),post)):
        record(n,2+(n if n<3 else 3+n%3),"after_stop")
    first,last=raw[88:130],raw[132:174]
    if periodic and (sum(first)%256 or sum(last)%256):raise ValueError("invalid staged periodic checksum")
    return dict(status="valid",before_stop_count=pre,after_stop_count=post,
        omitted_movement_records=max(0,pre-2)+max(0,post-6),rx_dispatches=rx_count,
        post_headers_by_length=dict(zip(("14","16","18"),headers)),orphan_headers=orphan,
        post_precise=exact,post_endpoint=search,post_other=other,post_with_staged_reply=stage_total,
        post_no_staged_reply=post-stage_total,
        endpoint_position=ep_pos,endpoint_target=ep_target,final_position=stop_pos,final_target=stop_target,
        idle_service_ticks=idle,post_service_ticks=struct.unpack_from("<I",raw,184)[0],periodic_calls=periodic,
        first_periodic=first.hex() if periodic else None,last_periodic=last.hex() if periodic else None,
        events=retained)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--backup",type=Path,required=True);p.add_argument("--stock",type=Path,required=True)
    p.add_argument("--bundle",type=Path,required=True)
    a=p.parse_args()
    _,images=firmware.images(a.backup,a.stock)
    bundle=compile_bundle()
    candidate=apply(images["stock"],bundle)
    bundle["image_sha256"]=sha(candidate)
    a.bundle.write_text(json.dumps(bundle,indent=2)+"\n")
    print("DIAGNOSTIC_BUNDLE",json.dumps(bundle,separators=(",",":")),flush=True)
if __name__=="__main__":main()
