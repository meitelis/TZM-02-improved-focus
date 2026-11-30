"""Trace upstream request dispatch and identify exact-length data paths."""
import json
import struct
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from body_xrefs import BASE, instructions, dump

def investigate(data,model,getter,delta,table,field,refs):
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    offset=table-delta-BASE
    records=[]
    for group,start,n in (("primary",offset,90),("extended",offset+90*48,74)):
        for i in range(n):
            op,tx,rx,pad,a,b,c,d,build,parse,wait,retry,tail=struct.unpack_from("<4H4I2QI2H",data,start+i*48)
            # Pointers must be valid executable-region addresses for a record
            # to be useful; unsupported entries can have null pointers.
            if not (BASE<=build<BASE+len(data) and BASE<=parse<BASE+len(data)):continue
            records.append(dict(group=group,index=i,op=hex(op),tx=tx,rx=rx,type=b,phase=c,
                                 builder=hex(build),parser=hex(parse),wait=wait,retry=retry))
    print("DICTIONARY",model,json.dumps(records),flush=True)
    for r in records:
        if 42 in (r["tx"],r["rx"]):
            print("LEN42",model,json.dumps(r),flush=True)
            p=int(r["parser"],16)
            dump(md,data,p,p+0x100,model+" len42 parser "+r["op"],True)
    request=getter+0x77c
    for p in refs(request):
        dump(md,data,p-0x100,p+0x60,model+" upstream request dispatcher")
    # Trace the status-like field's actual callers, rather than assigning
    # a meaning from the numeric value alone.
    status=0x4108720c if model.startswith("Z_9") else 0x410817b8
    for p in refs(status):
        dump(md,data,p-24,p+0x68,model+" field77 consumer "+hex(p))
    print("STATUS_WRAPPER_REFS",model,hex(status),json.dumps([hex(p) for p in refs(status)]),flush=True)

    # The single constructor caller forwards index from w0 via w19.
    # Trace the actual upstream wrapper (not an arbitrary nearby entry).
    wrapper=(0x41090ae8 if model.startswith("Z_9") else 0x4108b068)
    sites=refs(wrapper)
    print("WRAPPER_CALLS",model,hex(wrapper),len(sites),json.dumps([hex(p) for p in sites]),flush=True)
    for p in sites:
        win=instructions(md,data,p-0x40,p+4)
        # Read immediate index or dynamic forwarding, retain candidate
        # windows for all command-39/40/43 hits.
        sel=[i for i in win[:-1] if i.mnemonic=="mov" and i.op_str.startswith("w0, #")]
        if not sel:continue
        i=sel[-1]
        try:idx=int(i.op_str.split("#")[1],0)
        except ValueError:continue
        if idx in (37,38,39,40,41,42,43):
            print("MOVEMENT_CALL",model,idx,hex(p),flush=True)
            dump(md,data,p-0xb0,p+0x80,model+" movement wrapper "+str(idx)+" "+hex(p))
    # Identify direct users of other commands that supply object-9 bytes.
    for r in records:
        if r["group"]!="primary":continue
        if r["index"] not in (30,31,32,33,34,35,36,37,38,39,40,41,42,43):continue
        p=int(r["parser"],16)
        ins=instructions(md,data,p,p+0x70)
        use=any(i.mnemonic=="bl" and i.op_str=="#"+hex(getter) for i in ins[:6])
        print("RELATED_PARSER",model,r["index"],r["op"],r["rx"],"getter",use,flush=True)
    # Runtime checksum semantics: the special buffer helper is additive,
    # separate from the negative-sum on-wire frame checksum.

    # AArch64 argument constants are frequently forwarded through w8/w9,
    # so the first pass missed them. Backward-slice simple register moves
    # within the local straight-line block. Unresolved paths stay unknown.
    def constant_at(p):
        reg="w0"
        for ins in reversed(instructions(md,data,p-0x90,p)):
            if ins.mnemonic in ("ret","br","b","bl","blr"):break
            args=ins.op_str.split(", ")
            if not args or args[0] not in (reg,"x"+reg[1:]):continue
            if ins.mnemonic=="mov" and len(args)==2:
                if args[1].startswith("#"):
                    return int(args[1][1:],0)
                if args[1] in ("wzr","xzr"):return 0
                if args[1].startswith(("w","x")) and args[1][1:].isdigit():
                    reg="w"+args[1][1:]
                    continue
            if ins.mnemonic.startswith(("str","stp","cmp","tst","cb","tb")):continue
            return None
        return None
    from collections import Counter
    classes=Counter()
    for p in sites:
        value=constant_at(p)
        classes[str(value)]+=1
        if value in (39,40,43):
            print("RESOLVED_MOVEMENT_CALL",model,value,hex(p),flush=True)
            dump(md,data,p-0x90,p+0x40,model+" resolved movement "+str(value)+" "+hex(p))
        elif value is None:
            # Dynamic command selection. Keep the candidate address and
            # recent instructions, without assigning a command number.
            win=instructions(md,data,p-32,p+4)
            print("DYNAMIC_INDEX",model,hex(p),"; ".join(i.mnemonic+" "+i.op_str for i in win),flush=True)
    print("WRAPPER_INDEX_COUNTS",model,json.dumps(classes),flush=True)

    # Candidates with dynamic indices: look at a longer function window
    # for explicit constants 39/40/43 and the distinctive movement source
    # structure construction. Do not equate constant presence with a call.
    for p in sites:
        if constant_at(p) is not None:continue
        win=instructions(md,data,p-0x240,p)
        candidate=[i for i in win if i.mnemonic=="mov" and i.op_str.split(", ")[-1] in ("#0x27","#0x28","#0x2b")]
        if not candidate:continue
        print("UPSTREAM_CANDIDATE",model,hex(p),[(hex(i.address),i.op_str) for i in candidate],flush=True)
        dump(md,data,max(p-0x240,candidate[0].address-64),p+20,model+" dynamic movement candidate "+hex(p))

    # Verified branch sites: ordinary 027e/037e share the same call site
    # as an alternate extended-command preparation path.
    shift=0 if model.startswith("Z_9") else -0x5a80
    for op,site in ((0x27e,0x41092c94),(0x37e,0x41092ef8)):
        p=site+shift
        i=instructions(md,data,p,p+4)[0]
        assert i.mnemonic=="mov" and i.op_str==("w0, #0x27" if op==0x27e else "w0, #0x28")
        win=instructions(md,data,p-0x200,p)
        starts=[i.address for i in win if i.mnemonic=="sub" and i.op_str=="sp, sp, #0xc0"]
        assert starts,(model,hex(p))
        start=starts[-1]
        print("MOVEMENT_PRODUCER",model,hex(op),hex(start),"refs",json.dumps([hex(x) for x in refs(start)]),flush=True)
        dump(md,data,start,p+12,model+" ordinary producer "+hex(op))
        for caller in refs(start)[:16]:
            dump(md,data,caller-0x80,caller+0x40,model+" producer caller "+hex(op)+" "+hex(caller))
        literal=struct.pack("<Q",start)
        hits=[]
        off=data.find(literal)
        while off>=0:
            hits.append(hex(off));off=data.find(literal,off+1)
        print("PRODUCER_POINTERS",model,hex(op),json.dumps(hits),flush=True)

    from body_completion import inspect
    inspect(data,model,getter,delta,refs)
