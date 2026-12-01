"""Replay the actual stock TZM identification frames on both body versions."""
import json
import struct
from capability_audit import verify_frame, sweep, counter_replay
from body_xrefs import BASE

FRAMES={
    0x10:bytes.fromhex("5505000003300101008000000000feffffff0024831d4900000000e9"),
    0x11:bytes.fromhex("554d6f756e7420416461707465722046545a00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000004e494b4f4e00000024")
}

def identity_counterfactual(model,lens_kind,parsers,getter,bank,src,call,write,cpu,kind):
    """Separate name/vendor, capability bits, and externally seeded kind.

    These are synthetic name substitutions, not genuine native lens frames.
    The local parser/getter test cannot prove full startup classification.
    """
    from capability_audit import predicted
    selector=bank+4
    obj_id=1 if lens_kind==1 else 11
    name_off=0x12 if lens_kind==1 else 0x76
    identities=((b"Mount Adapter FTZ",b"NIKON"),
                (b"NIKKOR Z 50mm f/1.4",b"NIKON"),
                (b"Mount Adapter FTZ",b"OTHER"),
                (b"Unclassified",b"OTHER"))
    total=0
    kind_bytes=struct.pack("<I",lens_kind)
    def frame_with_identity(name,vendor):
        p=bytearray(FRAMES[0x11])
        p[1:65]=name.ljust(64,b"\0")
        p[65:70]=vendor
        p[-1]=-sum(p[:-1])&255
        verify_frame(p,74)
        return p
    try:
        for enabled in (0,1):
            caps=bytearray(FRAMES[0x10])
            caps[9]=(caps[9]&0x7f)|(enabled<<7)
            caps[-1]=-sum(caps[:-1])&255
            verify_frame(caps,28)
            for name,vendor in identities:
                for order in ((0x10,0x11),(0x11,0x10)):
                    write(selector,struct.pack("<I",0))
                    inactive=call(getter,obj_id)
                    active=call(getter+0x39c,obj_id)
                    assert inactive and active and inactive!=active
                    before=bytes(cpu.mem_read(active,0xc0))
                    frames={0x10:caps,0x11:frame_with_identity(name,vendor)}
                    for op in order:
                        write(src,frames[op]);call(parsers[op],src)
                        assert bytes(cpu.mem_read(kind,4))==kind_bytes
                        assert bytes(cpu.mem_read(active,0xc0))==before
                    write(selector,struct.pack("<I",1))
                    assert call(getter+0x39c,obj_id)==inactive
                    expected=predicted(caps)
                    actual={i:call(getter+0x14ec,i) for i in expected}
                    assert actual==expected,(model,lens_kind,name,order,actual,expected)
                    assert bytes(cpu.mem_read(inactive+name_off,64))==name.ljust(64,b"\0")
                    assert bytes(cpu.mem_read(inactive+name_off+64,5))==vendor
                    assert bytes(cpu.mem_read(kind,4))==kind_bytes
                    total+=1
    finally:
        write(kind,kind_bytes)
        write(selector,struct.pack("<I",0))
        for op in (0x10,0x11):
            write(src,FRAMES[op]);call(parsers[op],src)
        write(selector,struct.pack("<I",1))
    print("IDENT_NAME_KIND_SEPARATION_PASS",model,lens_kind,total,
          "synthetic names/vendor, flag24, parser orders; local only",flush=True)


