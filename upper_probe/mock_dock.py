import struct
import dock
from build_probe import CAPACITY

class Dock:
    def __init__(self,data):
        self.flash=bytearray(data);self.writing=False;self.pointer=0;self.writes=0
    def write(self,ep,packet,timeout):
        assert ep==1 and len(packet)==64
        if self.writing:
            assert dock.APP<=self.pointer<dock.ROW_END
            self.flash[self.pointer:self.pointer+64]=packet
            self.pointer+=64;self.writes+=1;self.reply=packet
        elif packet[:6]==dock.MAGIC+b"\x03\x03":
            self.pointer=struct.unpack_from("<I",packet,6)[0]
            a=self.pointer
            if a==0x200005b0:self.reply=bytes(self.flash[0x403e:0x4040])+bytes(62)
            elif a==0x41004000:
                b=bytearray(64);struct.pack_into("<I",b,8,0x30800);struct.pack_into("<H",b,0x20,0xffff);self.reply=bytes(b)
            elif a==0x00804000:self.reply=bytes.fromhex("ffc7e0d85dfcffff")+bytes(56)
            else:
                off=a-0x08000000 if a>=0x08000000 else a
                assert 0<=off<=CAPACITY-64
                self.reply=bytes(self.flash[off:off+64])
        elif packet[:6]==dock.MAGIC+b"\x01\x01":
            assert self.pointer==0
            self.flash[0x4000:0x4040]=packet[6:]+bytes(4)+bytes(self.flash[0x403e:0x4040])
            self.pointer=dock.APP;self.writing=True;self.writes+=1;self.reply=packet
        else:raise AssertionError("unexpected opcode")
        return 64
    def read(self,ep,n,timeout):assert (ep,n)==(0x81,64);return self.reply
