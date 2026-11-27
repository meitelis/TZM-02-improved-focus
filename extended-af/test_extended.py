"""Execute expanded machine code with the historical Thumb interpreter.
The motor plant is illustrative and cannot establish optical accuracy."""
import argparse,random,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'af-audit'/'history'))
from test_v6_subset import Firmware,Plant,RAM,REFERENCE,SAMPLE,TARGET,PENDING,ENABLED,LATCH,AGE
from build import build,sha

def closed_loop(image,start,target,gain,response,friction):
    m=Firmware(image,initial=start);m.exact_mode();m.tick();m.command(target)
    plant=Plant(start,gain,response,friction)
    for cycle in range(1,72):
        m.at(plant.position);m.tick();plant.step(m.motor_output())
        if not m.get(PENDING):
            m.motor_off()
            return cycle,round(plant.position),bool(m.get(LATCH))
    raise AssertionError('single move exceeded hard service budget')

def main(stock,cal):
    if len(cal)!=64:raise ValueError('64-byte calibration record required')
    candidate=build(stock);r=random.Random(13)
    a,b=Firmware(stock),Firmware(candidate);valid=invalid=0
    for _ in range(3000):
        ref=r.randrange(16384);raw=r.randrange(16384)
        for m in (a,b):
            m.put(REFERENCE,ref,2);m.put(SAMPLE,777,4);m.put(RAM+0x74e,194,2)
            m.raw=raw<<2;m.sensor_index=15;ret=m.call(0x8930)
            if m is a:sr=ret
            else:assert ret==sr
        d=raw-ref
        if ref>8191 and d<0:d+=16383
        elif ref<=8191 and d>10000:d=16383-d
        if 0<=d<=10000:
            assert a.get(SAMPLE,4)==b.get(SAMPLE,4)==d and a.get(RAM+0x74e,2)==b.get(RAM+0x74e,2)==d//4;valid+=1
        else:
            assert a.get(SAMPLE,4)==0 and b.get(SAMPLE,4)==777 and b.get(RAM+0x74e,2)==194;invalid+=1
    print('PASS conversion',valid,invalid)
    for t in (400,1200):
        m=Firmware(candidate,initial=800,calibration=cal);m.exact_mode();m.tick();m.command(t);m.tick()
        m.raw=0;m.sensor_index=15;m.refresh()
        assert not m.get(PENDING) and not m.get(LATCH) and not m.motor_output()
        m.at(800);m.refresh();m.command(t);m.tick();assert m.get(PENDING) and m.motor_output()*(t-800)>0
    print('PASS invalid feedback same-target retry in both directions')
    m=Firmware(candidate,initial=800,calibration=cal);m.exact_mode();m.tick();m.command(1200)
    for _ in range(65):m.command(1200);m.tick()
    assert not m.get(PENDING) and not m.motor_output() and not m.get(LATCH)
    m.at(804);m.refresh();m.command(1200);m.tick()
    assert m.get(PENDING) and m.motor_output()>0
    print('PASS stalled duplicate bounded and passive displacement allows retry')
    m=Firmware(candidate,initial=800,calibration=cal);m.exact_mode();m.tick();m.command(1200)
    m.at(1260);m.tick();m.at(1300);m.tick()
    assert m.get(SAMPLE,4)==1300 and not m.get(LATCH) and m.motor_output()<0
    print('PASS overshoot not latched')
    for t in (400,1200):
        m=Firmware(candidate,initial=800,calibration=cal);m.exact_mode();m.tick()
        m.put(RAM+0x82c,0);m.command(t)
        for p in (900,1000,1100,1200) if t==1200 else (700,600,500,400):m.at(p);m.tick()
        m.at(t)
        for _ in range(3):m.tick()
        assert m.get(SAMPLE,4)==t and m.get(LATCH) and not m.motor_output()
    print('PASS closed gate motion refresh and settle')
    for sel in (1,3,6):
        for ref in (0,832,833,1632):
            for pos in (128,6528):
                m=Firmware(candidate,initial=pos,calibration=cal);m.packet(0x7e01,selector=sel)
                m.put(RAM+0xac2,ref,2);m.command(800)
                assert m.get(TARGET,2)==(6528 if ref<=832 else 128)
    print('PASS 24 stock fallback choices')
    trips=[(start,target,gain,response,friction) for gain,response,friction in ((1,.25,0),(2,.2,0),(3,.15,0),(2,.2,90),(5,.25,120)) for start,target in ((128,6528),(6528,128),(3200,3240),(3200,3000))]
    def compare(trips,strict):
        better=worse=equal=settled=false=0
        for trip in trips:
            x=closed_loop(stock,*trip);y=closed_loop(candidate,*trip)
            target=trip[1];e1,e2=abs(x[1]-target),abs(y[1]-target)
            better+=e2<e1;worse+=e2>e1;equal+=e1==e2;settled+=y[2];false+=bool(y[2] and e2>4)
            print(trip,x,y,'errors',e1,e2)
        print('better/worse/equal, settled, false latch',better,worse,equal,settled,false)
        assert not worse and not false and better
        if strict:assert settled==len(trips)
    compare(trips,True)
    diverse=[(4*r.randint(32,1632),4*r.randint(32,1632),r.choice((.5,1,1.5,2,3,4,5)),r.choice((.1,.15,.2,.25,.35)),r.choice((0,30,60,90,120,160))) for _ in range(8)]
    compare(diverse,False)
    print('PASS expanded offline checks:',sha(candidate))

if __name__=='__main__':
    if not __debug__:raise SystemExit('Run without Python optimization')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stock',type=Path);p.add_argument('calibration',type=Path);a=p.parse_args()
    main(a.stock.read_bytes(),a.calibration.read_bytes())
