"""Protocol mock; never connects to hardware."""
import struct
from stock_restore_v2 import APP, END, PAGE, MAGIC, preflight, program_stock, read_range
class Boot:
    def __init__(self,prefix,app):
        self.flash=bytearray(prefix+app);self.state=0;self.pointer=0;self.pending=None;self.writes=0
    def write(self,ep,packet,timeout):
        assert ep==1 and len(packet)==PAGE
        if self.state==2:
            assert APP<=self.pointer<=END-PAGE
            self.flash[self.pointer:self.pointer+PAGE]=packet;self.pointer+=PAGE;self.writes+=1;self.pending=packet
        elif packet[:6]==MAGIC+b'\x03\x03':
            self.pointer=struct.unpack_from('<I',packet,6)[0]
            self.pending=b'\x44\0'+bytes(62) if self.pointer==0x200005B0 else bytes(self.flash[(self.pointer&0x07ffffff):(self.pointer&0x07ffffff)+PAGE])
        elif packet[:6]==MAGIC+b'\x01\x01':
            self.flash[0x4000:0x4040]=packet[6:]+struct.pack('<I',self.pointer)+b'\x44\0'
            self.state=2;self.pointer=APP;self.pending=packet;self.writes+=1
        else:raise AssertionError('unexpected packet')
        return PAGE
    def read(self,ep,n,timeout):
        assert ep==0x81 and n==PAGE;return self.pending

def rejects(f):
    try:f()
    except ValueError:return
    raise AssertionError('unexpected acceptance')

def tests():
    p=bytearray(b'\xff'*APP);p[0x4000:0x4040]=b'\x01\x03\0'+bytes(59)+b'\x44\0';p=bytes(p)
    app=bytes(i%251 for i in range(END-APP));corrupt=bytes([0xff])*(END-APP)
    dev=Boot(p,corrupt)
    rejects(lambda:preflight(dev,p,app));assert dev.writes==0
    preflight(dev,p,app,True);assert dev.writes==0
    program_stock(dev,p,app);assert dev.writes==322;dev.state=0;assert read_range(dev,0,END)==p+app
    for off in (0x100,0x4000,0x403f,0x4100):
        dev=Boot(p,corrupt);dev.flash[off]^=1;rejects(lambda:preflight(dev,p,app,True));assert dev.writes==0
    dev=Boot(p,app);preflight(dev,p,app);assert dev.writes==0
    print('PASS: recovery opt-in, corrupted application stock rollback, protected-region refusal, stock read-only preflight (mock)')
if __name__=='__main__':tests()
