"""Two-stage diagnostic. 64-byte first-write marker and independent 512-byte trace."""
import struct
import persistent as old
import persistent_endpoint as endpoint
SERVICE=0xfac0
PAYLOAD=bytes.fromhex(
"f8b504af23484188234b244a91423fd0234ad16889073bd45168490156181168b183204a1188f18301683162416871628068b0621c4c2068b0852089f0851b480088308635461c35d078a87600f060f8e87611488047206870862089b0861148c078287700f054f80d496877e07c002802d1607c002801d0012008610868401c08604868401c0f2800d100204860f8bd9847f8bd88090020e555000001510000041000202e08002054070020c20a002080b500af13488047134801460c390968002903d011498a78002a00d080bd09780029fbd101688907f8d40168002909d041680029f2d0032101603f2080020121490204e0012101607f204002402100f01df880bd755c000010100020650700200848017803220a40c178c907490f8918007ac007000f081803490978c907c90e40187047640700202c080020f8b504af0c461f4909691f4b994210d1612109069a6852038a420ad1198c090607d50022a24205d28158491c121d0029f8d0f8bd0090154d2868154eb061fff7c9ff1449097809020818298909044018f06111483060a0080021104d3246884209d0032904d033686b400d4d6b431d46361d491cf3e7d5600a4e024800992346b047f8bdfc0b002000400041540700200010002031080020545a4d33c59d1c819301000151680000")
PAYLOAD_SHA="1870bb8f56f1aca1f9fe7d3c8bedbc70ca0d1daa96a5a2d270bbd2bbd3423f40"
CAP=15
LOG=old.LOG
MARK=0xfe00
SIZE=512
BASE=old.BASE

def build(base):
    if old.digest(PAYLOAD)!=PAYLOAD_SHA or len(PAYLOAD)!=484:
        raise ValueError("unexpected marker payload")
    out=bytearray(old.build(base))
    struct.pack_into("<I",out,0x8904-old.APP,SERVICE|1)
    out[old.START-old.APP:LOG-old.APP]=PAYLOAD.ljust(LOG-old.START,b"\xff")
    return bytes(out)

def checksum(blob):
    h=2166136261
    for i,w in enumerate(struct.unpack("<%dI"%(len(blob)//4),blob)):
        if i!=3:h=((h^w)*16777619)&0xffffffff
    return h

def section(blob,stage):
    if blob==b"\xff"*len(blob):return dict(status="erased")
    if len(blob) not in (64,512):raise ValueError("invalid section length")
    magic,count,head,h,attempted,moves,pos,flags=struct.unpack_from("<4s7I",blob)
    if magic!=b"TZM3" or h!=checksum(blob) or attempted!=stage or not count or head!=count%CAP or moves not in (0,1):
        return dict(status="invalid",raw=blob.hex())
    out=dict(status="valid",count=count,movement_seen=bool(moves),position=pos,target=flags>>16,mode=(flags>>8)&255,state=flags&255)
    if stage==3:
        if not moves:return dict(status="invalid",raw=blob.hex())
        rows=[]
        for n in range(max(0,count-CAP),count):
            off=32+32*(n%CAP)
            seq,phase,raw,pos,target,ref,after_pos,after_target,mode,flags,after_mode,after_flags,reserved=struct.unpack_from("<HH12s5H4BH",blob,off)
            if seq!=n%65536 or phase>=2000 or reserved:return dict(status="invalid",raw=blob.hex())
            rows.append(dict(sequence=n,timer_phase=phase,rx_prefix=raw.hex(),opcode=f"0x{int.from_bytes(raw[2:4],'little'):04x}",selector=raw[4],before_position=pos,before_target=target,fallback_reference=ref,after_position=after_pos,after_target=after_target,before_mode=mode,after_mode=after_mode,before_flags=flags,after_flags=after_flags))
        out["records"]=rows
    return out

def decode(blob):
    if len(blob)!=768:raise ValueError("wrong capture extent")
    return dict(marker=section(blob[512:576],1),trace=section(blob[:512],3))
