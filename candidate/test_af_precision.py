from pathlib import Path
import random,sys
from hashlib import sha256
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'af-audit'/'history'))
from test_v6_subset import Firmware,RAM,SAMPLE,TARGET,REFERENCE,ENABLED,LATCH
from af_precision import build
s=Path(sys.argv[1]).read_bytes();c=build(s)
cal=Path(sys.argv[2]).read_bytes()
assert len(cal)==64
rng=random.Random(13);valid=invalid=0
a,b=Firmware(s),Firmware(c)
for _ in range(3000):
    ref=rng.randrange(16384);raw=rng.randrange(16384)
    for m in (a,b):
        m.put(REFERENCE,ref,2);m.put(SAMPLE,777,4);m.put(RAM+0x74e,194,2);m.raw=raw<<2;m.sensor_index=15
        ret=m.call(0x8930)
        if m is a:sr=ret
        else:assert ret==sr,(ref,raw,ret,sr)
    d=raw-ref
    if ref>8191 and d<0:d+=16383
    elif ref<=8191 and d>10000:d=16383-d
    if 0<=d<=10000:
        assert a.get(SAMPLE,4)==b.get(SAMPLE,4)==d and a.get(RAM+0x74e,2)==b.get(RAM+0x74e,2)==d//4;valid+=1
    else:
        assert a.get(SAMPLE,4)==0 and b.get(SAMPLE,4)==777 and b.get(RAM+0x74e,2)==194;invalid+=1
print('PASS',valid,'valid conversion matches;',invalid,'invalid cache guards')
for origin in (None,cal):
    for init in (128,800,3200,6528):
        for target in (128,800,3200,6528):
            a,b=Firmware(s,initial=init,calibration=origin),Firmware(c,initial=init,calibration=origin)
            for m in (a,b):
                m.exact_mode()
                for _ in range(3):m.tick()
                m.command(target)
            for k in range(12):
                pos=round(init+(target-init)*min(k,8)/8)
                for m in (a,b):m.at(pos);m.tick()
                assert a.cpu.mem_read(RAM+0x740,0x30)==b.cpu.mem_read(RAM+0x740,0x30),(init,target,k)
                assert a.motor_output()==b.motor_output() and a.frames==b.frames,(init,target,k)
print('PASS 384 stock-identical ordinary motor and feedback cycles (synthetic and factory calibration)')
for init,target in ((800,128),(800,1200)):
    for img in (s,c):
        m=Firmware(img,initial=init,calibration=cal);m.exact_mode()
        for _ in range(3):m.tick()
        m.command(target);m.tick();assert m.motor_output()!=0
        m.raw=0;m.sensor_index=15;m.refresh();m.send()
        if img==s:assert m.get(SAMPLE,4)==0 and m.motor_output()!=0
        else:assert m.get(SAMPLE,4)==init and m.motor_output()==0
        m.at(init);m.refresh();m.command(target);m.tick();assert m.get(ENABLED) and m.motor_output()!=0
print('PASS two directions: bad read no false zero, power off, subsequent valid move accepted')
for sel in (1,3,6):
    for ref in (0,832,833,1632):
        for init in (128,6528):
            for img in (s,c):
                m=Firmware(img,initial=init,calibration=cal);m.packet(0x7e01,selector=sel);m.put(RAM+0xac2,ref,2);m.command(800)
                assert m.get(TARGET,2)==(6528 if ref<=832 else 128)
                m.command(800);assert m.get(TARGET,2)==(6528 if ref<=832 else 128)
print('PASS 48 stock target-selection comparisons, duplicate commands preserved')
for img in (s,c):
    m=Firmware(img,initial=800,calibration=cal);m.exact_mode()
    for _ in range(3):m.tick()
    m.put(RAM+0x82c,0);m.command(1600)
    for pos in range(900,1601,100):m.at(pos);m.tick()
    assert len(m.frames)==3
    if img==c:assert m.get(SAMPLE,4)==1600 and m.motor_output()==0
    else:assert m.get(SAMPLE,4)==800 and m.motor_output()!=0
print('PASS closed-gate active feedback')
for t,t2 in ((128,6528),(6528,128),(400,1200),(1200,400)):
    for img in (s,c):
        m=Firmware(img,initial=800,calibration=cal);m.exact_mode()
        for _ in range(3):m.tick()
        m.command(t)
        for _ in range(51):m.tick()
        assert not m.get(ENABLED)
        for _ in range(3):m.tick()
        m.command(t2);out=[]
        for _ in range(6):m.tick();out.append(m.motor_output())
        assert all(v*(1 if t2>800 else -1)*(1 if img==c else -1)>0 for v in out)
    m=Firmware(c,initial=800,calibration=cal);m.exact_mode()
    for _ in range(3):m.tick()
    m.command(t)
    for _ in range(20):m.tick()
    m.raw=0;m.sensor_index=15;m.refresh();m.at(800);m.refresh();m.command(t2);out=[]
    for _ in range(6):m.tick();out.append(m.motor_output())
    assert all(v*(1 if t2>800 else -1)>0 for v in out)
print('PASS four timeout and four invalid-sample reversal cases')
print('IMAGE SHA256',sha256(c).hexdigest())
