"""Run exact candidate Thumb instructions with a mocked NVM write boundary."""
import argparse
from pathlib import Path
import struct
import persistent as p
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
                assert not self.get(ENABLED) and not self.get(PENDING) and not self.get(RAM+0x82c)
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
    a,b=[Model(x,initial=800,calibration=cal) for x in (base,image)]
    expected=[]
    def command(op,selector=0,value=0):
        before=(a.get(SAMPLE,4),a.get(TARGET,2),a.get(RAM+0x831))
        for m in (a,b):m.packet(op,selector=selector,value=value)
        assert state(a)==state(b)
        if op!=0x5101:
            expected.append((op,before,(a.get(SAMPLE,4),a.get(TARGET,2),a.get(RAM+0x831))))
    for k in range(10):
        command(0x7e01,(2,3,6,0)[k%4])
        for pos in (800,1200,3200,6528,128):
            command(0xc,value=pos//4)
            for m in (a,b):
                m.at(pos);m.tick()
            assert state(a)==state(b)
    assert not b.trace_writes
    # Gate closure and idle are independently necessary. The existing model
    # omits the foreground caller; invoke the new service wrapper directly.
    def setup():
        m=Model(image,initial=800,calibration=cal)
        m.exact_mode()
        m.command(800)
        for _ in range(3):m.tick()
        m.motor_off()
        m.put(0x41004008,0x00030800,4)
        m.put(0x41004020,0xffff,2)
        return m
    m=setup()
    m.call(0xfacc)
    assert not m.trace_writes
    m.put(RAM+0x82c,0)
    m.put(ENABLED,1)
    m.call(0xfacc)
    assert not m.trace_writes
    m.put(ENABLED,0);m.put(PENDING,0)
    m.call(0xfacc)
    assert m.trace_writes==[(p.LOG+256,512),(p.LOG,256)]
    blob=bytes(m.cpu.mem_read(p.LOG,p.SIZE))
    rows=p.decode(blob)
    assert rows[-1]["opcode"]=="0x000c"
    for _ in range(3):m.call(0xfacc)
    assert len(m.trace_writes)==2
    for case in ("locked","geometry","occupied","failed"):
        m=setup()
        m.put(RAM+0x82c,0)
        if case=="locked":m.put(0x41004020,0,2)
        if case=="geometry":m.put(0x41004008,0,4)
        if case=="occupied":m.put(p.LOG,0,4)
        if case=="failed":m.fail=True
        m.call(0xfacc)
        assert len(m.trace_writes)==int(case=="failed"),case
        m.call(0xfacc)
        assert len(m.trace_writes)==int(case=="failed"),case
    # Validate actual ring contents after the multi-command dispatch replay.
    b.put(0x41004008,0x00030800,4)
    b.put(0x41004020,0xffff,2)
    b.put(RAM+0x82c,0);b.put(ENABLED,0);b.put(PENDING,0)
    b.call(0xfacc)
    rows=p.decode(bytes(b.cpu.mem_read(p.LOG,p.SIZE)))
    for row,(op,before,after) in zip(rows,expected[-p.CAP:]):
        assert int(row["opcode"],16)==op
        for key,vals in (("before",before),("after",after)):
            assert tuple(row[key+"_"+f] for f in ("position","target","mode"))==vals
    # Exact baseline / candidate programming and rollback with occupied rows.
    from test_relocated_install import Dock
    from install_persistent import detect
    import contextlib,io
    tr=v2.v1.transport
    live=bytearray(image);live[p.LOG-p.APP:p.END-p.APP]=blob
    d=Dock(prefix,bytes(live))
    with contextlib.redirect_stdout(io.StringIO()):
        assert detect(d,base,image)[0]=="TRACE"
        tr.preflight(d,prefix,bytes(live),known["stock"])
        tr.program(d,prefix,base)
        d.writing=False;d.pointer=0
        tr.verify(d,prefix,base)
    assert bytes(d.flash)==prefix+base
    print("PASS command parity, capture wrap, idle/gate checks, geometry/lock/occupied refusals, one-shot failure, integrity, exact V2 rollback in models")

if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("backup",type=Path);a.add_argument("stock",type=Path)
    args=a.parse_args()
    if not __debug__:a.error("assertions required")
    p.self_test()
    run(args.backup,args.stock)
