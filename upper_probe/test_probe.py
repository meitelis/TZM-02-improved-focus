"""Actual compiled probe plus real row-loop replay, mocked NVM operations."""
import json,sys
from pathlib import Path
from build_probe import ROOT,ROW,CAPACITY,PATTERN,apply,base_images,sha
import dock
backup,stock,reference,bundle=(Path(p).resolve() for p in sys.argv[1:])
sys.path.insert(0,str(reference/"trace"))
from test_marker import Model,STACK,RETURN,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC,UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3
from test_v6_subset import ENABLED,PENDING
prefix,base,full=base_images(backup,stock)
spec=json.loads(bundle.read_text())
cal=(backup/"calibration.bin").read_bytes()
NVM=0x41004000
class Probe(Model):
    def __init__(self,image,occupied=False):
        super().__init__(image,initial=800,calibration=cal)
        self.cpu.mem_map(0x14000,0xc000)
        self.cpu.mem_write(0x14000,b"\xff"*0xc000)
        if occupied:self.cpu.mem_write(ROW,PATTERN)
        self.call(0x8a94);self.motor_off()
    def peripheral_boundary(self,cpu,address,size,data):
        if address==0x6850 and cpu.reg_read(UC_ARM_REG_R1)==ROW:return
        return super().peripheral_boundary(cpu,address,size,data)
    def nvm(self,cpu,address,size,data):
        ctl=cpu.reg_read(UC_ARM_REG_R0);dst=cpu.reg_read(UC_ARM_REG_R1)
        src=cpu.reg_read(UC_ARM_REG_R2);n=cpu.reg_read(UC_ARM_REG_R3)
        assert ctl==NVM and not self.get(ENABLED) and not self.get(PENDING)
        assert not self.get(0x2000082c)
        if address==0x757c:
            assert dst==ROW and src==2
            cpu.mem_write(dst,b"\xff"*256);self.ops.append(("erase",dst))
        else:
            assert ROW<=dst<ROW+256 and dst%64==0 and n==64
            cpu.mem_write(dst,bytes(cpu.mem_read(src,64)));self.ops.append(("page",dst))
        cpu.reg_write(UC_ARM_REG_R0,0);cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
    def service(self):
        entry=self.get(0x8904,4)
        self.cpu.reg_write(UC_ARM_REG_SP,STACK);self.cpu.reg_write(UC_ARM_REG_LR,RETURN|1)
        self.cpu.emu_start(entry,RETURN,count=150000)
        assert self.cpu.reg_read(UC_ARM_REG_PC)==RETURN and self.cpu.reg_read(UC_ARM_REG_SP)==STACK
    def quiet(self):
        self.put(0x2000082c,0)
        self.put(0x20000878,0);self.put(0x20000879,0);self.put(0x2000087a,0)
    def run_idle(self):
        for _ in range(12):self.service()
for name in ("write","clear"):
    image=apply(base,spec[name]);assert sha(image)==spec[name]["image_sha256"]
    m=Probe(image,name=="clear")
    before=bytes(m.cpu.mem_read(0x4000,0x1c000))
    # No operation until communication observed and subsequently quiescent.
    m.quiet();m.run_idle();assert not m.ops
    m.put(0x2000082c,1);m.run_idle();assert not m.ops
    m.quiet();m.run_idle()
    expected=[("erase",ROW)]+([("page",a) for a in range(ROW,ROW+256,64)] if name=="write" else [])
    assert m.ops==expected,(name,m.ops)
    after=bytes(m.cpu.mem_read(0x4000,0x1c000));off=ROW-0x4000
    assert before[:off]==after[:off] and before[off+256:]==after[off+256:]
    assert after[off:off+256]==(PATTERN if name=="write" else b"\xff"*256)
    m.run_idle();assert m.ops==expected
    for bad,val,size in ((0x20000c0c,0,4),(NVM+8,0,4),(NVM+0x20,0xfbff,2),(NVM+0x14,0,1),(NVM+0x18,4,2),(0x20000878,1,1)):
        q=Probe(image,name=="clear")
        q.put(0x2000082c,1);q.service();q.quiet();q.put(bad,val,size)
        q.run_idle();assert not q.ops,(name,hex(bad),q.ops)
    q=Probe(image,name=="write")
    q.put(0x2000082c,1);q.service();q.quiet();q.run_idle()
    assert not q.ops,"wrong initial row state must be no-op"
    print("UPPER_PROBE_PASS",name,sha(image),flush=True)
