"""Full physical extent mock dock. No real device, no upper USB programming."""
import contextlib,io,json,struct,sys,types
from pathlib import Path
from unittest.mock import patch
import install_probe as p
from build_probe import ROW,CAPACITY,PATTERN,base_images
import dock
backup,stock,dump=(Path(x).resolve() for x in sys.argv[1:])
prefix,images,original=p.load(backup,stock,dump.read_bytes())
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
def image(name,row=b"\xff"*256):
    return prefix+images[name]+row+original[ROW+256:]
usb=types.ModuleType("usb");usb.util=types.ModuleType("usb.util");usb.util.dispose_resources=lambda d:None
args=["install_probe.py","--backup",str(backup),"--stock",str(stock),"--dump",str(dump)]
for initial,action,answer,target,writes in (
    (original,[],"",original,0),
    (original,["--stage-write"],"NO",original,0),
    (original,["--stage-write"],"INSTALL UPPER ROW WRITE PROBE",image("write"),701),
    (image("write",PATTERN),["--stage-clear"],"INSTALL UPPER ROW CLEAR PROBE",image("clear",PATTERN),701),
    (image("write",bytes(256)),["--stage-clear"],"INSTALL UPPER ROW CLEAR PROBE",image("clear",bytes(256)),701),
    (image("clear"),["--restore"],"RESTORE ORIGINAL EARLY ARRIVAL",original,701),
    (image("write"),["--restore"],"RESTORE ORIGINAL EARLY ARRIVAL",original,701)):
    d=Dock(initial)
    def reconnect():d.writing=False;d.pointer=0;return d
    with patch.dict(sys.modules,{"usb":usb,"usb.util":usb.util}),patch.object(dock,"cold_dock",reconnect),patch.object(sys,"argv",args+action),patch("builtins.input",return_value=answer) as prompt,contextlib.redirect_stdout(io.StringIO()):
        p.main()
        assert bytes(d.flash)==target and d.writes==writes
        if not answer:prompt.assert_not_called()
for name,state,action in (("original","erased","clear"),("write","pattern","restore"),("clear","other","restore"),("write","erased","write")):
    try:p.transition(name,state,action)
    except ValueError:pass
    else:raise AssertionError("invalid transition accepted")
for off in (0x403e,0x5000,0xff00,ROW+256,0x1ffff):
    live=bytearray(original);live[off]^=1
    try:p.classify(bytes(live),prefix,images,original)
    except ValueError:pass
    else:raise AssertionError("unexpected outside-row byte accepted")
print("UPPER_PROBE_INSTALLER_PASS",flush=True)
