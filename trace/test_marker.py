"""Run the actual stock HAL and row loop; model only the physical erase/page operations."""
import argparse
from pathlib import Path
import struct
import persistent as old
import persistent_endpoint as endpoint
import persistent_marker as p
from persistent import v2
from isolate_retry import Firmware, RAM, state
from test_v6_subset import SAMPLE,TARGET,ENABLED,PENDING,STACK,RETURN
from thumb_subset import UC_HOOK_CODE, UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_PC,UC_ARM_REG_LR,UC_ARM_REG_SP

class Model(Firmware):
    def __init__(self,*args,**kwargs):
        self.ops=[]
        super().__init__(*args,**kwargs)
        self.put(0x20000c0c,0x41004000,4)
        self.put(0x41004008,0x30800,4)
        self.put(0x41004014,1)
        self.put(0x41004020,0xffff,2)
        for pc in (0x757c,0x759c):
            self.cpu.hook_add(UC_HOOK_CODE,self.nvm,begin=pc,end=pc)
    def peripheral_boundary(self,cpu,address,size,data):
        if address==0x6850 and p.LOG<=cpu.reg_read(UC_ARM_REG_R1)<old.END:
            # Do NOT bypass the stock wrapper; exercise bounds, lock and row loop.
            return
        return super().peripheral_boundary(cpu,address,size,data)
    def nvm(self,cpu,address,size,data):
        controller=cpu.reg_read(UC_ARM_REG_R0)
        addr=cpu.reg_read(UC_ARM_REG_R1)
        src=cpu.reg_read(UC_ARM_REG_R2)
        n=cpu.reg_read(UC_ARM_REG_R3)
        assert controller==0x41004000
        assert p.LOG<=addr<old.END
        assert not self.get(ENABLED) and not self.get(PENDING)
        if address==0x757c:
            assert addr%256==0 and src==2
            cpu.mem_write(addr,b"\xff"*256)
            self.ops.append(("erase",addr))
        else:
            assert addr%64==0 and n==64 and addr+64<=old.END
            cpu.mem_write(addr,bytes(cpu.mem_read(src,64)))
            self.ops.append(("page",addr))
        cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))

def run(backup,stock):
    prefix,_,known=v2.images(backup,stock)
    base=known[v2.NAME]
    image=p.build(base)
    cal=(backup/"calibration.bin").read_bytes()
    def setup():return Model(image,initial=800,calibration=cal)
    def service(m):
        assert m.get(0x8904,4)==p.SERVICE|1
        # The real 512-byte row-copy path is longer than the ordinary 12k
        # instruction motor/dispatcher budget; still fail on a finite bound.
        m.cpu.reg_write(UC_ARM_REG_SP,STACK)
        m.cpu.reg_write(UC_ARM_REG_LR,RETURN|1)
        m.cpu.emu_start(p.SERVICE|1,RETURN,count=60000)
        assert m.cpu.reg_read(UC_ARM_REG_PC)==RETURN
        assert m.cpu.reg_read(UC_ARM_REG_SP)==STACK
    def read(m):
        return p.decode(bytes(m.cpu.mem_read(p.LOG,768)))
    m=setup();service(m)
    assert not m.ops
    m.exact_mode()
    service(m)
    assert read(m)["marker"]["status"]=="valid"
    assert read(m)["trace"]["status"]=="erased"
    assert [a for k,a in m.ops if k=="erase"]==[p.MARK]
    m.command(1200)
    service(m)
    assert read(m)["trace"]["status"]=="erased"
    m.at(1200);m.refresh();m.call(0x8a94);m.motor_off()
    service(m)
    result=read(m)
    assert result["trace"]["status"]=="valid",result
    assert result["trace"]["records"][-1]["after_target"]==1200
    assert [a for k,a in m.ops if k=="erase"]==[p.MARK,p.LOG,p.LOG+256]
    assert len(m.ops)==15
    for _ in range(3):service(m)
    assert len(m.ops)==15
    for case in ("descriptor","geometry","lock","occupied"):
        m=setup()
        m.exact_mode()
        if case=="descriptor":m.put(0x20000c0c,0,4)
        if case=="geometry":m.put(0x41004008,0,4)
        if case=="lock":m.put(0x41004020,0xff7f,2)
        if case=="occupied":m.put(p.MARK,0,4)
        service(m)
        assert not m.ops,case
    # Compare ordinary commands and controller state before foreground save.
    a=Firmware(base,initial=800,calibration=cal); b=setup()
    # Ignore simulated peripheral descriptor which is not part of real AF changes.
    a.put(0x20000c0c,0x41004000,4)
    for sel in (2,3,6,0,2):
        for m in (a,b):m.packet(0x7e01,selector=sel)
        for pos in (800,1200,3200,6528,128):
            for m in (a,b):m.command(pos);m.at(pos);m.tick()
            assert state(a)==state(b)
    # Verify both direct upgrade and rollback, including a populated capture.
    from test_relocated_install import Dock
    from install_persistent import detect_any
    import contextlib,io
    legacy=old.build(base);ep=endpoint.build(base)
    tr=v2.v1.transport;d=Dock(prefix,ep)
    with contextlib.redirect_stdout(io.StringIO()):
        assert detect_any(d,base,legacy,ep,image)[0]=="TRACE-ENDPOINT"
        tr.preflight(d,prefix,ep,known["stock"])
        tr.program(d,prefix,image);d.writing=False;d.pointer=0
        tr.verify(d,prefix,image)
        assert detect_any(d,base,legacy,ep,image)[0]=="TRACE-MARKER"
        tr.preflight(d,prefix,image,known["stock"])
        tr.program(d,prefix,base);d.writing=False;d.pointer=0
        tr.verify(d,prefix,base)
    assert bytes(d.flash)==prefix+base
    print("PASS actual stock HAL wrapper and row loop, three modeled erase rows, 12 page writes, marker and movement trace, safeguards and exact rollback")

if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("backup",type=Path);a.add_argument("stock",type=Path)
    args=a.parse_args()
    run(args.backup,args.stock)
