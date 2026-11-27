"""Run with the prior offline archive's test_v6_subset.py and thumb_subset.py fixture on PYTHONPATH."""
from pathlib import Path
from test_v6_subset import Firmware,RAM,SAMPLE,TARGET,LATCH,ENABLED,REFERENCE
from stock_af_research import build
import random,sys
stock=Path(sys.argv[1]).read_bytes()
fb=build(stock,feedback=True)
combined=build(stock,gate=True,endpoint=True,feedback=True)
a,b=Firmware(stock),Firmware(fb)
rng=random.Random(13);valid=invalid=0
for _ in range(3000):
    ref=rng.randrange(16384);raw=rng.randrange(16384)
    for m in (a,b):
        m.put(REFERENCE,ref,2);m.put(SAMPLE,777,4);m.put(RAM+0x74e,194,2)
        m.raw=raw<<2;m.sensor_index=15;m.call(0x8930)
    d=raw-ref
    if ref>8191 and d<0:d+=16383
    elif ref<=8191 and d>10000:d=16383-d
    if 0<=d<=10000:
        assert a.get(SAMPLE,4)==b.get(SAMPLE,4)==d
        assert a.get(RAM+0x74e,2)==b.get(RAM+0x74e,2)==d//4;valid+=1
    else:
        assert a.get(SAMPLE,4)==0 and b.get(SAMPLE,4)==777 and b.get(RAM+0x74e,2)==194;invalid+=1
print('PASS valid:',valid,'invalid:',invalid)
for target in (128,1600):
    for img in (stock,fb):
        m=Firmware(img,initial=800);m.exact_mode();m.command(target);m.tick();assert m.motor_output()!=0
        m.invalid();m.refresh();m.send()
        if img==fb:assert m.get(SAMPLE,4)==800 and not m.get(ENABLED) and m.motor_output()==0
        m.at(800);m.refresh();m.command(target);m.tick();assert m.get(ENABLED) and m.motor_output()!=0
print('PASS invalid active shutdown and fresh command recovery')
for img in (stock,combined):
    m=Firmware(img,initial=128);m.packet(0x7e01,selector=6)
    for i in range(51):m.packet(0x5101)
    assert not m.get(RAM+0x82c);m.command(800)
    for k in range(1,33):
        m.at(128+200*k)
        for _ in range(100):m.call(0x5148);m.call(0x5cf8);m.call(0x5c74)
    for _ in range(300):m.call(0x5148);m.call(0x5cf8);m.call(0x5c74)
    assert not m.frames
    if img==stock:assert m.get(SAMPLE,4)==128 and m.get(ENABLED) and m.motor_output()==1280
    else:assert m.get(SAMPLE,4)==6528 and not m.get(ENABLED) and m.motor_output()==0
    m.command(800);assert m.get(TARGET,2)==(6528 if img==stock else 128)
    m.tick();assert m.motor_output()>0 if img==stock else m.motor_output()<0
print('PASS: closed gate + full extension; local feedback and renewed movement, no unsolicited packets')
for init in (128,800,3200,6528):
    for target in (128,800,3200,6528):
        a,b=Firmware(stock,initial=init),Firmware(combined,initial=init)
        for m in (a,b):m.exact_mode();m.command(target)
        for k in range(12):
            pos=round(init+(target-init)*min(k,8)/8)
            for m in (a,b):m.at(pos);m.tick()
            assert a.cpu.mem_read(RAM+0x740,0x30)==b.cpu.mem_read(RAM+0x740,0x30)
            assert a.motor_output()==b.motor_output() and a.frames==b.frames
print('PASS: 192 stock-identical normal motor/feedback cycles')
