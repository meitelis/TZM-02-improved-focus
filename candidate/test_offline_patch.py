"""Execute the small Thumb instruction subset in both stock and patch regions.
This is not a full ARM emulator: the stock shutdown call is stubbed, and there
is no model of interrupts, timing, motor drive, or the camera protocol.
"""
import argparse
import random
from pathlib import Path
from offline_patch import BASE, ARRIVAL, SERVICE, patch

MASK = 0xffffffff
RAM = 0x20000740
REST = 0x5c7e
STOP = 0x8a94

def signed(x, bits):
    return x - (1 << bits) if x & (1 << (bits - 1)) else x

class Thumb:
    def __init__(self, image):
        self.image = image
        self.ram = bytearray(128)
        self.r = [0]*16
        self.n = self.z = self.c = self.v = False
        self.stops = 0

    def get(self, a, n):
        if RAM <= a and a+n <= RAM+len(self.ram):
            b = self.ram[a-RAM:a-RAM+n]
        elif BASE <= a and a+n <= BASE+len(self.image):
            b = self.image[a-BASE:a-BASE+n]
        else:
            raise AssertionError(f'unsupported read {a:#x}')
        return int.from_bytes(b, 'little')

    def put(self, a, n, v):
        assert RAM <= a and a+n <= RAM+len(self.ram)
        self.ram[a-RAM:a-RAM+n] = (v & ((1 << (n*8))-1)).to_bytes(n, 'little')

    def nz(self, v):
        v &= MASK
        self.n, self.z = bool(v & 0x80000000), v == 0
        return v

    def sub(self, x, y):
        v = self.nz(x-y)
        self.c = x >= y
        self.v = bool((x ^ y) & (x ^ v) & 0x80000000)
        return v

    def add(self, x, y):
        v = self.nz(x+y)
        self.c = x+y > MASK
        self.v = bool(~(x ^ y) & (x ^ v) & 0x80000000)
        return v

    def run(self, pc):
        r = self.r
        for _ in range(100):
            if pc == REST:
                return r[0]
            h = self.get(pc, 2)
            nxt = pc + 2
            if h == 0x4770:  # bx lr
                return r[0]
            elif h == 0x4798:  # blx r3: stub *only* the known shutdown
                assert r[3] == STOP+1
                self.stops += 1
                self.put(RAM+0x27, 1, 0)
                self.put(RAM+0x25, 1, 0)
                self.put(RAM+0x2c, 1, 1)
                r[0], r[1], r[2], r[3] = 0, 0, 1, RAM
            elif h & 0xf800 == 0x4800:  # ldr literal
                r[(h >> 8)&7] = self.get(((pc+4)&~3)+4*(h&255), 4)
            elif h & 0xf800 == 0x2000:  # movs imm
                r[(h>>8)&7] = self.nz(h&255)
            elif h & 0xf800 == 0x2800:  # cmp imm
                self.sub(r[(h>>8)&7], h&255)
            elif h & 0xf800 == 0x3000:  # adds imm
                d=(h>>8)&7; r[d]=self.add(r[d],h&255)
            elif h & 0xf800 == 0x3800:  # subs imm
                d=(h>>8)&7; r[d]=self.sub(r[d],h&255)
            elif h & 0xfe00 == 0x1a00:  # subs reg
                r[h&7]=self.sub(r[(h>>3)&7],r[(h>>6)&7])
            elif h & 0xffc0 == 0x4280:  # cmp reg
                self.sub(r[h&7],r[(h>>3)&7])
            elif h & 0xf000 == 0x5000:  # register offset loads/stores
                op=(h>>9)&7; a=r[(h>>3)&7]+r[(h>>6)&7]; d=h&7
                if op==2: self.put(a,1,r[d])
                elif op==6: r[d]=self.get(a,1)
                elif op==7: r[d]=signed(self.get(a,2),16)&MASK
                else: raise AssertionError(f'unsupported register op {h:#x}')
            elif h & 0xf800 in (0x6800,0x7800,0x8800,0x8000):
                op=h&0xf800; n={0x6800:4,0x7800:1,0x8800:2,0x8000:2}[op]
                a=r[(h>>3)&7]+n*((h>>6)&31); d=h&7
                if op==0x8000: self.put(a,n,r[d])
                else: r[d]=self.get(a,n)
            elif h & 0xf000 == 0xd000:
                cond=(h>>8)&15
                take={0:self.z,1:not self.z,2:self.c,8:self.c and not self.z,
                      9:not self.c or self.z,11:self.n != self.v,
                      12:not self.z and self.n==self.v}[cond]
                if take: nxt=pc+4+2*signed(h&255,8)
            elif h & 0xf800 == 0xe000:
                nxt=pc+4+2*signed(h&2047,11)
            else:
                raise AssertionError(f'unsupported {h:#06x} at {pc:#x}')
            pc=nxt
        raise AssertionError('execution exceeded bounded instruction count')


