"""Bounded AArch64 call-site reconnaissance of verified Nikon body code.
Direct references are candidates, not a complete control-flow graph.
"""
import json
import struct
import numpy as np
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

BASE=0x40160000

def branch_index(words):
    idx=np.flatnonzero((words & 0x7c000000)==0x14000000)
    vals=(words[idx] & 0x03ffffff).astype(np.int64)
    vals=np.where(vals & 0x02000000,vals-0x04000000,vals)
    addresses=BASE+idx*4
    return addresses,addresses+vals*4

def instructions(md,data,start,end):
    return list(md.disasm(data[start-BASE:end-BASE],start))

def dump(md,data,start,end,label,stop_ret=False):
    print("XREF_WINDOW",label,hex(start),hex(end),flush=True)
    for i in instructions(md,data,start,end):
        print(f"XASM {i.address:#x} {i.mnemonic} {i.op_str}",flush=True)
        if stop_ret and i.mnemonic=="ret":break

def adrp_refs(words,target):
    # Find candidate page materialization instructions; confirm following
    # address arithmetic via disassembly, not merely a page match.
    idx=np.flatnonzero((words & 0x9f000000)==0x90000000)
    w=words[idx]
    imm=(((w>>5)&0x7ffff)<<2 | ((w>>29)&3)).astype(np.int64)
    imm=np.where(imm&0x100000,imm-0x200000,imm)
    pc=BASE+idx*4
    return pc[((pc&~0xfff)+(imm<<12))==(target&~0xfff)].tolist()

def movwide_refs(words,target):
    # Compiler uses MOVZ/MOVK for high runtime RAM addresses, not ADRP.
    # Require reconstructed full value; allow independent instructions
    # interleaved with halfword writes (bounded window).
    idx=np.flatnonzero(((words&0xffe00000)==0xd2800000)&
                       (((words>>5)&0xffff)==(target&0xffff)))
    result=[]
    for p in idx:
        reg=int(words[p])&31
        val=target&0xffff
        shifts={0}
        for q in range(p+1,min(p+10,len(words))):
            w=int(words[q])
            if w&0xff80001f==0xf2800000|reg:
                shift=((w>>21)&3)*16
                val=(val&~(0xffff<<shift))|(((w>>5)&0xffff)<<shift)
                shifts.add(shift)
                if val==target and {0,16,32}<=shifts:
                    result.append(BASE+int(p)*4)
                    break
    return result

def jump_candidates(data,getter):
    # The 14-way table should point into this getter's switch leaves.
    words=np.frombuffer(data[:len(data)//8*8],dtype="<u8")
    good=(words>=getter)&(words<getter+0x600)&((words&3)==0)
    idx=np.flatnonzero(good)
    runs=[]
    if len(idx):
        for run in np.split(idx,np.flatnonzero(np.diff(idx)!=1)+1):
            if len(run)>=14:
                for k in range(len(run)-13):
                    p=int(run[k])*8
                    v=struct.unpack_from("<14Q",data,p)
                    if len(set(v))>=6:runs.append((p,v))
    return runs

def investigate(data,hits,model):
    hs=[h for h in hits if h["stride"]==48 and h["matched"]==h["total"]]
    if len(hs)!=1:return
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    records={int(r["code"],16):r for r in hs[0]["rows"]}
    words=np.frombuffer(data[:len(data)//4*4],dtype="<u4")
    source,dest=branch_index(words)
    def refs(target):
        return source[dest==target].tolist()
    getters=set()
    for op in (0x27e,0x37e,0x67e):
        for kind in ("builder","parser"):
            ptr=int(records[op][kind],16)
            print("DIRECT_REFS",model,hex(op),kind,hex(ptr),json.dumps([hex(p) for p in refs(ptr)][:80]),flush=True)
            if kind=="parser":
                ins=instructions(md,data,ptr+12,ptr+16)
                assert len(ins)==1 and ins[0].mnemonic=="bl"
                getters.add(int(ins[0].op_str.lstrip("#"),16))
    assert len(getters)==1
    getter=getters.pop()
    print("SHARED_GETTER",model,hex(getter),flush=True)
    dump(md,data,getter,getter+0x260,model+" getter")
    # Recover actual switch destinations from the file before trusting a
    # previously inferred VA delta. The first table is IDs 1..14.
    switch_ram=0xa02a2b8d8 if model.startswith("Z_9") else 0
    # Materialized table address in getter at +0x34..+0x40
    imm=[]
    for i in instructions(md,data,getter+0x34,getter+0x44):
        imm.append(i.op_str)
    print("SWITCH_MATERIALIZATION",model,json.dumps(imm),flush=True)
    for off,ptrs in jump_candidates(data,getter):
        print("SWITCH_CANDIDATE",model,hex(off),json.dumps([hex(p) for p in ptrs]),flush=True)
        for id in (9,):
            p=ptrs[id-1]
            dump(md,data,p,p+0x60,model+" candidate object9 leaf",True)
    base_bank=0xa04858740 if model.startswith("Z_9") else None
    if base_bank:
        matches=movwide_refs(words,base_bank)
        print("BANK_REFS",model,hex(base_bank),json.dumps([hex(p) for p in matches]),flush=True)
        for p in matches[:35]:
            dump(md,data,p-8,p+0x70,model+" bank "+hex(p))
    gr=refs(getter)
    selected=[]
    for p in gr:
        ins=instructions(md,data,p-24,p+4)
        if any(i.mnemonic=="mov" and i.op_str in ("w0, #9","x0, #9") for i in ins):
            selected.append(p)
    print("GETTER_REFS",model,len(gr),"id9",json.dumps([hex(p) for p in selected]),flush=True)
    for p in selected[:40]:
        dump(md,data,p-28,p+100,model+" object9 "+hex(p))
    # Infer a possible relocated data address from the previously
    # identified AfLensQue name (not assumed globally valid).
    n=data.index(b"AfLensQue\0")
    anchor=0xa02a03ba0 if model.startswith("Z_9") else 0xa029ea270
    delta=anchor-16-(BASE+n)
    start=int(hs[0]["start"],16)-33*48
    for target,label in ((BASE+start,"image"),(BASE+start+delta,"candidate_runtime")):
        print("TABLE_ADDRESS",model,label,hex(target),"offset",hex(start),flush=True)
        raw=struct.pack("<Q",target)
        literal=[]
        at=data.find(raw)
        while at>=0:
            literal.append(hex(BASE+at));at=data.find(raw,at+1)
        ar=adrp_refs(words,target)
        print("TABLE_REFS",model,label,"literals",json.dumps(literal[:60]),"page",json.dumps([hex(p) for p in ar[:60]]),flush=True)
        wide=movwide_refs(words,target)
        print("TABLE_MOVWIDE",model,label,json.dumps([hex(p) for p in wide]),flush=True)
        for p in wide[:20]:dump(md,data,p-8,p+0x60,model+" table wide "+hex(p))
        for p in ar[:30]:
            dump(md,data,p,p+48,model+" "+label+" "+hex(p))
