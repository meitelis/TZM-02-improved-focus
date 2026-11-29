"""Exercise endpoint trigger with previously qualified stock HAL/row-loop model."""
import argparse
from pathlib import Path
import persistent as old
import persistent_endpoint as endpoint
import persistent_marker as marker
import persistent_failure as p
from persistent import v2
from test_marker import Model, STACK, RETURN, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC
from test_v6_subset import SAMPLE,TARGET,ENABLED,PENDING,RAM

def run(backup,stock):
    prefix,_,known=v2.images(backup,stock)
    base=known[v2.NAME]
    image=p.build(base)
    cal=(backup/"calibration.bin").read_bytes()
    def setup():
        m=Model(image,initial=800,calibration=cal)
        m.exact_mode()
        return m
    def service(m):
        assert m.get(0x8904,4)==p.SERVICE|1
        m.cpu.reg_write(UC_ARM_REG_SP,STACK)
        m.cpu.reg_write(UC_ARM_REG_LR,RETURN|1)
        m.cpu.emu_start(p.SERVICE|1,RETURN,count=100000)
        assert m.cpu.reg_read(UC_ARM_REG_PC)==RETURN
        assert m.cpu.reg_read(UC_ARM_REG_SP)==STACK
    def read(m):
        return p.decode(bytes(m.cpu.mem_read(old.LOG,old.SIZE)))
    def stop(m,actual):
        m.at(actual);m.refresh();m.call(0x8a94);m.motor_off()
    m=setup()
    service(m)
    for target in (1200,2400,800,3340,2164):
        m.command(target)
        service(m)
        stop(m,target)
        service(m)
        assert not m.ops
        assert read(m)["status"]=="erased"
    for _ in range(25):
        m.command(2164)
    m.command(6528)
    service(m)
    assert not m.ops
    count=m.get(old.BASE+4,4)
    for _ in range(50):
        for op in (0,0x7001,1):
            m.packet(op)
    assert m.get(old.BASE+4,4)==count
    stop(m,6528)
    service(m)
    data=read(m)
    assert data["status"]=="valid" and data["target"]==6528
    assert data["position"]==6528 and len(data["records"])==23
    assert data["records"][-1]["opcode"]=="0x000c"
    assert data["records"][-1]["after_target"]==6528
    assert len(m.ops)==15
    for _ in range(3):service(m)
    assert len(m.ops)==15
    # Also capture an endpoint request that stops short of its goal.
    m=setup();m.command(6528);stop(m,1000);service(m)
    assert read(m)["position"]==1000
    # Also capture a measured near-endpoint position after a nonendpoint request.
    m=setup();m.command(6200);stop(m,6450);service(m)
    assert read(m)["position"]==6450
    # No writes with active/pending motor, unverified descriptor, lock or geometry.
    for address,value,width in ((PENDING,1,1),(ENABLED,1,1),(0x20000c0c,0,4),(0x41004008,0,4),(0x41004020,0xff7f,2),(old.LOG,0,4)):
        m=setup();m.command(6528);stop(m,6528);m.put(address,value,width)
        service(m);assert not m.ops
    from test_relocated_install import Dock
    from install_persistent import detect_any
    import contextlib,io
    legacy=old.build(base);ep=endpoint.build(base);mk=marker.build(base)
    tr=v2.v1.transport;d=Dock(prefix,mk)
    with contextlib.redirect_stdout(io.StringIO()):
        assert detect_any(d,base,legacy,ep,mk,image)[0]=="TRACE-MARKER"
        tr.preflight(d,prefix,mk,known["stock"])
        tr.program(d,prefix,image);d.writing=False;d.pointer=0
        tr.verify(d,prefix,image)
        assert detect_any(d,base,legacy,ep,mk,image)[0]=="TRACE-FAILURE"
        tr.preflight(d,prefix,image,known["stock"])
        tr.program(d,prefix,base);d.writing=False;d.pointer=0
        tr.verify(d,prefix,base)
    assert bytes(d.flash)==prefix+base
    print("PASS ordinary-stop refusal, polling filter, endpoint and short-of-target capture, real HAL model, direct upgrade and rollback")
if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("backup",type=Path);a.add_argument("stock",type=Path)
    args=a.parse_args();run(args.backup,args.stock)
