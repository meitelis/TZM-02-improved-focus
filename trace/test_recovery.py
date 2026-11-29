"""Replay the captured Z9 mode/endpoint packets, inspect replies and verify recovery recorder."""
import argparse,contextlib,io
from pathlib import Path
import persistent as old
import persistent_endpoint as endpoint
import persistent_marker as marker
import persistent_failure as failure
import persistent_recovery as p
from persistent import v2
from test_marker import Model, STACK, RETURN, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC
from test_v6_subset import SAMPLE,TARGET,ENABLED,PENDING,RAM
from thumb_subset import UC_HOOK_CODE
from isolate_retry import state

MODE=RAM+0x831
REF=RAM+0xac2
MODE18=bytes.fromhex("5515017e0308000c00000000")
EXTEND=bytes.fromhex("550608100200004d15ff3f6d")
OTHER=bytes.fromhex("55020800ffa200fe00000000")
def raw(m,prefix):
    m.cpu.mem_write(RAM+0x988,prefix.ljust(20,b"\0"))
    m.call(0x5dc0);m.call(0x5cf8)
def tap(m):
    replies=[];length=[0]
    def begin(c,a,s,d):length[0]=c.r[2]
    def stage(c,a,s,d):
        if c.r[0]==0 and length[0]:
            f=bytes(c.mem_read(c.r[1],length[0]))
            assert sum(f)%256==0
            replies.append(f);length[0]=0
    m.cpu.hook_add(UC_HOOK_CODE,begin,begin=0x5e88,end=0x5e88)
    m.cpu.hook_add(UC_HOOK_CODE,stage,begin=0x740c,end=0x740c)
    return replies
def stop(m,pos):
    m.at(pos);m.refresh();m.call(0x8a94);m.motor_off()

def run(backup,stock):
    prefix,_,known=v2.images(backup,stock);base=known[v2.NAME];image=p.build(base)
    cal=(backup/"calibration.bin").read_bytes()
    def model(img):return Model(img,initial=2115,calibration=cal)
    def service(m):
        entry=m.get(0x8904,4)
        m.cpu.reg_write(UC_ARM_REG_SP,STACK);m.cpu.reg_write(UC_ARM_REG_LR,RETURN|1)
        m.cpu.emu_start(entry,RETURN,count=100000)
        assert m.cpu.reg_read(UC_ARM_REG_PC)==RETURN and m.cpu.reg_read(UC_ARM_REG_SP)==STACK
    def read(m):return p.decode(bytes(m.cpu.mem_read(old.LOG,old.SIZE)))
    # Counterfactual reference field and exact captured opcode in both stock and V2.
    for source in (known["stock"],base):
        for ref,target in ((0,6528),(832,6528),(833,128),(1632,128)):
            m=model(source);replies=tap(m);m.exact_mode()
            raw(m,MODE18);assert m.get(MODE)==18
            m.put(REF,ref,2);replies.clear();raw(m,EXTEND)
            assert m.get(TARGET,2)==target,(ref,m.get(TARGET,2))
            assert replies,"captured packet did not produce staged reply"
            print("REPLAY reference",ref,"target",target,"reply",replies[-1].hex())
    a,b=model(base),model(image);ra,rb=tap(a),tap(b)
    def both(action):
        for m in (a,b):action(m)
        assert state(a)==state(b) and ra==rb
    both(lambda m:m.exact_mode())
    for target in (2020,3340,2164,2020):
        both(lambda m:m.command(target));both(lambda m:stop(m,target));both(service)
        assert read(b)["status"]=="erased"
    both(lambda m:stop(m,2115))
    both(lambda m:raw(m,OTHER));both(lambda m:raw(m,MODE18))
    assert a.get(MODE)==18
    both(lambda m:raw(m,EXTEND))
    assert a.get(TARGET,2)==6528
    for pos in (2300,2920,3686,4516,5816,6315):
        both(lambda m:m.at(pos));both(lambda m:m.refresh());both(service)
        assert read(b)["status"]=="erased"
    both(lambda m:stop(m,6653));both(service)
    assert b.get(old.BASE+8,4)==1 and read(b)["status"]=="erased"
    both(lambda m:m.send())
    assert b.frames[-1][2:4]==(6653//4).to_bytes(2,"little")
    assert b.get(old.BASE+32,4)==1
    assert b.get(old.BASE+4,4)==1
    # Retain first events across polling and repeat mode requests. No premature save.
    for _ in range(50):
        both(lambda m:raw(m,MODE18));both(lambda m:m.send());both(service)
        assert read(b)["status"]=="erased"
    # Synthetic recovery stimulus, NOT a known physical recovery packet.
    both(lambda m:m.exact_mode());both(lambda m:m.command(3200))
    assert read(b)["status"]=="erased"
    both(lambda m:stop(m,3200));both(lambda m:m.send())
    both(service)
    result=read(b)
    assert result["status"]=="valid",result
    assert result["endpoint_position"]==6653 and result["stop_position"]==3200
    assert result["rx_dispatches"]>=52 and result["periodic_tx_calls"]>=52
    assert result["omitted_events"]>0
    assert result["events"][0]["kind"]=="periodic_tx_staged"
    assert result["events"][0]["reported_position_units"]==6653//4
    assert result["events"][-1]["reported_position_units"]==800
    assert len(b.ops)==15 and not a.ops
    both(service);assert len(b.ops)==15
    # Exact transport upgrade/rollback from currently installed V4.
    from test_relocated_install import Dock
    from install_persistent import detect_any
    legacy=old.build(base);ep=endpoint.build(base);mk=marker.build(base);fl=failure.build(base)
    tr=v2.v1.transport;d=Dock(prefix,fl)
    with contextlib.redirect_stdout(io.StringIO()):
        assert detect_any(d,base,legacy,ep,mk,fl,image)[0]=="TRACE-FAILURE"
        tr.preflight(d,prefix,fl,known["stock"]);tr.program(d,prefix,image);d.writing=False;d.pointer=0
        tr.verify(d,prefix,image)
        assert detect_any(d,base,legacy,ep,mk,fl,image)[0]=="TRACE-RECOVERY"
        tr.preflight(d,prefix,image,known["stock"]);tr.program(d,prefix,base);d.writing=False;d.pointer=0
        tr.verify(d,prefix,base)
    assert bytes(d.flash)==prefix+base
    print("PASS real captured packets, reference counterfactual, staged reply and report parity, no premature save, post-endpoint ring, stock flash model and exact rollback")
if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("backup",type=Path);a.add_argument("stock",type=Path)
    args=a.parse_args();run(args.backup,args.stock)
