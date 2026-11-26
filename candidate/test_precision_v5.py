"""Tiny interpreter for the new leaf routine's actual Thumb instructions."""
import sys
from pathlib import Path
from precision_v5 import patch
BASE=0x8998-0x5000

def signed(x):
    return x if x<0x80000000 else x-0x100000000

def execute(code,error,direction):
    r=[error&0xffffffff,0,0,0,0,0,0,0]; pc=0; a=b=0
    for _ in range(40):
        h=int.from_bytes(code[pc:pc+2],'little'); nxt=pc+2
        op=h&0xf800; d=(h>>8)&7; imm=h&255
        if op==0x4800:
            i=((pc+4)&~3)+imm*4;r[d]=int.from_bytes(code[i:i+4],'little')
        elif op==0x2000:r[d]=imm
        elif op==0x2800:a,b=r[d],imm
        elif op==0x3000:r[d]=(r[d]+imm)&0xffffffff
        elif op==0x3800:r[d]=(r[d]-imm)&0xffffffff
        elif h&0xfe00==0x5c00:
            assert r[(h>>3)&7]+r[(h>>6)&7]==0x20000764;r[h&7]=direction
        elif h&0xffc0==0x4280:a,b=r[h&7],r[(h>>3)&7]
        elif h&0xffc0==0x4240:r[h&7]=(-r[(h>>3)&7])&0xffffffff
        elif h&0xff00==0x4600:r[h&7]=r[(h>>3)&15]
        elif op in (0x0000,0x0800):
            v=r[(h>>3)&7];n=(h>>6)&31;r[h&7]=((v<<n)&0xffffffff) if op==0 else v>>n
        elif h&0xfe00==0x1a00:r[h&7]=(r[(h>>3)&7]-r[(h>>6)&7])&0xffffffff
        elif h&0xf000==0xd000:
            cond=(h>>8)&15; take={0:a==b,2:a>=b,8:a>b,9:a<=b,10:signed(a)>=signed(b)}[cond]
            if take:nxt=pc+4+2*(imm if imm<128 else imm-256)
        elif op==0xe000:
            v=h&2047;nxt=pc+4+2*(v if v<1024 else v-2048)
        elif h==0x4770:return signed(r[0])
        else:raise AssertionError((hex(pc),hex(h)))
        pc=nxt
    raise AssertionError('instruction limit')

def expected(e,d):
    if d not in (1,2) or not e:return 0
    n=abs(e)
    v=max(2,n//4) if n<=100 else 25+(n-100)//16 if n<=400 else min(140,43+(n-400)//4)
    return v if e>0 else -v

def tests(image):
    code=image[BASE:BASE+80]
    for d in (0,1,2,3):
        for e in range(-32768,32768):
            actual=execute(code,e,d);assert actual==expected(e,d),(e,d,actual)
            if d in (1,2) and abs(e)>4:
                n=abs(e);stock=200 if n>600 else 100 if n>400 else 50 if n>100 else n//2
                assert abs(actual)<=stock
    for e in range(1,32767):assert expected(e,1)<=expected(e+1,1)
    print('PASS: 262144 actual Thumb speed-map cases; symmetric, monotone, bounded; no speed increase outside v4 deadband')
if __name__=='__main__':tests(patch(Path(sys.argv[1]).read_bytes()))
