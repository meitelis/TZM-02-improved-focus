"""Identify Nikon startup reply parser fields using actual dictionary records."""
import json
import struct
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from body_xrefs import BASE,instructions,dump

def inspect(data,model,getter,delta,table,field,refs):
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    off=table-delta-BASE
    found=set()
    for i in (0,1,2,3,4,5,6,7,8):
        op,tx,rx=struct.unpack_from("<3H",data,off+i*48)
        parser=struct.unpack_from("<Q",data,off+i*48+32)[0]
        print("IDENT_PARSER",model,hex(op),rx,hex(parser),flush=True)
        # 0x20 parser is large; keep the window bounded by next parser.
        end=parser+0x500 if i==7 else parser+0x200
        ins=instructions(md,data,parser,end)
        for k in ins:
            if k.mnemonic=="bl" and k.op_str=="#"+hex(getter):
                prev=[x for x in ins if k.address-20<=x.address<k.address]
                for x in reversed(prev):
                    if x.mnemonic=="mov" and x.op_str.startswith("w0, #"):
                        val=int(x.op_str.split("#")[1],0)
                        found.add(val)
                        print("IDENT_OBJECT",model,hex(op),val,hex(k.address),flush=True)
                        break
            if k.mnemonic=="ret":break
        dump(md,data,parser,end,model+" identification parser "+hex(op),True)
    fields=[]
    off=field-delta-BASE
    for i in range(900):
        mode,b1,o1,b2,o2,_,fn,arg,_=struct.unpack_from("<6IQ2I",data,off+i*40)
        if mode<=2 and b1 in found and o1<=0x10000 and BASE<=fn<BASE+len(data) and fn%4==0:
            fields.append(dict(id=i,mode=mode,object=b1,offset=o1,decoder=hex(fn),arg=arg))
    print("IDENT_FIELDS",model,json.dumps(fields),flush=True)
    print("IDENT_OBJECTS",model,sorted(found),flush=True)

    from capability_audit import consumers
    consumers(data,model,getter+0x14ec,refs,BASE)
