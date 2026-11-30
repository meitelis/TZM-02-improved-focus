"""Execute original Nikon callback code through one-shot notification.

The external recipient is modeled by a RET stub. The callback, all its
internal callees, and event-dispatch function execute unmodified instructions.
"""
import json
import struct
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_SP,UC_ARM64_REG_LR,UC_ARM64_REG_PC
from body_xrefs import BASE

def replay(data,model,callbacks):
    z9=model.startswith("Z_9")
    state,slots,word,tag,dispatch,helper,clear,no_op=(
        (0xa04842efc,0xa04842aa0,0xa04864294,0x4260000,0x410760dc,0x410765dc,0x410aa35c,0x410aa37c)
        if z9 else
        (0xa045a58c4,0xa045a5468,0xa045c6c54,0x4270000,0x410707c8,0x41070cc4,0x410a48dc,0x410a48fc))
    cpu=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
    mapped=set()
    def write(addr,b):
        for p in range(addr&~4095,(addr+len(b)+4095)&~4095,4096):
            if p not in mapped:
                cpu.mem_map(p,4096);mapped.add(p)
        cpu.mem_write(addr,bytes(b))
    def put(a,v,n=4):write(a,v.to_bytes(n,"little"))
    def get(a,n=4):return int.from_bytes(cpu.mem_read(a,n),"little")
    for addr in [*callbacks.values(),dispatch,helper,clear,no_op]:
        p=addr&~4095
        write(p,data[p-BASE:p-BASE+0x2000])
    stack=0x70001000;payload=0x70010000;recipient=0x70020000;stop=0x70021000
    write(stack-4096,bytes(8192));write(payload,bytes(64))
    write(recipient,bytes.fromhex("c0035fd6"));write(stop,bytes.fromhex("c0035fd6"))
    seen=[]
    def notify(c,a,s,d):
        seen.append((c.reg_read(UC_ARM64_REG_X0),get(c.reg_read(UC_ARM64_REG_X1))))
    cpu.hook_add(UC_HOOK_CODE,notify,begin=recipient,end=recipient)
    def call(pc):
        cpu.reg_write(UC_ARM64_REG_X0,0x1234)
        cpu.reg_write(UC_ARM64_REG_X1,payload)
        cpu.reg_write(UC_ARM64_REG_SP,stack)
        cpu.reg_write(UC_ARM64_REG_LR,stop)
        cpu.emu_start(pc,stop,count=3000)
        assert cpu.reg_read(UC_ARM64_REG_PC)==stop and cpu.reg_read(UC_ARM64_REG_SP)==stack
    for op,index in ((0x27e,0x12),(0x37e,0x13)):
        for result in (0,1,2,6,0x80000000,0xffffffff):
            for installed in (False,True):
                put(state,0xb);put(state+4,0x44);put(word,0x1234,2)
                put(slots+index*8,recipient if installed else 0,8)
                # The neighboring slot must be unaffected.
                put(slots+(index^1)*8,0x12345678,8)
                write(payload,struct.pack("<III",0xdeadbeef,result,0xabcdef01))
                seen.clear()
                call(callbacks[op])
                assert seen==([(tag|index,int(result!=0))] if installed else []),(model,op,result,seen)
                assert get(slots+index*8,8)==0
                assert get(slots+(index^1)*8,8)==0x12345678
                assert (get(state),get(state+4),get(word,2))==(0xa,0xb,0)
                assert bytes(cpu.mem_read(payload,12))==struct.pack("<III",0xdeadbeef,result,0xabcdef01)
                if installed:
                    call(callbacks[op])
                    assert len(seen)==1 # one-shot delivery
                print("COMPLETION_REPLAY",model,hex(op),hex(result),installed,seen,flush=True)
    print("COMPLETION_REPLAY_PASS",model,"24 cases; actual callback and dispatch; synthetic result/recipient",flush=True)
