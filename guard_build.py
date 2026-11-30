"""Build the feedback-guard candidate from source, never access USB."""
import argparse
import json
from pathlib import Path
import struct
import dock
import firmware

PATCHES=(
 ("retry","asm/retry.s",0xf940,0xf980),
 ("timeout","asm/timeout.s",0xf980,0xf9c0),
 ("idle_start","asm/guard_idle_start.s",0xf9c0,0xfa10),
 ("guard_arrival","src/guard_arrival.c",0xfa10,0xfb20),
 ("guard_service","src/guard_service.c",0xfb20,0xfc00),
 ("guard_request","src/guard_request.c",0xfc00,0xfe00),
)

def apply(backup,stock,compiled):
    prefix,known=firmware.images(backup,stock)
    out=bytearray(known["stock"])
    if set(compiled)!={p[0] for p in PATCHES}:
        raise ValueError("Wrong patch set")
    for name,_,start,end in PATCHES:
        payload=compiled[name]
        if not payload or len(payload)>end-start:
            raise ValueError("Invalid patch allocation: "+name)
        firmware.extension(out,start,payload)
    w=firmware.word
    firmware.replace(out,0x5db4,w(0x8931),w(0xf941))
    delta=0xf980-(0x5cc8+4)
    branch=struct.pack("<HH",0xf000|(delta>>12),0xf800|((delta>>1)&0x7ff))
    firmware.replace(out,0x5cc8,bytes.fromhex("094b9847"),branch)
    firmware.replace(out,0x549e,bytes.fromhex("074b9847"),bytes.fromhex("0af08ffa"))
    firmware.replace(out,0x5db8,w(0x8a09),w(0xfa11))
    firmware.replace(out,0x8904,w(0x5c75),w(0xfb21))
    firmware.replace(out,0x54bc,w(0x8a49),w(0xfc01))
    # One new volatile byte, in the previously hardware-tested logger RAM
    # area. Extend the existing zero-initialized range; no persistent writes.
    firmware.replace(out,0x61a8,w(0x20000e24),w(0x20001004))
    allowed=set()
    for start,length in [(0x5db4,4),(0x5cc8,4),(0x549e,4),(0x5db8,4),(0x8904,4),(0x54bc,4),(0x61a8,4)]+[
        (start,len(compiled[name])) for name,_,start,_ in PATCHES]:
        allowed.update(range(start-dock.APP,start-dock.APP+length))
    image=bytes(out)
    if len(image)!=len(known["stock"]) or any(i not in allowed for i,(a,b) in enumerate(zip(image,known["stock"])) if a!=b):
        raise ValueError("Unexpected change outside patch allocations")
    return prefix,image

def source_image(backup,stock):
    import build
    return apply(backup,stock,build.compile_patches(PATCHES))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--backup",required=True,type=Path)
    p.add_argument("--stock",required=True,type=Path)
    p.add_argument("--bundle",required=True,type=Path)
    a=p.parse_args()
    import build
    compiled=build.compile_patches(PATCHES)
    _,image=apply(a.backup,a.stock,compiled)
    bundle={"format":1,"image_sha256":dock.digest(image),
            "patches":{name:payload.hex() for name,payload in compiled.items()}}
    with a.bundle.open("x") as f:json.dump(bundle,f,indent=2);f.write("\n")
    print("CANDIDATE_BUNDLE",json.dumps(bundle,separators=(",",":")))

if __name__=="__main__":
    main()
