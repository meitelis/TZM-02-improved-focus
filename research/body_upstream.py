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
