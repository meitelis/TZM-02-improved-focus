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

    # Actual transport-result callback -> actual movement callback ->
    # actual one-shot dispatch. Model only the four external service
    # boundaries, not the result classification or event notification.
    transport,busy,stored,gate,parse,update,fail,unlock=(
        (0x410a194c,0xa04854600,0xa04854628,0x40d7618c,0x41087544,0x4107ffbc,0x41087410,0x4107663c)
        if z9 else
        (0x4109becc,0xa045b6fc8,0xa045b6ff0,0x40d713d4,0x41081af0,0x4107a568,0x410819bc,0x41070d24))
    for addr in (transport,gate,parse,update,fail,unlock):
        p=addr&~4095
        write(p,data[p-BASE:p-BASE+0x1000])
    # Some service entry points are adjacent to other real functions.
    # Hook just their entry instruction, never replace shared code.
    calls=[]
    gate_result=[0]
    def boundary(c,a,s,d):
        name={gate:"gate",parse:"parse",update:"update",fail:"fail",unlock:"unlock"}[a]
        calls.append((name,c.reg_read(UC_ARM64_REG_X0),c.reg_read(UC_ARM64_REG_X1)))
        c.reg_write(UC_ARM64_REG_X0,gate_result[0] if a==gate else 0)
        c.reg_write(UC_ARM64_REG_PC,c.reg_read(UC_ARM64_REG_LR))
    for addr in (gate,parse,update,fail,unlock):
        cpu.hook_add(UC_HOOK_CODE,boundary,begin=addr,end=addr)
    for op,index,cmd in ((0x27e,0x12,39),(0x37e,0x13,40)):
        for transport_status in (0,1,2,6,0xffffffff):
            for gate_value in (0,1):
                gate_result[0]=gate_value
                put(busy,1,1)
                put(stored,callbacks[op],8)
                put(stored+8,cmd);put(stored+16,0)
                put(slots+index*8,recipient,8)
                put(state,0xb);put(state+4,0);put(word,0x1234,2)
                write(payload,struct.pack("<IB3x",transport_status,0x69))
                seen.clear();calls.clear()
                call(transport)
                expected=int(transport_status!=1)
                assert seen==[(tag|index,expected)],(model,op,transport_status,seen)
                assert get(busy,1)==0 and get(slots+index*8,8)==0
                expected_calls=["gate"]+([] if gate_value else ["parse","update"]) if transport_status==1 else ["fail"]
                assert [c[0] for c in calls]==expected_calls+["unlock"],(model,op,calls)
                if transport_status==1 and not gate_value:
                    assert calls[1][1:]==(cmd,0)
                if transport_status!=1:assert calls[0][1]==cmd
                print("TRANSPORT_CHAIN",model,hex(op),hex(transport_status),gate_value,expected,[c[0] for c in calls],flush=True)
    print("TRANSPORT_CHAIN_PASS",model,"20 cases; actual completion chain; external service calls modeled",flush=True)
