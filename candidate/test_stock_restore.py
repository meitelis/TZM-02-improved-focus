"""Mock tests for the stock-only rehearsal; does not use USB hardware."""
import struct
from pathlib import Path
from stock_restore import APP, END, PAGE, MAGIC, preflight, packets, program_stock, read_range

class Boot:
    def __init__(self,prefix,app):
        self.flash=bytearray(prefix+app);self.state=0;self.pointer=0;self.pending=None;self.writes=0
    def write(self,ep,packet,timeout):
        assert ep==1 and len(packet)==PAGE
        if self.state==2:
            assert APP<=self.pointer<=END-PAGE
            self.flash[self.pointer:self.pointer+PAGE]=packet
            self.pointer+=PAGE;self.writes+=1;self.pending=packet
        elif packet[:6]==MAGIC+b'\x03\x03':
            self.pointer=struct.unpack_from('<I',packet,6)[0]
            if self.pointer==0x200005B0:
                self.pending=b'\x44\0'+bytes(62)
            else:
                offset=self.pointer & 0x07ffffff
                self.pending=bytes(self.flash[offset:offset+PAGE])
        elif packet[:6]==MAGIC+b'\x01\x01':
            self.flash[0x4000:0x4040]=packet[6:]+struct.pack('<I',self.pointer)+b'\x44\0'
            self.state=2;self.pointer=APP;self.pending=packet;self.writes+=1
        else: raise AssertionError('unexpected packet')
        return PAGE
    def read(self,ep,n,timeout):
        assert ep==0x81 and n==PAGE
        return self.pending


def tests():
    prefix=bytearray(b'\xff'*APP);prefix[0x4000:0x4040]=b'\x01\x03\0'+bytes(59)+b'\x44\0'
    prefix=bytes(prefix);app=bytes((i%251 for i in range(END-APP)))
    dev=Boot(prefix,app)
    preflight(dev,prefix,app);assert dev.writes==0 and dev.pointer==0
    plan=list(packets(prefix,app));assert len(plan)==322 and all(len(p)==64 for p in plan)
    program_stock(dev,prefix,app);assert dev.writes==322 and dev.pointer==END
    assert bytes(dev.flash)==prefix+app
    dev.state=0;assert read_range(dev,0,END)==prefix+app
    dev=Boot(prefix,app);bad=bytearray(prefix);bad[0x403e]=0x55;dev.flash[:APP]=bad
    try:preflight(dev,bytes(bad),app)
    except ValueError:pass
    else:raise AssertionError('wrong overread accepted')
    assert dev.writes==0
    dev=Boot(prefix,app);dev.flash[APP]^=1
    try:preflight(dev,prefix,app)
    except ValueError:pass
    else:raise AssertionError('changed flash accepted')
    assert dev.writes==0
    class BadEcho(Boot):
        def read(self,ep,n,timeout):
            data=super().read(ep,n,timeout)
            return bytes([data[0]^1])+data[1:] if self.state==2 else data
    dev=BadEcho(prefix,app);preflight(dev,prefix,app)
    try:program_stock(dev,prefix,app)
    except OSError:pass
    else:raise AssertionError('bad echo accepted')
    assert dev.writes==1  # no retry or further report
    print('PASS: 322-packet stock round-trip, zero-write preflight and fail-closed mismatch tests (mock)')

if __name__=='__main__':tests()
