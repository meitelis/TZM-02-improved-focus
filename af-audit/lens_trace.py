"""Read-only RX instruction trace against GNU binutils 2.45, using owner-supplied specimens."""
import argparse
import ctypes as ct
from pathlib import Path
import struct
from compare_nikkor_50f14 import BASE,decode

class Operand(ct.Structure):
    _fields_=[(name,ct.c_int) for name in ("kind","reg","value","size")]

class Instruction(ct.Structure):
    _fields_=[("id",ct.c_int),("length",ct.c_int),("prefix",ct.c_int),("syntax",ct.c_char_p),
              ("size",ct.c_int),("op",Operand*3),("flags",ct.c_char*3)]

def trace(lib,ftz,lens):
    fn=ct.CDLL(str(lib.resolve())).rx_decode_opcode
    reader=ct.CFUNCTYPE(ct.c_int,ct.c_void_p)
    fn.argtypes=[ct.c_ulong,ct.POINTER(Instruction),reader,ct.c_void_p]
    def instruction(data,o):
        it=iter(data[o:o+20])
        get=reader(lambda _:next(it,0))
        r=Instruction()
        fn(BASE+o,ct.byref(r),get,None)
        assert r.id and 0<r.length<=20
        return r
    def sequence(data,start,count):
        o=start
        for _ in range(count):
            i=instruction(data,o)
            print(hex(BASE+o),i.syntax.decode(),[(a.kind,a.reg,hex(a.value&0xffffffff)) for a in i.op if a.kind])
            o+=i.length
        return o
    f=decode(ftz,3328,"b0ba264d1a5c3ce2db7333047beb17c4c1b3e8e55c0a80cf9119923bc3e288ce")
    l=decode(lens,3456,"9b033eca9602a4958fd21a441dcefb74ca0628a8438337474244a167f57cbfb8")
    for name,data,target in (("FTZ",f,0xfdc7),("50mm",l,0x31f14)):
        print(name)
        assert sequence(data,0x10,4)==0x1d
        call=instruction(data,0x1d)
        assert call.syntax.startswith(b"bsr.a") and call.op[0].value&0xffffffff==BASE+target
        sequence(data,target,14)
    length=next(i for i,(x,y) in enumerate(zip(f[0xfdc7:],l[0x31f14:])) if x!=y)
    assert length==254
    for offset in (0xe0f4,0xe174):
        product,brand=struct.unpack_from("<II",l,offset)
        assert l[product-BASE:].startswith(b"NIKKOR Z 50mm f/1.4\0") and l[brand-BASE:].startswith(b"NIKON")
    print("PASS shared startup call, 254 identical bytes from its target, and two native identity pointer pairs")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("decoder","ftz","lens"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    trace(a.decoder,a.ftz.read_bytes(),a.lens.read_bytes())
