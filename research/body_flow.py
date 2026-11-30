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

    # Verified field getter uses 40-byte records and selects buffer and
    # offset by lens kind. Enumerate plausible rows, without treating
    # the upper bound as a proven table length.
    fileoff=field-delta-BASE
    found=[]
    invalid=0
    for i in range(1200):
        mode,b1,o1,b2,o2,reserved,fn,arg,pad=struct.unpack_from("<6IQ2I",data,fileoff+i*40)
        plausible=mode<=2 and b1<=15 and b2<=15 and o1<=0x10000 and o2<=0x10000 and BASE<=fn<BASE+len(data) and fn%4==0
        if not plausible:
            invalid+=1
            if invalid>=8:break
            continue
        invalid=0
        if b1==9 or b2==9:
            found.append(dict(id=i,mode=mode,b1=b1,o1=o1,b2=b2,o2=o2,fn=hex(fn),arg=arg))
    print("OBJECT9_FIELDS",model,json.dumps(found),flush=True)
    field_get=getter+0x14ec
    field_calls=refs(field_get)
    ids={f["id"] for f in found}
    selected=[]
    for p in field_calls:
        ins=instructions(md,data,p-24,p+4)
        for k in reversed(ins[:-1]):
            if k.mnemonic=="mov" and k.op_str.startswith("w0, #"):
                try:id=int(k.op_str.split("#")[1],0)
                except ValueError:break
                if id in ids:selected.append((id,p))
                break
    print("FIELD_CALLS",model,len(field_calls),json.dumps([(i,hex(p)) for i,p in selected]),flush=True)
    for i,p in selected[:50]:dump(md,data,p-24,p+64,model+" field "+str(i)+" caller "+hex(p))
    for fn in sorted({int(f["fn"],16) for f in found}):
        dump(md,data,fn,fn+0x50,model+" object9 field decoder",True)
    # Inspect the request constructor and its generic builder dispatch.
    for off,label in ((0x96c,"request constructor region"),(0xf68,"builder dispatch"),
                      (0x1008,"ordinary parser dispatch"),(0x1068,"special parser")):
        p=getter+off
        print("REQUEST_REFS",model,label,hex(p),json.dumps([hex(x) for x in refs(p)]),flush=True)
    dump(md,data,getter+0x74c,getter+0xa70,model+" request constructor")
    dump(md,data,(0x41087540 if model.startswith("Z_9") else 0x41081aec),
         (0x41087640 if model.startswith("Z_9") else 0x41081bec),model+" special caller context")

    # The direct builder caller has the real entry at getter+0x77c and
    # accepts command index in w3. Look for immediate-setting callers.
    request=getter+0x77c
    calls=refs(request)
    print("REQUEST_CONSTRUCTOR_REFS",model,hex(request),len(calls),json.dumps([hex(p) for p in calls[:100]]),flush=True)
    for p in calls:
        win=instructions(md,data,p-48,p+4)
        if any(i.mnemonic=="mov" and i.op_str in ("w3, #0x27","w3, #0x28","w3, #0x2b") for i in win):
            dump(md,data,p-0x90,p+0x70,model+" movement request caller "+hex(p))
    from body_replay import replay
    replay(data,model,records,getter,delta,table,field,found)

    from body_upstream import investigate
    investigate(data,model,getter,delta,table,field,refs)

    from capability_body import inspect
    inspect(data,model,getter,delta,table,field,refs)
