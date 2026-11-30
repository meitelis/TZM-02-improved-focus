"""Replay the actual stock TZM identification frames on both body versions."""
import json
import struct
from capability_audit import verify_frame, sweep, counter_replay
from body_xrefs import BASE

FRAMES={
    0x10:bytes.fromhex("5505000003300101008000000000feffffff0024831d4900000000e9"),
    0x11:bytes.fromhex("554d6f756e7420416461707465722046545a00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000004e494b4f4e00000024")
}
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
        print("IDENT_BODY_FIELDS",model,lens_kind,json.dumps(vals),flush=True)
        # The separate selector must not switch object 9 movement banks.
        write(bank+4,struct.pack("<I",0))
        assert call(getter+0x39c,obj_id)!=obj
        write(bank,struct.pack("<I",1))
        assert call(getter+0x39c,obj_id)!=obj
        write(bank+4,struct.pack("<I",1))
        assert call(getter+0x39c,obj_id)==obj
        write(bank,struct.pack("<II",0,0))
    print("IDENT_BODY_REPLAY_PASS",model,flush=True)
