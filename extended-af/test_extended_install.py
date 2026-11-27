import tempfile,shutil,struct,sys
from pathlib import Path
import extended_install as i
import stock_restore_v2 as r
class Dock:
    def __init__(self,prefix,app):
        self.flash=bytearray(prefix+app);self.writing=False;self.pointer=0;self.writes=0
    def write(self,ep,packet,timeout):
        assert ep==1 and len(packet)==64
        if self.writing:
            assert r.APP<=self.pointer<=i.ROW_END-r.PAGE
            self.flash[self.pointer:self.pointer+64]=packet;self.pointer+=64;self.writes+=1;self.reply=packet
        elif packet[:6]==r.MAGIC+b'\x03\x03':
            self.pointer=struct.unpack_from('<I',packet,6)[0]
            off=self.pointer&0x07ffffff
            self.reply=bytes(self.flash[0x403e:0x4040])+bytes(62) if self.pointer==0x200005b0 else bytes(self.flash[off:off+64])
        elif packet[:6]==r.MAGIC+b'\x01\x01':
            assert self.pointer==0
            self.flash[0x4000:0x4040]=packet[6:]+bytes(4)+bytes(self.flash[0x403e:0x4040]);self.pointer=r.APP;self.writing=True;self.writes+=1;self.reply=packet
        else:raise AssertionError('unexpected packet')
        return 64
    def read(self,ep,n,timeout):
        assert (ep,n)==(0x81,64);return self.reply

def reject(fn):
    try:fn()
    except ValueError:return
    raise AssertionError('expected rejection')

def main(stock_path,backup):
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp)
        for name in ('boot-config.bin','application.bin','calibration.bin','flash-prefix.bin'):shutil.copyfile(backup/name,folder/name)
        prefix,stock,custom=i.images(folder,stock_path)
        old=stock+b'\xff'*i.TAIL_SIZE
        dock=Dock(prefix,old)
        assert i.capture(dock,folder)==i.load_tail(folder) and dock.writes==0
        for source,target in ((old,custom),(custom,old)):
            count=dock.writes;i.preflight(dock,prefix,source);i.program(dock,prefix,target)
            assert dock.writes-count==345
            dock.writing=False;dock.pointer=0;i.verify(dock,prefix,target)
        assert bytes(dock.flash)==prefix+old
        for addr in (0x403f,0x4100,0x5000,0xa040,0xa5ff):
            dock.flash[addr]^=1;count=dock.writes;reject(lambda:i.preflight(dock,prefix,old));assert dock.writes==count;dock.flash[addr]^=1
        dock.flash[0xa040]=0;reject(lambda:i.capture(dock,folder));assert dock.writes==690
        # Interrupted application: full recovery still requires matching protected prefix.
        i.preflight(dock,prefix,custom,True);i.program(dock,prefix,old);dock.writing=False;dock.pointer=0;i.verify(dock,prefix,old)
        assert bytes(dock.flash)==prefix+old
    print('PASS read-only backup, 345 packet installation, 345 packet rollback, 5 mismatch refusals, interrupted image recovery')
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
