"""Stateful tests of actual Thumb predicate and existing service replacement."""
import argparse
import random
from pathlib import Path
from offline_patch import BASE, ARRIVAL, SERVICE
from precision_v2 import patch, REPORT, REPORT_V2
from test_offline_patch import Thumb, RAM


def move(image, target, latch=0, active=1):
    m = Thumb(image)
    m.put(RAM+0x1c, 2, target)
    m.put(RAM+0x25, 1, active)
    m.put(RAM+0x27, 1, active)
    m.put(RAM+0x2c, 1, latch)
    return m


def service(m, position, delta):
    m.put(RAM+0x14, 4, position)
    m.put(RAM+0x18, 2, delta)
    verdict = m.run(ARRIVAL)
    m.r[4], m.r[0] = RAM+8, verdict
    m.run(SERVICE)
    return verdict


def tests(stock):
    img = patch(stock, 4)
    assert len(img) == len(stock)
    spans = [(ARRIVAL,64), (SERVICE,44), (REPORT,len(REPORT_V2))]
    assert all(a==b or any(x<=i+BASE<x+n for x,n in spans) for i,(a,b) in enumerate(zip(stock,img)))
    assert img[REPORT-BASE:REPORT-BASE+10] == REPORT_V2
    m = move(img,128)
    assert service(m,128,0)==0 and m.stops==0
    assert service(m,128,1)==0 and m.stops==0
    assert service(m,128,0)==0 and m.stops==0
    assert service(m,128,0)==1 and m.stops==1
    assert m.get(RAM+0x2c,1)==1
    m=move(img,128)
    for _ in range(50): assert service(m,140,0)==0
    assert service(m,140,0)==0 and m.stops==1
    assert m.get(RAM+0x2c,1)==0
    for _ in range(10): assert service(m,128,0)==0
    assert m.stops==1 and m.get(RAM+0x2c,1)==0
    # Stock target setter clears both counters and latch for a new move.
    m.put(RAM+0x25,1,1);m.put(RAM+0x27,1,1)
    m.put(RAM+0x28,2,0);m.put(RAM+0x2a,2,0);m.put(RAM+0x2c,1,0)
    assert service(m,128,0)==0 and service(m,128,0)==1
    rng = random.Random(2026)
    total=0
    for tol in (0,1,4,8,127):
        image=patch(stock,tol)
        for _ in range(400):
            target=rng.randint(128,6528)
            m=move(image,target); quiet=0; active=True; latch=0; count=0
            for _ in range(10):
                pos=max(0,target+rng.randint(-140,140)); delta=rng.choice([-2,0,0,1]);
                if active:
                    quiet=quiet+1 if abs(pos-target)<=tol and delta==0 else 0
                    expected=int(quiet>=2)
                    if expected or count>=50:
                        active=False;latch=expected
                    else: count+=1
                else: expected=latch
                assert service(m,pos,delta)==expected
                assert m.get(RAM+0x2c,1)==latch
                total+=1
    print('PASS:',total,'stateful synthetic service cycles, two-sample gate, reset on motion, persistent timeout, image isolation')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stock',type=Path);tests(p.parse_args().stock.read_bytes())
