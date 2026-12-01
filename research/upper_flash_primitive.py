"""Offline NVM register-level model, executing actual stock Thumb instructions.
No USB or hardware operations. NVM timing, power loss, bus/cache behavior and
physical controller correctness remain unmodeled. Only known input images.
"""
import json,sys,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import dock,firmware

def run(backup,stock,reference):
    sys.path.insert(0,str(reference/"af-audit"/"history"))
    from thumb_subset import Uc,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC
    prefix,images=firmware.images(backup,stock)
    full=prefix+images["early-arrival"]+b"\xff"*0xc000
    assert len(full)==0x20000
    assert hashlib.sha256(full).hexdigest()=="cc40ad065187dfe035f4b18194b7da37984bf2adf040044e49839ae0727527e7", "reconstructed exact physical dump mismatch"
    NVM=0x41004000
    SOURCE=0x20001000
    DESC=0x20000bfc
    # Return PC is outside executable code; emulation stops before executing it.
    RETURN=0x3f00
    STACK=0x20002e28
    class Device(Uc):
        def __init__(self,region):
            super().__init__(0,0)
            self.region=region
            self.ops=[];self.buffer={};self.address=None
            self.mem_map(0,0x20000);self.mem_map(0x20000000,0x4000);self.mem_map(NVM,0x1000)
            self.mem_write(0,full)
            self.mem_write(DESC+16,NVM.to_bytes(4,"little"))
            self.mem_write(0x20000634+16,NVM.to_bytes(4,"little"))
            self.mem_write(NVM+8,(0x30800).to_bytes(4,"little"))
            self.mem_write(NVM+0x14,b"\x01");self.mem_write(NVM+0x20,b"\xff\xff")
        def _wr(self,a,n,v):
            v&=(1<<(8*n))-1  # actual STRH truncates the CPU register to 16 bits
            if a<0x20000:
                # The actual page routine writes halfwords to flash-mapped
                # page-buffer addresses. Do not silently let it touch other rows.
                assert self.region<=a and a+n<=self.region+256 and n==2
                assert a%2==0 and a not in self.buffer
                self.buffer[a]=v&0xffff
                return
            if a==NVM+0x1c:
                assert n==4;self.address=v*2
                assert self.region<=self.address<self.region+256,hex(self.address)
            elif a==NVM+0x18:
                assert n==2
                # W1C modeled for status; no physical error injection here.
                v=0
            elif a==NVM:
                assert n==2 and v>>8==0xa5
                cmd=v&255
                if cmd==0x44:
                    self.buffer.clear()
                elif cmd in (0x40,0x41):
                    assert self.address==self.region
                    lock=self._rd(NVM+0x20,2);bit=1<<(self.region//8192)
                    super()._wr(NVM+0x20,2,lock&~bit if cmd==0x40 else lock|bit)
                    self.ops.append(("lock-command",cmd,self.address))
                elif cmd==2:
                    assert self.address==self.region and self._rd(NVM+0x20,2)&(1<<(self.region//8192))
                    self.mem_write(self.region,b"\xff"*256)
                    self.ops.append(("erase",self.address))
                elif cmd==4:
                    assert self.address%64==0 and self._rd(NVM+0x20,2)&(1<<(self.region//8192))
                    assert sorted(self.buffer)==list(range(self.address,self.address+64,2))
                    data=b"".join(self.buffer[x].to_bytes(2,"little") for x in sorted(self.buffer))
                    old=self.mem_read(self.address,64)
                    self.mem_write(self.address,bytes(x&y for x,y in zip(old,data)))
                    self.ops.append(("page",self.address))
                    self.buffer.clear()
                else:raise AssertionError(("unknown NVM command",hex(v)))
            return super()._wr(a,n,v)
        def call(self,entry,*args):
            for i,v in enumerate(args):self.reg_write(i,v)
            self.reg_write(UC_ARM_REG_SP,STACK);self.reg_write(UC_ARM_REG_LR,RETURN|1)
            self.emu_start(entry|1,RETURN,count=100000)
            assert self.reg_read(UC_ARM_REG_PC)==RETURN and self.reg_read(UC_ARM_REG_SP)==STACK
            return self.reg_read(0)
    payload=bytes((17+i*29)%256 for i in range(256))
    for address in (0x14000,0x16000,0x18000,0x1a000,0x1c000,0x1e000,0x1ff00):
        m=Device(address);m.mem_write(SOURCE,payload)
        assert m.call(0x6850,DESC,address,SOURCE,256)==0
        assert m.ops==[("erase",address)]+[("page",a) for a in range(address,address+256,64)]
        expected=full[:address]+payload+full[address+256:]
        assert m.mem_read(0,0x20000)==expected
        # The real stock erase primitive can restore an isolated row; no
        # dependency on a second destructive application write or USB reset.
        m.call(0x757c,NVM,address,2)
        assert m.ops[-1]==("erase",address) and m.mem_read(0,0x20000)==full
        print("UPPER_NVM_REGISTER_PASS",hex(address),len(m.ops),flush=True)
    # Bootloader's actual row writer, independent of application; no USB state
    # transition or streaming extent assumed. Test the same isolated upper row.
    # This is an offline call, not a way to invoke arbitrary addresses via USB.
    m=Device(0x14000);m.mem_write(SOURCE,payload)
    assert m.call(0x450,0x20000634,0x14000,SOURCE,256)==0
    assert m.mem_read(0,0x20000)==full[:0x14000]+payload+full[0x14100:]
    assert m.ops==[("erase",0x14000)]+[("page",a) for a in range(0x14000,0x14100,64)]
    m.call(0xd18,NVM,0x14000,2)
    assert m.mem_read(0,0x20000)==full
    print("UPPER_BOOTLOADER_REGISTER_PASS",flush=True)
if __name__=="__main__":
    run(*(Path(p).resolve() for p in sys.argv[1:]))
