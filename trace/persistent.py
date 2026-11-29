"""Stock Plus V2 diagnostic image builder and read-only capture decoder."""
import hashlib
import struct
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"wide-audit"))
import install_stock_plus_v2 as v2

APP=0x5000
START=0xfa10
LOG=0xfc00
END=0xff00
SIZE=END-LOG
CAP=23
BASE=0x20001000
PATCHES={0x5da8:(0x55e5,START|1),0x8904:(0x5c75,0xfacc|1),0x61a8:(0x20000e24,BASE+SIZE)}
PAYLOAD=bytes.fromhex(
"f8b504af264a5688264b2748864203d02649c868002801d09847f8bd486840010d180868a88322490888e88310682862506868629068a8621e4a1068a8851089e8851d48008828862c461c34c878a07600f0b4f8e076134880471649086868860889a8861248c078207700f0a7f80f4960770c2e02d10120086107e001208643082e03d1064840780628f4d00868401c08604868401c172800d100204860f8bd88090020e555000001510000041000202e08002054070020c20a0020f8b504af32488047324c2069002800d0f8bd60690028fbd02f4800780028f7d12e4881780029f3d100780028f0d101200090206107200204294801680a4003231b049a42e4d189b2009a1203914203d0009ad2029142dbd1009ad202914201d0082100e08021008b0142d1d0009843023f20850200211b481a46ff32914206d84a1912184959491c1146f5d0c0e716482060002015492646032806d0c02807d032684a4015494a431146361d401cf3e7e160fd2001020e480e4a0f4eb0470028a6d1009803020a4829462246b047f8bd755c0000001000202c08002065070020084000410404ffff545a4d32c59d1c81fc0b00200011002051680000930100010848017803220a40c178c907490f8918007ac007000f081803490978c907c90e40187047640700202c080020")
PAYLOAD_SHA="65c4a18f111860f6993afa5d32ad3376205819ba86151e8a30694aa90c2b1181"
V2_SHA="fd208b8e0cba86947c7440a6e259d69a4cc243649b40b5009429a582c492eeb0"
def digest(b):
    return hashlib.sha256(b).hexdigest()

def build(original):
    if digest(original)!=V2_SHA or digest(PAYLOAD)!=PAYLOAD_SHA:
        raise ValueError("unrecognized V2 image or trace payload")
    if len(PAYLOAD)!=488 or START+len(PAYLOAD)>LOG:
        raise ValueError("payload overlaps trace area")
    if original[START-APP:END-APP]!=b"\xff"*(END-START):
        raise ValueError("code or trace area not erased")
    out=bytearray(original)
    for address,(old,new) in PATCHES.items():
        off=address-APP
        if struct.unpack_from("<I",original,off)[0]!=old:
            raise ValueError(f"unexpected literal at {address:#x}")
        struct.pack_into("<I",out,off,new)
    out[START-APP:START-APP+len(PAYLOAD)]=PAYLOAD
    return bytes(out)

def matches(live,candidate):
    return (len(live)==len(candidate) and live[:LOG-APP]==candidate[:LOG-APP]
            and live[END-APP:]==candidate[END-APP:])

def checksum(blob):
    h=2166136261
    for i,w in enumerate(struct.unpack("<192I",blob)):
        if i!=3: h=((h^w)*16777619)&0xffffffff
    return h

def decode(blob):
    if len(blob)!=SIZE: raise ValueError("wrong capture size")
    if blob==b"\xff"*SIZE: raise ValueError("no persisted capture")
    magic,count,head,hash_,attempted,moves=struct.unpack_from("<4s5I",blob)
    if magic!=b"TZM2" or hash_!=checksum(blob) or attempted!=1 or moves!=1:
        raise ValueError("incomplete or corrupt capture")
    if not count or head>=CAP or head!=count%CAP:
        raise ValueError("invalid ring metadata")
    rows=[]
    for n in range(max(0,count-CAP),count):
        off=32+32*(n%CAP)
        seq,phase,raw,pos,target,ref,after_pos,after_target,mode,flags,after_mode,after_flags,reserved=struct.unpack_from("<HH12s5H4BH",blob,off)
        if seq!=n%65536 or phase>=2000 or reserved:
            raise ValueError("invalid record sequence or fields")
        rows.append(dict(sequence=n,timer_phase=phase,rx_prefix=raw.hex(),
                         opcode=f"0x{int.from_bytes(raw[2:4],'little'):04x}",selector=raw[4],
                         before_position=pos,before_target=target,fallback_reference=ref,
                         after_position=after_pos,after_target=after_target,
                         before_mode=mode,after_mode=after_mode,before_flags=flags,after_flags=after_flags))
    return rows

def self_test():
    b=bytearray(SIZE)
    for n in range(50):
        struct.pack_into("<HH12s5H4BH",b,32+32*(n%CAP),n,n,bytes.fromhex("00000c0000200300"+"00"*4),800,1200,0,800,1200,16,16,16,21,0)
    struct.pack_into("<4s5I",b,0,b"TZM2",50,50%CAP,0,1,1)
    struct.pack_into("<I",b,12,checksum(b))
    rows=decode(b)
    assert len(rows)==23 and rows[0]["sequence"]==27 and rows[-1]["opcode"]=="0x000c"
    b[-1]^=1
    try: decode(b)
    except ValueError: pass
    else: raise AssertionError("corruption accepted")
    print("PASS ring wrap and integrity verification")

if __name__=="__main__":
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot",type=Path,nargs="?")
    p.add_argument("--self-test",action="store_true")
    a=p.parse_args()
    if a.self_test:self_test()
    elif a.snapshot:print(json.dumps(decode(a.snapshot.read_bytes()),indent=2))
    else:p.error("provide a snapshot or --self-test")
