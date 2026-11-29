"""Mock bootloader with synthetic extra flash or actual owner's readback, no USB."""
import contextlib,io,sys,struct
from pathlib import Path
import install_relocated as i
import relocated_build as b
import stock_restore_v2 as r
class Dock:
    def __init__(self,prefix,app):
        self.flash=bytearray(prefix+app);self.writing=False;self.pointer=0;self.writes=0
    def write(self,ep,p,timeout):
        assert ep==1 and len(p)==64
        if self.writing:
            assert r.APP<=self.pointer<=b.ROW_END-r.PAGE
            self.flash[self.pointer:self.pointer+64]=p;self.pointer+=64;self.writes+=1;self.reply=p
        elif p[:6]==r.MAGIC+b'\x03\x03':
            self.pointer=struct.unpack_from('<I',p,6)[0];off=self.pointer&0x07ffffff
            self.reply=bytes(self.flash[0x403e:0x4040])+bytes(62) if self.pointer==0x200005b0 else bytes(self.flash[off:off+64])
        elif p[:6]==r.MAGIC+b'\x01\x01':
            assert self.pointer==0
            self.flash[0x4000:0x4040]=p[6:]+bytes(4)+bytes(self.flash[0x403e:0x4040]);self.pointer=r.APP;self.writing=True;self.writes+=1;self.reply=p
        else:raise AssertionError('unexpected packet')
        return 64
    def read(self,ep,n,timeout):
        assert (ep,n)==(0x81,64);return self.reply

def reject(fn):
    try:fn()
    except ValueError:return
    raise AssertionError('expected rejection')

def main(stock_path,backup,extra_path=None):
    prefix,stock=r.inputs(backup,stock_path)
    if extra_path is None:
        extra=(bytes(1088)+stock[0x3c0:]).ljust(b.EXT-r.END,b'\0')+b'\xff'*(b.READ_END-b.EXT)
        assert len(extra)==b.READ_END-r.END
        assert b.sha(extra)==b.EXTRA_SHA, 'reconstructed backup must match actual device hash'
    else:extra=extra_path.read_bytes()
    reject(lambda:b.build(stock,extra[:-1]+bytes([extra[-1]^1])))
    candidate=b.build(stock,extra);original=stock+extra
    assert candidate[r.END-r.APP:b.EXT-r.APP]==extra[:b.EXT-r.END]
    assert candidate[b.EXT-r.APP:b.EXT-r.APP+1396]==b.payload()
    assert candidate[b.EXT-r.APP+1396:]==original[b.EXT-r.APP+1396:]
    assert b.sha(candidate)!=b.sha(original)
    d=Dock(prefix,original)
    with contextlib.redirect_stdout(io.StringIO()):
        for source,target in ((original,candidate),(candidate,original)):
            n=d.writes;i.preflight(d,prefix,source,original);assert d.writes==n
            i.program(d,prefix,target);assert d.writes-n==701
            d.writing=False;d.pointer=0;i.verify(d,prefix,target)
        assert bytes(d.flash)==prefix+original
        for addr in (0x403f,0x4100,0x5000,0xa040,0xa480,0xf900,0xfeff,0xff00,0x13fff):
            d.flash[addr]^=1;n=d.writes;reject(lambda:i.preflight(d,prefix,original,original));assert n==d.writes;d.flash[addr]^=1
        d.flash[0xff00]^=1;reject(lambda:i.preflight(d,prefix,candidate,original,True));d.flash[0xff00]^=1
        d.flash[0xa480]^=1;i.preflight(d,prefix,candidate,original,True);i.program(d,prefix,original);d.writing=False;d.pointer=0;i.verify(d,prefix,original)
        assert bytes(d.flash)==prefix+original
    print('PASS 701-packet install and rollback, all original bytes preserved outside hooks/payload; nine mismatch refusals; interrupted recovery; guard beyond write range')
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]) if len(sys.argv)>3 else None)
