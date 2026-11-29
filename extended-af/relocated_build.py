"""Relocate the pinned Extended AF v1 code, preserve the owner's other flash."""
from hashlib import sha256
import struct
from build import PAYLOAD
BASE=0x5000
OLD_END=0xa040
EXT=0xf900
ROW_END=0xff00
READ_END=0x14000
STOCK_SHA='b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e'
EXTRA_SHA='e0a8459137d901712a65ac0a3fc091a4c87741b16cc6629fc8b1f3d106dbddbf'
APP_SHA='2292f30d0b03c65672862dfa464e35de6986a60eabd3e573df6a113669ecb0ca'
EXPECTED='277ccf817d2723ab5a33846bda6445bef14d23d6918b541691de1fcad1a990a6'
PAYLOAD_SHA='d585500871dab0125f52a9b2d420b02b6c24facaf1fe171d5cc674b041ca97f4'
HOOKS={0x8930:0xf901,0x8a08:0xf9d9,0x8a48:0xf9e5,0x5c74:0xfb01}
# External BL instructions independently relinked by LLD at 0xf900.
CALLS={0x8:('fef766fe','f9f706fa'),0x4e:('fef701fd','f9f7a1f8'),0xa8:('fef7d4fc','f9f774f8'),0x154:('fef77efc','f9f71ef8'),0x29c:('fef7dafb','f8f77aff'),0x2d6:('fbf78dfc','f6f72df8'),0x340:('fef756fc','f8f7f6ff'),0x384:('fef766fb','f8f706ff'),0x506:('fef7d3fa','f8f773fe'),0x50c:('fef720fb','f8f7c0fe'),0x518:('fef79cfa','f8f73cfe'),0x540:('fef7defa','f8f77efe'),0x546:('fef72bfb','f8f7cbfe')}
def sha(b):return sha256(b).hexdigest()
def bl_target(b,pc):
    a,z=struct.unpack('<HH',b)
    if a&0xf800!=0xf000 or z&0xd000!=0xd000:raise ValueError('not Thumb BL')
    s=(a>>10)&1;j1=(z>>13)&1;j2=(z>>11)&1
    d=(s<<24)|((1^(j1^s))<<23)|((1^(j2^s))<<22)|((a&1023)<<12)|((z&2047)<<1)
    if s:d-=1<<25
    return pc+4+d

def payload():
    b=bytearray(PAYLOAD)
    for off,(old,new) in CALLS.items():
        old,new=bytes.fromhex(old),bytes.fromhex(new)
        if b[off:off+4]!=old or bl_target(old,0xa040+off)!=bl_target(new,EXT+off):raise ValueError('call relocation mismatch')
        b[off:off+4]=new
    if len(b)!=1396 or sha(b)!=PAYLOAD_SHA:raise ValueError('relocated payload mismatch')
    return bytes(b)

def build(stock_app,extra):
    if len(stock_app)!=OLD_END-BASE or sha(stock_app[:20500])!=STOCK_SHA or sha(stock_app)!=APP_SHA:raise ValueError('stock application differs')
    if len(extra)!=READ_END-OLD_END or sha(extra)!=EXTRA_SHA:raise ValueError('extra-flash backup differs from verified user readback')
    if extra[EXT-OLD_END:]!=b'\xff'*(READ_END-EXT):raise ValueError('extension not erased')
    original=stock_app+extra;out=bytearray(original)
    for addr,dest in HOOKS.items():
        off=addr-BASE;out[off:off+8]=struct.pack('<HHI',0x4b00,0x4718,dest)
    p=payload();out[EXT-BASE:EXT-BASE+len(p)]=p
    if sum(a!=b for a,b in zip(out[:OLD_END-BASE],stock_app))!=29:raise ValueError('unexpected hook changes')
    if out[OLD_END-BASE:EXT-BASE]!=extra[:EXT-OLD_END] or out[EXT-BASE+len(p):]!=original[EXT-BASE+len(p):]:raise ValueError('factory flash altered outside intended changes')
    if sha(out)!=EXPECTED:raise ValueError('unexpected complete candidate hash')
    return bytes(out)
