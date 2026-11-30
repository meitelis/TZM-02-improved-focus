"""Execute selected actual EXPEED 7 routines with synthetic buffers.
No camera I/O, no optical model, no modification of Nikon images.
"""
import json
import struct
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn.arm64_const import UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2,UC_ARM64_REG_PC,UC_ARM64_REG_SP,UC_ARM64_REG_LR
from body_xrefs import BASE

def replay(data,model,records,getter,delta,table,field,found):
    cpu=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
    mapped=set()
    def map_range(addr,n):
        for p in range(addr&~4095,(addr+n+4095)&~4095,4096):
            if p not in mapped:
                cpu.mem_map(p,4096);mapped.add(p)
    def write(addr,b):
        map_range(addr,len(b));cpu.mem_write(addr,bytes(b))
    # This contains all selected code and jump-table targets.
    lo=(getter-0x1000)&~4095
    hi=(max(int(r["parser"],16) for r in records.values())+0x2000+4095)&~4095
    write(lo,data[lo-BASE:hi-BASE])
    rlo=(table-0x3000)&~4095
    rhi=(field+40*900+4095)&~4095
    write(rlo,data[rlo-delta-BASE:rhi-delta-BASE])
    bank,buf,kind=(0xa04854700,0xa04858740,0xa04862d44) if model.startswith("Z_9") else (0xa045b70c0,0xa045bb100,0xa045c5704)
    write(buf,b"\0"*0x10000)
    write(kind,struct.pack("<I",1))
    write(bank,b"\0"*4)
    stack=0x70001000
    map_range(stack-4096,8192)
    src=0x70010000;out=src+0x100;stop=0x70020000
    map_range(src,4096);map_range(stop,4096)
    def call(pc,*args):
        for reg,val in zip((UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2),args):
            cpu.reg_write(reg,val)
        cpu.reg_write(UC_ARM64_REG_SP,stack)
        cpu.reg_write(UC_ARM64_REG_LR,stop)
        cpu.emu_start(pc,stop,count=3000)
        assert cpu.reg_read(UC_ARM64_REG_PC)==stop and cpu.reg_read(UC_ARM64_REG_SP)==stack
        return cpu.reg_read(UC_ARM64_REG_X0)
    # Check every byte of deterministic builder output against mapping.
    payload=bytearray(range(64))
    for i in (8,0xc,0x14,0x1c,0x24,0x28):payload[i]|=1
    for op,n in ((0x27e,16),(0x37e,18)):
        write(src,payload);write(out,b"\xaa"*32)
        call(int(records[op]["builder"],16),src,out)
        actual=bytes(cpu.mem_read(out,n))
        expected=bytearray([0xaa]*n)
        # flags from low bits of source u32 fields.
        def flag(off):return payload[off]&1
        expected[1]=(flag(8)<<3)|(flag(0x1c)<<2)|(flag(0x20)<<1)|flag(0x24)
        expected[2]=(flag(0xc)<<5)|(flag(0x28)<<4)|(flag(0x10)<<3)|(flag(0x14)<<2)|flag(0x18)
        expected[3:9]=payload[4:6]+payload[:4] if op==0x27e else payload[:6]
        if op==0x37e:expected[9:11]=payload[6:8]
        expected[9 if op==0x27e else 11:n-1]=payload[0x2c:0x32]
        assert actual==expected,(hex(op),actual.hex(),expected.hex())
        print("BODY_BUILDER_PASS",model,hex(op),actual.hex(),flush=True)
    # Verify both write and read bank paths. Then parse actual TZM
    # reply, swap bank selector and run actual field getters.
    obj=buf+0x406b
    for b in (0,1):
        write(bank,struct.pack("<I",b))
        assert call(getter,9)==obj+(1-b)*0x104
        assert call(getter+0x39c,9)==obj+b*0x104
        for op,hexframe in ((0x27e,"55000b0000a0"),(0x27e,"55000d00009e"),(0x37e,"55000b0000a0"),(0x37e,"55000d00009e"),(0x67e,"55000d1234ab0000")):
            frame=bytes.fromhex(hexframe)
            write(src,frame)
            active=obj+b*0x104;inactive=obj+(1-b)*0x104
            write(active,b"\x77"*13);write(inactive,b"\x66"*13)
            call(int(records[op]["parser"],16),src)
            n=5 if op==0x67e else 4
            assert bytes(cpu.mem_read(active,13))==b"\x77"*13
            assert bytes(cpu.mem_read(inactive+6,n))==frame[1:1+n]
            # State publication is modeled by explicitly flipping the selector.
            write(bank,struct.pack("<I",1-b))
            vals={i:call(getter+0x14ec,i) for i in (77,78,79,150)}
            print("BODY_REPLY",model,hex(op),"bank",b,"fields",json.dumps(vals),flush=True)
            assert vals[77]==frame[1] and vals[78]==frame[2]
            assert vals[79]==int.from_bytes(frame[3:5],"little")
            write(bank,struct.pack("<I",b))
    # Execute the downstream field-77 range check and field-78 cache update.
    # This proves the guard and actual side effects, not their optical meaning.
    status,cache_fn,cache=(0x4108720c,0x410876b0,0xa048541a0) if model.startswith("Z_9") else (0x410817b8,0x41081c5c,0xa045b6b60)
    # Derive Z8 cache address directly from MOVZ/MOVK instructions instead
    # of relying on the above candidate absolute address.
    from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    cache=0
    for ins in md.disasm(data[cache_fn-BASE:cache_fn-BASE+0x2c],cache_fn):
        if ins.mnemonic not in ("mov","movk") or not ins.op_str.startswith("x8, #"):continue
        args=ins.op_str.split(", ")
        value=int(args[1][1:],0)
        shift=int(args[2].split("#")[1],0) if len(args)>2 else 0
        if ins.mnemonic=="mov":cache=value
        else:cache=(cache&~(0xffff<<shift))|(value<<shift)
    assert cache>0xa00000000
    for addr in (status,cache_fn):
        p=addr&~4095
        write(p,data[p-BASE:p-BASE+0x2000])
    write(bank,struct.pack("<I",0))
    for raw_status in range(256):
        write(obj+6,bytes([raw_status,13,0,0]))
        assert call(status)==(raw_status if raw_status<=6 else 2)
        write(cache,struct.pack("<I",0xdeadbeef))
        call(cache_fn)
        actual=int.from_bytes(cpu.mem_read(cache,4),"little")
        assert actual==(13 if raw_status==0 else 0xdeadbeef),(model,raw_status,hex(cache),hex(actual))
    print("STATUS_SWEEP_PASS",model,"256 byte values; 0..6 preserved; otherwise 2; cache only when zero",flush=True)
    print("BODY_REPLAY_PASS",model,"actual builders, inactive write/active read, field decode",flush=True)

    # Replay verified stock identification replies using actual Nikon
    # parsers. Lens-kind values are fixture inputs, not inferred identity.
    from capability_replay import replay
    replay(data,model,getter,delta,table,field,call,write,cpu,kind,bank,src)
    import numpy as np
    from body_xrefs import branch_index
    a,b=branch_index(np.frombuffer(data[:len(data)//4*4],dtype='<u4'))
    from af_query_audit import body
    body(data,model,getter,delta,table,field,call,write,cpu,kind,bank,src,lambda p:a[b==p].tolist())
