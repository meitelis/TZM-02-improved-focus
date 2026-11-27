"""Adversarial release audit: expected to fail on the 272-byte candidate.

Runs the repository's Thumb subset against exact stock and the candidate.
The plant is illustrative; the four-count threshold is not an optical tolerance.
No USB I/O or flash writes. Exit 1 while any modeled release blocker remains.
"""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'af-audit'/'history'))
from test_v6_subset import Firmware, RAM, AGE, ENABLED, LATCH, SAMPLE, TARGET, closed_loop
from af_precision import build

def audit(stock, cal):
    candidate=build(stock)
    failures=[]
    def test(name, ok, detail):
        print(('PASS' if ok else 'FAIL')+': '+name+' — '+detail)
        if not ok: failures.append(name)
    for name,image in [('stock',stock),('candidate',candidate)]:
        m=Firmware(image,initial=800,calibration=cal)
        m.exact_mode();m.tick();m.command(1200)
        for _ in range(65):
            m.command(1200);m.tick()
        state=(m.get(AGE,2),m.get(ENABLED),m.motor_output(),m.get(LATCH))
        if name=='candidate':
            test('bounded stalled duplicate requests',not state[1] and state[2]==0,str(state))
        else:print('stock duplicate request state',state)
        m=Firmware(image,initial=800,calibration=cal)
        m.exact_mode();m.tick();m.command(1200);m.at(1260);m.tick()
        m.at(1300);m.tick()
        state=(m.get(SAMPLE,4),m.get(LATCH),m.get(ENABLED),m.motor_output())
        if name=='candidate':
            test('overshoot must not latch arrival without correction',
                 not state[1] or abs(state[0]-1200)<=4,str(state))
        else:print('stock overshoot state',state)
        m=Firmware(image,initial=800,calibration=cal)
        m.exact_mode();m.tick();m.command(1200);m.tick()
        m.raw=0;m.sensor_index=15;m.refresh()
        state=(m.get(SAMPLE,4),m.get(LATCH),m.get(ENABLED),m.motor_output(),
               int.from_bytes(m.send()[2:4],'little'))
        if name=='candidate':
            test('invalid sample shuts down without false zero',state[0]==800 and state[2:4]==(0,0),str(state))
            test('invalid sample must not latch arrival while short of target',not state[1],str(state))
        else:print('stock invalid read state',state)
        m=Firmware(image,initial=6528,calibration=cal)
        m.packet(0x7e01,selector=6);m.put(RAM+0xac2,0,2)
        m.command(800);m.tick();m.command(800);m.tick()
        state=(m.get(TARGET,2),m.get(ENABLED),m.get(LATCH))
        print(name,'repeated fallback endpoint state',state)
        # Reproduces repeated full extension, but do not require blind reversal:
        # repeated packets can be legitimate duplicates, not fresh sweeps.
    better=worse=equal=bad_stock=bad_candidate=0
    for gain,response,friction in ((1,.25,0),(2,.2,0),(3,.15,0),(2,.2,90),(5,.25,120)):
        for start,target in ((128,6528),(6528,128),(3200,3240),(3200,3000)):
            a=closed_loop(stock,start,target,gain,response,friction)
            b=closed_loop(candidate,start,target,gain,response,friction)
            e1,e2=abs(a[1]-target),abs(b[1]-target)
            better+=e2<e1;worse+=e2>e1;equal+=e1==e2
            bad_stock+=bool(a[2] and e1>4);bad_candidate+=bool(b[2] and e2>4)
    print('Plant cases: better, worse, equal:',better,worse,equal)
    print('Latch outside illustrative +/-4 counts, stock/candidate:',bad_stock,bad_candidate)
    test('improve modeled positioning without regressions',better>0 and worse==0,
         f'{better} better, {worse} worse, {equal} equal')
    test('no false internal arrival in plant model',bad_candidate==0,str(bad_candidate))
    print(len(failures),'release blockers; not physical optical tests')
    return not failures

if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Run without Python optimization')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stock',type=Path);p.add_argument('calibration',type=Path)
    a=p.parse_args()
    sys.exit(not audit(a.stock.read_bytes(),a.calibration.read_bytes()))
