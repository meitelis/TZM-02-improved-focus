"""Exercise endpoint recorder with exact V2 code and mocked low-level flash HAL."""
import argparse
from pathlib import Path
import struct
import persistent as old
import persistent_endpoint as p
from persistent import v2
from isolate_retry import Firmware, RAM, state
from test_v6_subset import SAMPLE,TARGET,ENABLED,PENDING
from thumb_subset import UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R0,UC_ARM_REG_PC,UC_ARM_REG_LR

class Model(Firmware):
    def __init__(self,*args,**kwargs):
        self.trace_writes=[]
        self.fail=False
        super().__init__(*args,**kwargs)
    def peripheral_boundary(self,cpu,address,size,data):
        if address==0x6850:
            addr=cpu.reg_read(UC_ARM_REG_R1)
            if p.LOG<=addr<p.END:
                src=cpu.reg_read(UC_ARM_REG_R2)
                n=cpu.reg_read(UC_ARM_REG_R3)
                assert (addr,n) in ((p.LOG+256,512),(p.LOG,256))
                assert src==p.BASE+addr-p.LOG
                assert not self.get(ENABLED) and not self.get(PENDING)
                self.trace_writes.append((addr,n))
                if not self.fail:
                    cpu.mem_write(addr,bytes(cpu.mem_read(src,n)))
                cpu.reg_write(UC_ARM_REG_R0,int(self.fail))
                cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
                return
        return super().peripheral_boundary(cpu,address,size,data)

def run(backup,stock):
    prefix,_,known=v2.images(backup,stock)
    base=known[v2.NAME]
    image=p.build(base)
    cal=(backup/"calibration.bin").read_bytes()
    def setup():
        m=Model(image,initial=800,calibration=cal)
        m.exact_mode()
        m.put(0x41004008,0x00030800,4)
        m.put(0x41004020,0xffff,2)
        return m
    def service(m):
        assert m.get(0x8904,4)==p.SERVICE|1
        m.call(m.get(0x8904,4)&~1)
    def stop(m,actual=6528):
        m.command(6528)
        m.at(actual)
        m.refresh()
        # Emulate both actual stock arrival and timeout shutdown via stock routine.
        m.call(0x8a94)
        m.motor_off()
    m=setup()
    m.command(800)
    for _ in range(3):m.tick()
    m.motor_off()
    service(m)
    assert not m.trace_writes
    m.command(6528)
    service(m)
    assert not m.trace_writes
    m.at(6528);m.refresh();m.call(0x8a94)
    assert m.get(RAM+0x82c)==1
    service(m)
    assert m.trace_writes==[(p.LOG+256,512),(p.LOG,256)]
    blob=bytes(m.cpu.mem_read(p.LOG,p.SIZE))
    capture=p.decode(blob)
    assert capture["stop_position"]==6528
    assert capture["stop_flags"]&16
    assert capture["records"][-1]["after_target"]==6528
    for _ in range(3):service(m)
    assert len(m.trace_writes)==2
    for actual in (1000,6528):
        for gate in (0,1):
            m=setup()
            stop(m,actual)
            m.put(RAM+0x82c,gate)
            service(m)
            assert p.decode(bytes(m.cpu.mem_read(p.LOG,p.SIZE)))["stop_position"]==actual
    for case in ("locked","geometry","occupied","failed","pending"):
        m=setup()
        stop(m)
        if case=="locked":m.put(0x41004020,0xff7f,2)
        if case=="geometry":m.put(0x41004008,0,4)
        if case=="occupied":m.put(p.LOG,0,4)
        if case=="failed":m.fail=True
        if case=="pending":m.put(PENDING,1)
        service(m)
        assert len(m.trace_writes)==int(case=="failed"),case
        service(m)
        assert len(m.trace_writes)==int(case=="failed"),case
    # Compare ordinary motor and command state before the capture is triggered.
    a=Firmware(base,initial=800,calibration=cal)
    b=setup()
    a.exact_mode()
    for sel in (2,3,6,0,2):
        for m in (a,b):m.packet(0x7e01,selector=sel)
        for pos in (800,1200,3200,6528,128):
            for m in (a,b):m.command(pos);m.at(pos);m.tick()
            assert state(a)==state(b)
    # Installer recognition, downgrade, and direct old-to-new upgrade.
    from test_relocated_install import Dock
    from install_persistent import detect_any
    import contextlib,io
    tr=v2.v1.transport
    legacy=old.build(base)
    d=Dock(prefix,legacy)
    with contextlib.redirect_stdout(io.StringIO()):
        assert detect_any(d,base,legacy,image)[0]=="TRACE"
        tr.preflight(d,prefix,legacy,known["stock"])
        tr.program(d,prefix,image);d.writing=False;d.pointer=0
        tr.verify(d,prefix,image)
        assert detect_any(d,base,legacy,image)[0]=="TRACE-ENDPOINT"
        tr.preflight(d,prefix,image,known["stock"])
        tr.program(d,prefix,base);d.writing=False;d.pointer=0
        tr.verify(d,prefix,base)
    assert bytes(d.flash)==prefix+base
    print("PASS endpoint capture with open or closed gate, real stop-position snapshot, active/pending guards, flash refusal, V2 command parity and direct upgrade/rollback in models")

if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("backup",type=Path);a.add_argument("stock",type=Path)
    args=a.parse_args()
    run(args.backup,args.stock)
