"""Requires the existing local Thumb fixture from v6.7 offline archive.
This does not use or install the v6.7 firmware itself.
Run with that archive's extracted directory on PYTHONPATH.
"""
from pathlib import Path
from stock_endpoint_candidate import patch
from test_v6_subset import Firmware,RAM,TARGET,PENDING,ENABLED,LATCH,SAMPLE
import hashlib, sys
s=Path(sys.argv[1]).read_bytes(); c=patch(s)
print('candidate SHA256',hashlib.sha256(c).hexdigest())
for sel in (1,3,6):
    for pos in (128,132,3324,3328,3332,6524,6528):
        for ref in (0,32,832,833,1632,65535):
            for img,exp in ((s,6528 if ref<=832 else 128),(c,6528 if pos//4<=832 else 128)):
                m=Firmware(img,initial=pos);m.packet(0x7e01,selector=sel);m.put(RAM+0xac2,ref,2);m.command(800)
                assert m.get(TARGET,2)==exp,(sel,pos,ref,exp,m.get(TARGET,2))
print('PASS: 252 stock/candidate dispatcher combinations; three fallback states')
for sel in (1,3,6):
    m=Firmware(c);m.packet(0x7e01,selector=sel)
    for pos in range(128,6529):
        m.put(SAMPLE,pos,4);m.put(RAM+0x74e,pos//4,2);m.call(0x5450)
        target=6528 if pos//4<=832 else 128
        assert m.get(TARGET,2)==target
        assert m.get(RAM+0x764)==(1 if pos<target else 2 if pos>target else 3)
print('PASS: 19,203 actual endpoint routine/target setter cases')
for init in (128,800,3200,6528):
    for target in (128,800,3200,6528):
        a,b=Firmware(s,initial=init),Firmware(c,initial=init)
        for m in (a,b):m.exact_mode();m.command(target)
        for k in range(12):
            pos=round(init+(target-init)*min(k,8)/8)
            for m in (a,b):m.at(pos);m.tick()
            assert a.cpu.mem_read(RAM+0x740,0x30)==b.cpu.mem_read(RAM+0x740,0x30)
            assert a.motor_output()==b.motor_output()
            assert a.frames==b.frames
print('PASS: 192 stock-identical commanded motor/feedback cycles, 16 trajectories')
for img,expect in ((s,6528),(c,128)):
    m=Firmware(img,initial=128);m.packet(0x7e01,selector=6);m.command(800)
    assert m.get(TARGET,2)==6528
    for i in range(1,33):
        m.at(128+200*i);m.tick()
    for _ in range(3):m.tick()
    m.motor_off()
    m.command(800);assert m.get(TARGET,2)==expect
    if img==c:
        m.tick();assert m.get(ENABLED) and m.motor_output()<0
print('PASS: repeated fallback command after full extension requests retraction only in candidate')
for img in (s,c):
    m=Firmware(img,initial=800);m.exact_mode();m.put(RAM+0x849,50);m.packet(0x5101)
    assert not m.get(RAM+0x82c)
    m.at(6528);before=m.samples
    for _ in range(100):m.call(0x5148);m.call(0x5cf8)
    assert m.samples==before and not m.frames and m.get(SAMPLE,4)==800
print('EXPECTED LIMITATION: reporting gate can suppress new encoder samples in both images')
