"""Follow the EXPEED 7 table dispatch, active bank and candidate callers.
Addresses are derived from independently matched command records, then
verified against the actual code. No camera firmware modifications.
"""
import json
import struct
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from body_xrefs import BASE, branch_index, instructions, dump, movwide_refs
import numpy as np

def trace_flow(data,hits,model):
    hs=[h for h in hits if h["stride"]==48 and h["matched"]==h["total"]]
    if len(hs)!=1:return
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    records={int(r["code"],16):r for r in hs[0]["rows"]}
    getter=int(records[0x27e]["parser"],16)-0x5dd8
    # Confirm the direct call to the getter in actual parser.
    call=instructions(md,data,int(records[0x27e]["parser"],16)+12,
                      int(records[0x27e]["parser"],16)+16)
    assert len(call)==1 and call[0].mnemonic=="bl" and int(call[0].op_str[1:],16)==getter
    words=np.frombuffer(data[:len(data)//4*4],dtype="<u4")
    src,dst=branch_index(words)
    def refs(target):return src[dst==target].tolist()
    # Relocation inferred from known queue name, cross-check exact accessors.
    anchor=0xa02a03ba0 if model.startswith("Z_9") else 0xa029ea270
    delta=anchor-16-(BASE+data.index(b"AfLensQue\0"))
    table=BASE+int(hs[0]["start"],16)-33*48+delta
    assert getter+0xe10 in movwide_refs(words,table)
    # Reconstruct the switch address encoded by MOVZ/MOVK.
    ins=instructions(md,data,getter+0x34,getter+0x44)
    assert len(ins)==4 and ins[0].mnemonic=="mov"
    addr=0
    for i,k in enumerate(ins):
        assert k.mnemonic==("mov" if i==0 else "movk")
        v=int(k.op_str.split(", ")[1][1:],0)
        addr|=v<<(16*i)
    off=addr-delta-BASE
    ptrs=struct.unpack_from("<14Q",data,off)
    assert all(getter<=p<getter+0x39c for p in ptrs)
    print("RESOLVED_WRITE_SWITCH",model,hex(addr),hex(off),"object9",hex(ptrs[8]),flush=True)
    dump(md,data,ptrs[8],ptrs[8]+0x40,model+" resolved object9 write",True)
    # Same-body read accessor, table reader, generic encoder/decoder and
    # special parser observed in the previous disassembly. Disassemble
    # bounded window, then find candidate call sites.
    reader=getter+0x39c
    dispatcher=getter+0xe10
    special=getter+0x1068
    dump(md,data,reader,reader+0x110,model+" active reader")
    dump(md,data,dispatcher,dispatcher+0x340,model+" dispatch and special")
    for off,label in ((0x39c,"reader"),(0xe10,"table_lookup"),
                      (0x1068,"special"),(0x1150,"field_get_candidate"),
                      (0x1048,"parser_dispatch_candidate")):
        target=getter+off
        r=refs(target)
        print("FLOW_REFS",model,label,hex(target),len(r),json.dumps([hex(p) for p in r[:100]]),flush=True)
        for p in r[:(12 if label in ("special","table_lookup") else 5)]:
            dump(md,data,p-24,p+44,model+" "+label+" caller "+hex(p))
    field=table+0x1ec0
    fr=movwide_refs(words,field)
    print("FIELD_TABLE_CANDIDATE",model,hex(field),json.dumps([hex(p) for p in fr]),flush=True)
    for p in fr[:12]:dump(md,data,p-16,p+0x60,model+" field candidate "+hex(p))
