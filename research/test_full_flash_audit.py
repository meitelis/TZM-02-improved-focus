"""Offline test of read-only audit, never touches USB."""
import struct
from full_flash_audit import audit,read,CAPACITY,BASE,PARAM_BLOCK,PAGE

class Mock:
    def __init__(self):
        self.data=bytearray((i*7+i//257)%256 for i in range(CAPACITY))
        self.data[0x14000:]=b"\xff"*(CAPACITY-0x14000)
        self.param=0x30800
        self.lock=0x7fff
        self.requests=[]
        self.corrupt=False
    def write(self,ep,p,timeout):
        assert ep==1 and p[:6]==bytes.fromhex("952768180303") and len(p)==64
        self.addr=struct.unpack_from("<I",p,6)[0]
        self.requests.append(self.addr)
        return 64
    def read(self,ep,n,timeout):
        assert ep==0x81 and n==64
        if self.addr==PARAM_BLOCK:
            b=bytearray(64)
            struct.pack_into("<I",b,8,self.param)
            struct.pack_into("<H",b,0x20,self.lock)
            return bytes(b)
        off=self.addr-BASE if self.addr>=BASE else self.addr
        b=bytes(self.data[off:off+PAGE])
        if self.corrupt and self.addr==0x1ffc0:return b"\0"*64
        return b

def run():
    m=Mock();prefix=bytes(m.data[:0x5000]);stock=bytes(m.data[0x5000:0xa040])
    data,r=audit(m,prefix,stock,lambda *a:None)
    assert data==m.data and len(data)==CAPACITY
    assert r["upper_all_ff"] and len(r["erased_unlocked_candidate_regions"])==5
    assert sum(x["bytes"] for x in r["erased_unlocked_candidate_regions"])==40960
    assert m.requests.count(BASE+0x1ffc0)==1 and m.requests.count(0x1ffc0)==1
    for bad in (0x20000,BASE+CAPACITY,PARAM_BLOCK+64,1,-64):
        try:read(m,bad)
        except ValueError:pass
        else:raise AssertionError("out-of-range read accepted")
    for mode in ("geometry","prefix","mismatch"):
        m=Mock()
        if mode=="geometry":m.param=0x30400
        if mode=="prefix":m.data[0x4100]^=1
        if mode=="mismatch":m.corrupt=True
        try:audit(m,prefix,stock,lambda *a:None)
        except ValueError:pass
        else:raise AssertionError("invalid audit accepted: "+mode)
    print("PASS read-only opcode, 128 KiB dual-address audit, locked region excluded, mismatch/geometry/range refusal")
if __name__=="__main__":run()
