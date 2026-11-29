"""Endpoint-focused trace: 23 retained RX records, one persistent snapshot."""
import struct
import persistent as old
SERVICE=0xfad0
PAYLOAD=bytes.fromhex(
"f8b504af26484188264bda68264d002a01d0a847f8bd0229fbd3244a9142f8d0234a9142f5d0596849015e181968b183204a1188f18301683162416871628068b0621d490868b0850889f0851b480088308634461c34d078a07600f0aff8e076a847154d286870862889b0861148c078207700f0a3f80b496077e87c002802d1687c002801d0012008610868401c08604868401c172800d100204860f8bdc0468809002004100020e555000001700000015100002e08002054070020c20a0020f8b504af31488047314c2069002800d0f8bd60690028fbd060680028f8d02d49c87c0028f4d1487c0028f1d108680d893321c9018d4202d0010a1929e8d3264909780029e4d00121216124490a6924498a42ddd1612212068b685b039342d7d1098c0906d4d53f218e0200221e491d4b9a4206d893195b189259521c1a46f6d0c6e7a06100f03af8134909780902081829044018e061154820600020144a16492346032805d0c02806d01d6855404d432a461b1d401cf4e7e2600a48431c0d4d064831462246a847f8bdc046755c0000001000205407002031080020fc0b002000400041ff0200000404ffff545a4d34c59d1c8151680000930100010848017803220a40c178c907490f8918007ac007000f081803490978c907c90e40187047640700202c080020")
PAYLOAD_SHA="3ffdb5cfa668ba496e104afe763d4a4fd129f90453d593161b410157ad764582"
def build(base):
    if old.digest(PAYLOAD)!=PAYLOAD_SHA or len(PAYLOAD)!=488:
        raise ValueError("unexpected failure payload")
    out=bytearray(old.build(base))
    struct.pack_into("<I",out,0x8904-old.APP,SERVICE|1)
    out[old.START-old.APP:old.LOG-old.APP]=PAYLOAD.ljust(old.LOG-old.START,b"\xff")
    return bytes(out)
def decode(raw):
    if len(raw)!=old.SIZE:raise ValueError("wrong capture extent")
    if raw==b"\xff"*old.SIZE:return {"status":"erased"}
    if raw[:4]!=b"TZM4" or struct.unpack_from("<I",raw,12)[0]!=old.checksum(raw):
        raise ValueError("invalid or incomplete failure capture")
    # Same verified ring record format as original, distinct on-flash magic.
    normalized=bytearray(raw)
    normalized[:4]=b"TZM2"
    struct.pack_into("<I",normalized,12,old.checksum(normalized))
    rows=old.decode(normalized)
    pos,flags=struct.unpack_from("<II",raw,24)
    return dict(status="valid",position=pos,target=flags>>16,mode=(flags>>8)&255,state=flags&255,records=rows)
