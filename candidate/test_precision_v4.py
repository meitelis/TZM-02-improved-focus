"""Run actual patched Thumb code; sensor, drive and shutdown remain mocked."""
import random
import sys
from pathlib import Path
from precision_v4 import patch, REGIONS, BASE
from test_precision_v3 import CPU, RAM


def pending(m): return m.get(RAM+0x765,1)
def enabled(m): return m.get(RAM+0x767,1)


def tests(stock):
    img=patch(stock)
    assert all(x==y or any(a<=i+BASE<a+len(p) for a,p in REGIONS.items()) for i,(x,y) in enumerate(zip(stock,img)))
    # Regression: v3 accepts a coincidentally equal previous position while powered.
    m=CPU(img);m.begin(128);m.service(80)
    m.put(RAM+0x96c,2,128);m.service(128)
    assert pending(m) and not enabled(m) and not m.power and not m.latch() and m.stops==1
    m.service(128);assert m.latch() and not pending(m) and not enabled(m)
    # A new command invalidates even a genuine previous motor-off sample.
    m=CPU(img);m.begin(128);m.service(128);m.begin(128);m.service(128)
    assert pending(m) and not enabled(m) and not m.latch()
    m.service(128);assert m.latch()
    # Invalid feedback in either service or reporting context while paused.
    for direct in (False,True):
        m=CPU(img);m.begin(128);m.service(128)
        if direct:m.sensor=99;assert m.run(0x8930)==0
        else:m.service(99,raw=True)
        assert not pending(m) and not enabled(m) and not m.latch() and not m.power
    m=CPU(img);m.begin(128);m.service(128);m.put(RAM+0x768,2,50);m.service(128)
    assert not pending(m) and not enabled(m) and not m.latch() and not m.power
    m.put(RAM+0x938,1,1);m.run(0x5c74);assert m.saves==1
    rng=random.Random(13);n=20000
    m=CPU(img)
    for _ in range(n):
        ref=rng.randrange(16384);raw=rng.randrange(16384);m.sensor=raw;m.put(RAM+0x750,2,ref);m.put(RAM+0x754,4,777);m.put(RAM+0x74e,2,194)
        d=raw-ref
        if ref>8191 and d<0:d+=16383
        elif ref<=8191 and d>10000:d=16383-d
        valid=0<=d<=10000
        assert m.run(0x8930)==int(valid)
        assert m.get(RAM+0x754,4)==(d if valid else 777)
        assert m.get(RAM+0x74e,2)==(d//4 if valid else 194)
    # Independent state-model comparison; deliberately collide prior sample on
    # powered cycles and interleave new commands, reversals, drift and faults.
    cycles=0
    for _ in range(400):
        m=CPU(img);m.begin(128);p,d,l,c,prev=1,1,0,0,None
        for _ in range(80):
            if rng.randrange(12)==0:
                m.begin(128);p,d,l,c,prev=1,1,0,0,None
            if p and d and rng.randrange(4)==0:m.put(RAM+0x96c,2,128)
            pos=rng.choice([80,128,128,129,130,135,150]);invalid=rng.randrange(30)==0
            before_drives=m.drives
            if p:
                if invalid or c>=50:p,d,l=0,0,0
                elif abs(pos-128)>4:d=1;c+=1;prev=None
                elif not d and prev==pos:p,d,l=0,0,1
                else:d=0;c+=1;prev=pos
            m.service(99 if invalid else pos,raw=invalid)
            assert (pending(m),enabled(m),m.latch(),m.get(RAM+0x768,2))==(p,d,l,c)
            if not d:assert m.drives==before_drives and not m.power
            if p and d:assert m.get(RAM+0x764,1)==(1 if pos<128 else 2)
            cycles+=1
    print(f'PASS: {n} feedback conversions, {cycles} modeled service cycles, stale-position collision, new command, invalid paused feedback, timeout, save and region isolation')
if __name__=='__main__':tests(Path(sys.argv[1]).read_bytes())