def kind_reference_candidates(data,model,kind):
    """Find exact MOVZ/MOVK materializations of the seeded kind address.

    This inventory includes data false positives and excludes other
    addressing modes and aliases. It is not a classification call graph.
    """
    import numpy as np
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    from body_xrefs import movwide_refs,dump
    words=np.frombuffer(data[:len(data)//4*4],dtype="<u4")
    sites=movwide_refs(words,kind)
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    print("IDENT_KIND_MOVWIDE_REFS",model,hex(kind),len(sites),
          json.dumps([hex(p) for p in sites]),flush=True)
    for p in sites[:80]:
        dump(md,data,max(BASE,p-32),min(BASE+len(data),p+100),
             model+" kind-address candidate "+hex(p))


def classification_replay(data,model,getter,src,call,write,cpu,kind):
    """Execute the unmodified classifier, provider and setter.

    Seed the actual RX buffer, not the provider's return register.
    The physical receive producer and numeric kind meanings remain unknown.
    """
    import numpy as np
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    from body_xrefs import branch_index,dump
    entry=getter+0x110c
    provider=getter-0x184
    setter=getter-0x830
    alias=getter+0xbbc
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    ins=list(md.disasm(data[entry-BASE:entry-BASE+28],entry))
    assert [(i.mnemonic,i.op_str) for i in ins]==[
        ("str","x30, [sp, #-0x10]!"),("bl","#"+hex(provider)),
        ("ldrb","w8, [x0, #9]"),("mov","w9, #2"),
        ("sub","w0, w9, w8, lsr #7"),("ldr","x30, [sp], #0x10"),
        ("b","#"+hex(setter))],(model,[(i.mnemonic,i.op_str) for i in ins])
    # Inspect the actual provider and incoming callers. The fixed RAM
    # pointer does not establish physical transfer ownership.
    dump(md,data,provider,provider+0x70,model+" kind RX provider",True)
    dump(md,data,setter,setter+0x30,model+" kind setter",True)
    words=np.frombuffer(data[:len(data)//4*4],dtype="<u4")
    a,b=branch_index(words)
    for target in (entry,alias,setter,provider):
        sites=a[b==target].tolist()
        print("IDENT_CLASSIFIER_CALLERS",model,hex(target),len(sites),
              json.dumps([hex(p) for p in sites]),flush=True)
        for p in sites[:30]:
            dump(md,data,p-40,p+48,model+" classifier caller "+hex(p))
    # Both versions' provider is a leaf returning a constant RAM address.
    # Run it directly and independently reconstruct that address.
    ops=list(md.disasm(data[provider-BASE:provider-BASE+20],provider))
    assert len(ops)==5 and ops[-1].mnemonic=="ret"
    raw=0
    for j,i in enumerate(ops[:4]):
        assert i.mnemonic==("mov" if j==0 else "movk") and i.op_str.startswith("x0, #")
        args=i.op_str.split(", ")
        value=int(args[1][1:],0)
        shift=int(args[2].split("#")[1],0) if len(args)>2 else 0
        raw|=value<<shift
    assert raw>0xa00000000 and call(provider)==raw
    old=bytes(cpu.mem_read(kind,4))
    write(raw,b"\\0"*28)
    try:
        for initial in (1,2):
            for value in range(256):
                p=bytearray(FRAMES[0x10])
                p[9]=value
                p[-1]=-sum(p[:-1])&255
                write(raw,p)
                write(kind,struct.pack("<I",initial))
                call(entry)
                assert bytes(cpu.mem_read(kind,4))==struct.pack("<I",2-(value>>7)),(model,value,initial)
                assert bytes(cpu.mem_read(raw,28))==p
    finally:
        write(raw,b"\\0"*28)
        write(kind,old)
    print("IDENT_CLASSIFIER_REPLAY_PASS",model,hex(entry),hex(setter),hex(raw),
          "512 cases; actual provider and setter; synthetic RX bytes",flush=True)


def replay(data,model,getter,delta,table,field,call,write,cpu,kind,bank,src):
    off=table-delta-BASE
    parsers={struct.unpack_from("<H",data,off+i*48)[0]:struct.unpack_from("<Q",data,off+i*48+32)[0] for i in (0,1)}
    # Map real memcpy implementation (called by 0x11).
    memcpy=0x4127f900 if model.startswith("Z_9") else None
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    ins=list(md.disasm(data[parsers[0x11]-BASE:parsers[0x11]-BASE+0x80],parsers[0x11]))
    calls=[int(i.op_str[1:],16) for i in ins if i.mnemonic=="bl"]
    copy=[p for p in calls if p not in (getter,getter+0x730)]
    assert len(set(copy))==1,copy
    memcpy=copy[0]
    p=memcpy&~4095
    write(p,data[p-BASE:p-BASE+0x4000])
    # Fields tied to 0x10 byte 9 and the adjacent bit fields; the body
    # getter is real, rather than a reconstruction of its bit operations.
    mapping={1:2,2:3,3:8,4:9,5:10,6:11,7:12,8:13,9:14,10:15,11:16,12:17,14:4,15:5,16:6,17:7}
    for lens_kind in (1,2):
        write(kind,struct.pack("<I",lens_kind))
        write(bank,struct.pack("<II",0,0))
        obj_id=1 if lens_kind==1 else 11
        obj=call(getter,obj_id)
        assert obj
        # Only the mapped fields are compared; don't overwrite other
        # object storage or infer untouched bytes are transmitted.
        before=bytes(cpu.mem_read(obj,0xc0))
        frame=FRAMES[0x10]
        verify_frame(frame,28)
        write(src,frame);call(parsers[0x10],src)
        after=bytes(cpu.mem_read(obj,0xc0))
        for wire,dst in mapping.items():assert after[dst]==frame[wire]
        print("IDENT_BODY_BYTES",model,lens_kind,obj_id,hex(obj),json.dumps({str(dst):after[dst] for dst in mapping.values()}),flush=True)
        frame=FRAMES[0x11]
        verify_frame(frame,74)
        write(src,frame);call(parsers[0x11],src)
        name_off=0x12 if lens_kind==1 else 0x76
        name=bytes(cpu.mem_read(obj+name_off,64))
        vendor=bytes(cpu.mem_read(obj+name_off+64,5))
        assert name==frame[1:65] and vendor==frame[65:70]
        print("IDENT_BODY_NAME",model,lens_kind,name.rstrip(b"\0").decode("ascii"),vendor.decode("ascii"),flush=True)
        # Identification objects use the independent selector at bank+4.
        write(bank+4,struct.pack("<I",1))
        active=call(getter+0x39c,obj_id)
        assert active==obj,(model,lens_kind,hex(obj),hex(active))
        print("IDENT_ACTIVE_BANK",model,lens_kind,hex(obj),hex(active),
              bytes(cpu.mem_read(active,18)).hex() if active else None,flush=True)
        ids=(24,25,26,27,28,29,30,31,32,33,34,35,51,52,53,54,55)
        vals={i:call(getter+0x14ec,i) for i in ids}
        # Differential field getter: flip individual bits of identification
        # bytes mapped to object offsets 14..17, and record actual field
        # values. Do not assign semantics without consumers.
        if lens_kind==1 and active:
            changes=[]
            for off in range(14,18):
                orig=bytes(cpu.mem_read(active+off,1))[0]
                for bit in range(8):
                    write(active+off,bytes([orig^(1<<bit)]))
                    new={i:call(getter+0x14ec,i) for i in ids}
                    diff={i:new[i] for i in ids if new[i]!=vals[i]}
                    if diff:changes.append((off,bit,diff))
                write(active+off,bytes([orig]))
            print("IDENT_BIT_SWEEP",model,json.dumps(changes),flush=True)
        assert vals=={i:(1 if i==24 else 128 if i==51 else 0) for i in ids},(model,lens_kind,vals)
        sweep(model,lens_kind,FRAMES[0x10],parsers[0x10],getter,bank,src,call,write,cpu)
        counter_replay(data,model,lens_kind,FRAMES[0x10],parsers[0x10],getter,bank,src,call,write,cpu,BASE)
        identity_counterfactual(model,lens_kind,parsers,getter,bank,src,call,write,cpu,kind)
        print("IDENT_BODY_FIELDS",model,lens_kind,json.dumps(vals),flush=True)
        # The separate selector must not switch object 9 movement banks.
        write(bank+4,struct.pack("<I",0))
        assert call(getter+0x39c,obj_id)!=obj
        write(bank,struct.pack("<I",1))
        assert call(getter+0x39c,obj_id)!=obj
        write(bank+4,struct.pack("<I",1))
        assert call(getter+0x39c,obj_id)==obj
        write(bank,struct.pack("<II",0,0))
    classification_replay(data,model,getter,src,call,write,cpu,kind)
    kind_reference_candidates(data,model,kind)
    print("IDENT_BODY_REPLAY_PASS",model,flush=True)
