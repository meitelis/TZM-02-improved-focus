from pathlib import Path
import struct, sys
import stock_restore_v2 as r
import install_af_precision as i
class Dock:
    def __init__(self,prefix,app):
        self.flash=bytearray(prefix+app);self.writing=False;self.pointer=0;self.writes=0
    def write(self,ep,packet,timeout):
        assert ep==1 and len(packet)==64
        if self.writing:
            assert r.APP<=self.pointer<=r.END-r.PAGE
            self.flash[self.pointer:self.pointer+64]=packet;self.pointer+=64;self.writes+=1;self.reply=packet
        elif packet[:6]==r.MAGIC+b'\x03\x03':
            self.pointer=struct.unpack_from('<I',packet,6)[0]
            off=self.pointer&0x07ffffff
            self.reply=bytes(self.flash[0x403e:0x4040])+bytes(62) if self.pointer==0x200005b0 else bytes(self.flash[off:off+64])
        elif packet[:6]==r.MAGIC+b'\x01\x01':
            assert self.pointer==0
            self.flash[0x4000:0x4040]=packet[6:]+bytes(4)+bytes(self.flash[0x403e:0x4040]);self.pointer=r.APP;self.writing=True;self.writes+=1;self.reply=packet
        else: raise AssertionError('unexpected packet')
        return 64
    def read(self,ep,n,timeout):
        assert (ep,n)==(0x81,64);return self.reply

def rejects(fn):
    try:fn()
    except ValueError:return
    raise AssertionError('expected rejection')

def main(stock_path, backup):
    prefix,original,candidate=i.images(backup,stock_path)
    dock=Dock(prefix,original)
    for source,target in ((original,candidate),(candidate,original)):
        count=dock.writes;i.transfer(dock,prefix,source,target);assert dock.writes-count==322
        dock.writing=False;dock.pointer=0;i.verify(dock,prefix,target)
    assert bytes(dock.flash)==(backup/'flash-prefix.bin').read_bytes()
    for pos in (0x403f,0x4100,0x5000,len(dock.flash)-1):
        dock.flash[pos]^=1;count=dock.writes
        rejects(lambda:i.transfer(dock,prefix,original,candidate));assert count==dock.writes
        dock.flash[pos]^=1
    print('PASS 322-packet modeled install and restore; exact backed-up flash; rejects four corrupt inputs')
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
