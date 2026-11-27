"""Offline installer checks using a modeled bootloader, no USB device."""
import struct
import tempfile
import sys
from pathlib import Path
import stock_restore_v2 as r
import install_stock_endpoint as i
import stock_endpoint_hid as hid

class Dock:
    def __init__(self, prefix, app):
        self.flash = bytearray(prefix + app)
        self.writing = False
        self.pointer = 0
        self.writes = 0
    def write(self, ep, packet, timeout):
        assert ep == 1 and len(packet) == 64
        if self.writing:
            assert r.APP <= self.pointer <= r.END-r.PAGE
            self.flash[self.pointer:self.pointer+64] = packet
            self.pointer += 64
            self.writes += 1
            self.reply = packet
        elif packet[:6] == r.MAGIC + b'\x03\x03':
            self.pointer = struct.unpack_from('<I', packet, 6)[0]
            off = self.pointer & 0x07ffffff
            self.reply = bytes(64) if self.pointer == 0x200005b0 else bytes(self.flash[off:off+64])
        elif packet[:6] == r.MAGIC + b'\x01\x01':
            assert self.pointer == 0
            self.flash[0x4000:0x4040] = packet[6:] + bytes(6)
            self.pointer = r.APP
            self.writing = True
            self.writes += 1
            self.reply = packet
        else:
            raise AssertionError('unexpected packet')
        return 64
    def read(self, ep, n, timeout):
        assert ep == 0x81 and n == 64
        return self.reply

def rejects(fn):
    try: fn()
    except ValueError: return
    raise AssertionError('expected rejection')

def main(stock_path):
    stock=stock_path.read_bytes()
    prefix=bytearray(b'\xff'*r.APP);prefix[0x4000:0x4040]=b'\x01\x03\0'+bytes(61);prefix=bytes(prefix)
    app=stock+b'\x9d'*(r.END-r.APP-len(stock))
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        for name,data in [('boot-config.bin',prefix),('application.bin',app),('calibration.bin',prefix[0x4100:0x4140]),('flash-prefix.bin',prefix+app)]:
            (root/name).write_bytes(data)
        pre,original,candidate=i.images(root,stock_path)
        assert pre==prefix and original==app
        assert [j for j,(a,b) in enumerate(zip(original,candidate)) if a!=b]==[0x4b0,0x4b1]
        for source,target in ((original,candidate),(candidate,original)):
            dev=Dock(pre,source);r.preflight(dev,pre,source);assert dev.writes==0
            r.program_stock(dev,pre,target);assert dev.writes==322
            dev.writing=False;i.verify(dev,pre,target)
            dev.flash[r.APP]^=1;rejects(lambda:i.verify(dev,pre,target))
        dev=Dock(pre,candidate);rejects(lambda:r.preflight(dev,pre,original));assert dev.writes==0
        dev=Dock(pre,original);dev.flash[0x4100]^=1;rejects(lambda:r.preflight(dev,pre,original));assert dev.writes==0
        dev=Dock(pre,original);dev.flash[0x403f]^=1;rejects(lambda:r.preflight(dev,pre,original));assert dev.writes==0
    for n in range(256):
        report=bytes([n])*64;assert hid.unframe(hid.frame(report))==report
    for bad in (bytes(64),bytes(66),b'\x01'+bytes(64)):
        try:hid.unframe(bad)
        except OSError:pass
        else:raise AssertionError('bad HID report accepted')
    print('PASS: exact two-byte patch, modeled installation and rollback, protected mismatch rejection, report framing')

if __name__=='__main__':main(Path(sys.argv[1]))