def arrival(image, position, target, delta, direction=1, active=1, latch=0):
    m=Thumb(image)
    for off,n,value in [(0x14,4,position),(0x1c,2,target),(0x18,2,delta),
                         (0x24,1,direction),(0x27,1,active),(0x2c,1,latch)]:
        m.put(RAM+off,n,value)
    before=bytes(m.ram)
    result=m.run(ARRIVAL)
    assert bytes(m.ram)==before
    return result


def service(image, verdict, active, counter):
    m=Thumb(image); m.r[4]=RAM+8; m.r[0]=verdict
    m.put(RAM+0x25,1,active); m.put(RAM+0x27,1,active)
    m.put(RAM+0x28,2,counter)
    m.run(SERVICE)
    return (m.stops,m.get(RAM+0x25,1),m.get(RAM+0x2c,1),m.get(RAM+0x28,2))


def tests(stock):
    img=patch(stock,4)
    assert len(img)==len(stock)
    spans=[range(ARRIVAL-BASE,ARRIVAL-BASE+64),range(SERVICE-BASE,SERVICE-BASE+44)]
    assert all(a==b or any(i in s for s in spans) for i,(a,b) in enumerate(zip(stock,img)))
    try: patch(stock[:-1]+b'\xff',4)
    except ValueError: pass
    else: raise AssertionError('unrecognized source accepted')
    assert arrival(stock,140,128,12)==1 and arrival(img,140,128,12)==0
    assert arrival(stock,0,128,-10,direction=2)==1 and arrival(img,0,128,-10,direction=2)==0
    assert arrival(stock,145,128,0,latch=1)==1 and arrival(img,145,128,0,latch=1)==0
    assert arrival(img,128,128,0)==1
    assert arrival(img,128,128,1)==0
    assert service(stock,0,1,50)==(1,0,1,50)
    assert service(img,0,1,50)==(1,0,0,50)
    assert service(img,0,1,51)==(1,0,0,51)
    assert service(img,0,1,49)==(0,1,0,50)
    assert service(img,1,1,49)==(1,0,1,49)
    assert service(img,0,0,50)==(0,0,0,50)
    rng=random.Random(13); total=0
    for tol in (0,1,4,8,127):
        candidate=patch(stock,tol)
        for _ in range(4000):
            t=rng.randint(128,6528); pos=max(0,min(10000,t+rng.randint(-140,140)))
            delta=rng.choice([-32768,-1,0,0,1,32767]); d=rng.randrange(4)
            active=rng.randrange(2); latch=rng.randrange(2)
            expected=(latch if not active and latch else 1 if not active and d==0 else int(abs(t-pos)<=tol and delta==0))
            assert arrival(candidate,pos,t,delta,d,active,latch)==expected
            total+=1
    print(f'PASS: {total} machine-code predicate cases, stock comparisons, timeout/arrival, bounds and image isolation')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('stock',type=Path)
    tests(p.parse_args().stock.read_bytes())
