"""Read-only, structural cross-reference of Nikon Z command records.

Uses public Z6 III command-table metadata, not Nikon executable code. Accepts
CRC-validated decrypted body packages and separately scans unmodified FTZ
input (absence of a match in unvalidated/encoded input is inconclusive).
No camera/adapter I/O or firmware modifications.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import sys
import json
import re

# Z6 III patch 0055: code, TX length, RX length (bytes), two-phase flag.
# Select a contiguous distinctive run from the documented dictionary.
ROWS=[(0x78,4,4,0),(0x178,4,4,0),(0x278,4,4,0),(0x79,4,4,0),
      (0x7e,4,4,0),(0x17e,4,4,0),(0x27e,16,6,1),(0x37e,18,6,1),
      (0x47e,6,6,0),(0x57e,4,4,0),(0x67e,14,8,1),
      (0xa0,24,24,0),(0x1a0,24,24,0),(0x2a0,24,24,0)]
ANCHOR=6

def scan(data):
    # The 48-byte AArch64 record may differ on 32-bit bodies. Search for
    # contiguous row structure, not mere co-occurrence of numeric opcodes.
    signature=struct.pack("<HHH",*ROWS[ANCHOR][:3])
    pos=0
    hits=[]
    while True:
        off=data.find(signature,pos)
        if off<0:break
        pos=off+1
        for stride in range(16,81,4):
            start=off-ANCHOR*stride
            if start<0 or start+(len(ROWS)-1)*stride+6>len(data):continue
            equal=[i for i,r in enumerate(ROWS)
                   if struct.unpack_from("<HHH",data,start+i*stride)==r[:3]]
            if ANCHOR+1 not in equal or len(equal)<6:continue
            row=[]
            for i in equal:
                at=start+i*stride
                rec={"code":hex(ROWS[i][0]),"offset":hex(at),
                     "tx":ROWS[i][1],"rx":ROWS[i][2]}
                if stride==48:
                    rec.update(two_phase=struct.unpack_from("<I",data,at+16)[0],
                               builder=hex(struct.unpack_from("<Q",data,at+24)[0]),
                               parser=hex(struct.unpack_from("<Q",data,at+32)[0]))
                row.append(rec)
            hits.append(dict(start=hex(start),stride=stride,matched=len(equal),
                             total=len(ROWS),rows=row))
    return sorted(hits,key=lambda x:-x["matched"])

def inspect_handlers(data, hits, model):
    # EXPEED 7 MAIN load address independently established in z9-qemu
    # docs/firmware.md and in our prior queue inspection.
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    base=0x40160000
    hits=[h for h in hits if h["stride"]==48 and h["matched"]==len(ROWS)]
    if not hits:return
    assert len(hits)==1
    records={int(r["code"],16):r for r in hits[0]["rows"]}
    for kind in ("builder","parser"):
        pointers=sorted({int(r[kind],16) for r in records.values()})
        for command in (0x27e,0x37e,0x67e):
            start=int(records[command][kind],16)
            nexts=[p for p in pointers if p>start]
            end=min(nexts) if nexts else start+0x100
            assert 0<end-start<=0x400 and base<=start<end<=base+len(data)
            instructions=list(md.disasm(data[start-base:end-base],start))
            assert instructions and instructions[0].address==start
            print("HANDLER",model,hex(command),kind,hex(start),hex(end),flush=True)
            for ins in instructions:
                print(f"ASM {ins.address-start:03x} {ins.mnemonic} {ins.op_str}",flush=True)
            print("END_HANDLER",flush=True)

def test():
    # A complete synthetic dictionary and a nearby unstructured distractor.
    blob=bytearray(4096)
    for i,r in enumerate(ROWS):
        struct.pack_into("<HHH",blob,128+48*i,*r[:3])
        struct.pack_into("<I",blob,128+48*i+16,r[3])
    struct.pack_into("<HHH",blob,2048,*ROWS[ANCHOR][:3])
    matches=scan(blob)
    assert len(matches)==1 and matches[0]["matched"]==len(ROWS)
    assert matches[0]["stride"]==48
    assert not scan(blob[2000:])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--decoder",type=Path,required=True)
    p.add_argument("--body",type=Path,nargs="+",required=True)
    p.add_argument("--legacy-table",type=Path,required=True)
    p.add_argument("--history",type=Path,required=True)
    p.add_argument("--raw",type=Path,nargs="*",default=[])
    a=p.parse_args()
    test()
    sys.path.insert(0,str(a.decoder))
    from decrypt_firmware import validate_firmware, decrypt
    import numpy as np
    source=a.legacy_table.read_bytes()
    assert hashlib.sha256(source).hexdigest()=="cc28549885b3f330316d1211d28205375727075d1d634406c789cca714f466f5"
    rows=[]
    for i in (1,2,3):
        group=re.search(rf"Xor_Ord{i}\s*=\s*\{{([^}}]+)\}}",source.decode("utf-8-sig"))[1]
        row=[int(x,16)&255 for x in re.findall(r"0x[\da-fA-F]+",group)]
        assert len(row)==256
        rows.append(np.array(row,dtype=np.uint8))
    for path in a.body:
        body=decrypt(path.read_bytes(),*rows)[32:]
        mods=validate_firmware(body)
        print("CRC_PASS",path.name,len(mods),"modules and package",flush=True)
        for name,offset,length in mods:
            if not name.startswith("eg"):continue
            data=body[offset:offset+length-2]
            hits=scan(data)
            print("TABLE_SCAN",json.dumps(dict(file=path.name,module=name,
                  module_sha256=hashlib.sha256(data).hexdigest(),
                  size=len(data),hits=hits)),flush=True)
            if path.name.startswith(("Z_9","Z_8")):
                inspect_handlers(data,hits,path.name)
                from body_xrefs import investigate
                investigate(data,hits,path.name)
                from body_flow import trace_flow
                trace_flow(data,hits,path.name)
    sys.path.insert(0,str(a.history/"af-audit"))
    from compare_nikkor_50f14 import decode
    lens_info={"MAFTZ0110.bin":(3328,"b0ba264d1a5c3ce2db7333047beb17c4c1b3e8e55c0a80cf9119923bc3e288ce"),
               "MLZ50F140101.bin":(3456,"9b033eca9602a4958fd21a441dcefb74ca0628a8438337474244a167f57cbfb8")}
    for path in a.raw:
        data=decode(path.read_bytes(),*lens_info[path.name])
        print("LENS_SCAN",json.dumps(dict(file=path.name,sha256=hashlib.sha256(data).hexdigest(),
              size=len(data),hits=scan(data),caveat="decoded Renesas RX image; body table layout not assumed")),flush=True)
        from capability_lens import compare
        compare(data,path.name)

if __name__=="__main__":
    main()
