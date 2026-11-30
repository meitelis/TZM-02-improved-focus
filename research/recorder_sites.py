"""Identify exact direct stage call sites for a diagnostic recorder.
No flash changes, and no inferred instruction locations from raw matches alone.
"""
import struct

BASE=0x5000

def bl_target(pc,h,k):
    if h&0xf800!=0xf000 or k&0xd000!=0xd000:return None
    s=(h>>10)&1;j1=(k>>13)&1;j2=(k>>11)&1
    n=s<<24|((~(j1^s)&1)<<23)|((~(j2^s)&1)<<22)|((h&1023)<<12)|((k&2047)<<1)
    if s:n-=1<<25
    return pc+4+n

def inspect(stock):
    for pc in range(BASE,0x9800,2):
        h,k=struct.unpack_from("<HH",stock,pc-BASE)
        if bl_target(pc,h,k)==0x5e88:
            print("RECORDER_STAGE_CALL",hex(pc),stock[pc-BASE:pc-BASE+4].hex(),
                  "context",stock[pc-BASE-8:pc-BASE+12].hex(),flush=True)
    for addr,n in ((0x5450,0x76),(0x5e88,0xac),(0x5cf8,0xc8),(0x88a0,0x60)):
        print("RECORDER_CODE",hex(addr),stock[addr-BASE:addr-BASE+n].hex(),flush=True)

    for addr in range(BASE,0x9800,4):
        if struct.unpack_from("<I",stock,addr-BASE)[0]!=0x5e89:continue
        refs=[]
        for pc in range(max(BASE,addr-1024),addr,2):
            h=struct.unpack_from("<H",stock,pc-BASE)[0]
            if h&0xf800==0x4800 and ((pc+4)&~3)+(h&255)*4==addr:
                refs.append((hex(pc),stock[pc-BASE:pc-BASE+12].hex()))
        print("RECORDER_STAGE_LITERAL",hex(addr),refs,flush=True)
