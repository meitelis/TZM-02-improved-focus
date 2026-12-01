"""Offline stock HAL replay for upper flash. No USB, no firmware patch.

Physical NVM erase/page operations are modeled, not hardware-qualified.
Do not infer physical flash ownership, timing or restoration from this test.
"""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import dock,firmware

def run(backup,stock,reference):
    sys.path.insert(0,str(reference.resolve()/"trace"))
    from test_marker import Model, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_PC, UC_ARM_REG_LR
    from test_v6_subset import ENABLED,PENDING
    _,images=firmware.images(backup,stock)
    cal=(backup/"calibration.bin").read_bytes()
    source=0x20001000
    payload=bytes((17+i*29)%256 for i in range(256))
    class Probe(Model):
        def __init__(self,address,lock=0xffff):
            self.address=address
            super().__init__(images["stock"],initial=800,calibration=cal)
            self.cpu.mem_map(0x14000,0xc000)
            self.cpu.mem_write(0x14000,b"\xff"*0xc000)
            self.put(0x41004020,lock,2)
            self.cpu.mem_write(source,payload)
            self.call(0x8a94)
            self.motor_off()
        def peripheral_boundary(self,cpu,address,size,data):
            if address==0x6850 and cpu.reg_read(UC_ARM_REG_R1)==self.address:
                return # exercise actual stock wrapper
            return super().peripheral_boundary(cpu,address,size,data)
        def nvm(self,cpu,address,size,data):
            ctl=cpu.reg_read(UC_ARM_REG_R0)
            dst=cpu.reg_read(UC_ARM_REG_R1)
            src=cpu.reg_read(UC_ARM_REG_R2)
            n=cpu.reg_read(UC_ARM_REG_R3)
            assert ctl==0x41004000
            assert not self.get(ENABLED) and not self.get(PENDING)
            assert self.address<=dst<self.address+256,hex(dst)
            if address==0x757c:
                assert dst==self.address and src==2
                self.ops.append(("erase",dst))
                cpu.mem_write(dst,b"\xff"*256)
            else:
                assert dst%64==0 and n==64 and dst+64<=self.address+256
                self.ops.append(("page",dst))
                cpu.mem_write(dst,bytes(cpu.mem_read(src,64)))
            cpu.reg_write(UC_ARM_REG_R0,0)
            cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
    results=[]
    for addr in [0xfe00,0x14000,0x16000,0x18000,0x1a000,0x1c000,0x1e000,0x1ff00]:
        m=Probe(addr)
        # Snapshot modeled flash, including neighboring lower and upper regions.
        before=bytes(m.cpu.mem_read(0x4000,0x1c000))
        m.cpu.mem_write(addr,b"\xff"*256)
        before=bytes(m.cpu.mem_read(0x4000,0x1c000))
        ret=m.call(0x6850,0x20000bfc,addr,source,256)
        after=bytes(m.cpu.mem_read(0x4000,0x1c000))
        off=addr-0x4000
        assert before[:off]==after[:off] and before[off+256:]==after[off+256:]
        expected=[("erase",addr)]+[("page",a) for a in range(addr,addr+256,64)]
        if m.ops:
            assert m.ops==expected and after[off:off+256]==payload
        else:
            assert before==after
        results.append({"address":hex(addr),"return":ret,"operations":m.ops,
                        "payload_matches":after[off:off+256]==payload})
        # Test again with lock bit cleared. Report actual wrapper behavior,
        # not a physical lock test: modeled primitive does not enforce locks.
        region=addr//8192
        q=Probe(addr,0xffff&~(1<<region))
        q.cpu.mem_write(addr,b"\xff"*256)
        ret=q.call(0x6850,0x20000bfc,addr,source,256)
        results[-1]["locked_wrapper_return"]=ret
        results[-1]["locked_wrapper_operations"]=q.ops
    assert results[0]["payload_matches"],"known lower-row positive control failed"
    print("UPPER_FLASH_HAL_RESULTS",json.dumps(results),flush=True)
    print("PASS bounded instruction replay; physical NVM access NOT established",flush=True)
if __name__=="__main__":
    run(*(Path(x).resolve() for x in sys.argv[1:]))
