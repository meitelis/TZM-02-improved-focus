"""Evidence-first controller and endpoint audit. NO USB, NO output image.

Execute the actual firmware instructions against calibrated reference fixtures.
Only peripheral/plant input is modeled; PWM values are not motor torque.
"""
import json
from pathlib import Path
import struct
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import build
import dock
import firmware

def signed(n):
    return n if n < (1<<31) else n-(1<<32)

def bl(source,target):
    # This experiment uses only forward Thumb-1 BL within 64 KiB.
    delta=target-source-4
    assert 0<=delta<1<<22 and delta%2==0
    return struct.pack("<HH",0xf000|(delta>>12),0xf800|((delta>>1)&0x7ff))

def main(backup,stock,reference):
    _,known=firmware.images(backup,stock)
    baseline=known["early-arrival"]
    payload=build.compile_patches((("search_reference","asm/search_reference.s",0xfc00,0xfd00),))["search_reference"]
    patched=bytearray(baseline)
    firmware.extension(patched,0xfc00,payload)
    firmware.replace(patched,0x545a,bytes.fromhex("154b1b88"),bl(0x545a,0xfc00))
    candidate=bytes(patched)
    # Avoid collision with the reference's independently named build module.
    sys.modules.pop("build",None)
    sys.path.insert(0,str(reference/"trace"))
    import persistent
    from test_recovery import raw,tap,MODE18,EXTEND
    from test_v6_subset import Firmware,RAM,SAMPLE,TARGET,REFERENCE,PENDING,ENABLED,LATCH,AGE
    from isolate_retry import state
    cal=(backup/"calibration.bin").read_bytes()
    MODE=RAM+0x831
    REF=RAM+0xac2
    DIR=RAM+0x764
    ACC=RAM+0x7a8
    VELOCITY=RAM+0x758
    PID=RAM+0x774
    def new(image=baseline,position=800):
        m=Firmware(image,initial=position,calibration=cal)
        m.exact_mode()
        return m
    def read(m):
        return dict(position=m.get(SAMPLE,4),target=m.get(TARGET,2),direction=m.get(DIR),
                    velocity=m.get(VELOCITY,2,signed=True),accumulator=m.get(ACC,4,signed=True),
                    pwm=m.motor_output(),age=m.get(AGE,2),enabled=m.get(ENABLED),
                    pending=m.get(PENDING),latch=m.get(LATCH))
    # Verify both directions at actual discontinuities of the velocity schedule.
    m=new()
    speed=[]
    for distance in (0,1,2,99,100,101,399,400,401,599,600,601,6400):
        m.put(DIR,1)
        f=signed(m.call(0x8998,distance))
        m.put(DIR,2)
        b=signed(m.call(0x8998,-distance))
        expected=200 if distance>600 else 100 if distance>400 else 50 if distance>100 else distance//2
        assert f==expected and b==-expected,(distance,f,b,expected)
        speed.append([distance,f,b])
    print("SPEED_MAP",json.dumps(speed))
    # Seed values and exact incremental PID recurrence; output is bounded
    # after accumulation, not by clipping the stored accumulator.
    m=new()
    gains=[m.get(PID+4*i,4,signed=True) for i in range(3)]
    p,i,d=gains
    limits=[m.get(PID+x,4,signed=True) for x in (0x28,0x2c,0x30)]
    e1=m.get(PID+0x10,4,signed=True)
    e2=m.get(PID+0x14,4,signed=True)
    acc=m.get(ACC,4,signed=True)
    pid=[]
    for e in [50,50,50,0,-50,-50,-50,0,20,-20,0]:
        acc=signed((acc+p*(e-e1)+i*e+d*(e-2*e1+e2))&0xffffffff)
        out=signed(m.call(0x8d60,PID,e))
        assert m.get(ACC,4,signed=True)==acc
        assert m.get(PID+0x10,4,signed=True)==e
        assert m.get(PID+0x14,4,signed=True)==e1
        e2,e1=e1,e
        pid.append([e,acc,out])
    print("PID",json.dumps(dict(gains=gains,output_parameters=limits,sequence=pid)))
    # Full timer loop, not the historical accelerated tick method.
    m=new()
    marks=[]
    for phase in range(1,201):
        m.call(0x5148)
        f=[m.get(RAM+offset) for offset in (0x879,0x87a,0x830)]
        expected=[int(phase%10==5),int(phase%10==0),int(phase%100==0)]
        assert f==expected,(phase,f,expected)
        if f[2] or phase<=20 and any(f):marks.append([phase,*f])
        for offset in (0x879,0x87a,0x830):m.put(RAM+offset,0)
    print("SCHEDULE",json.dumps(marks))
    # Do NOT infer physical seconds from timer phases without clock evidence.
    for direction,target in (("extension",1200),("retraction",400)):
        m=new()
        for _ in range(3):m.tick()
        m.command(target);m.tick()
        before=read(m)
        # Reproduce the historical persistent-invalid encoder fixture.
        m.put(REFERENCE,10000,2)
        m.invalid();m.refresh()
        invalid=read(m)
        m.tick()
        after=read(m)
        print("INVALID",json.dumps(dict(direction=direction,before=before,after_refresh=invalid,after_service=after)))
        assert invalid["position"]==0
    for target in (400,1200):
        m=new()
        for _ in range(3):m.tick()
        m.command(target)
        for _ in range(3):m.tick()
        before=read(m)
        m.command(1600-target)
        reversal=[]
        for _ in range(4):m.tick();reversal.append(read(m))
        print("REVERSAL",json.dumps(dict(before=before,after=reversal)))
    for repeated in (False,True):
        m=new()
        for _ in range(3):m.tick()
        m.command(1200)
        for n in range(55):
            if repeated:m.command(1200)
            m.tick()
        end=read(m)
        print("STALL",json.dumps(dict(repeated=repeated,after_55=end)))
        assert end["pending"]==int(repeated)
    # Endpoint experiment: exact captured RX prefix, not generic synthetic
    # move opcode. Initial approach must be unchanged. Only a NEW command
    # after a completed outward move can select the opposite endpoint.
    a,b=[new(image,2115) for image in (baseline,candidate)]
    ra,rb=tap(a),tap(b)
    def both(action,parity=True):
        for m in (a,b):action(m)
        if parity:assert state(a)==state(b) and ra==rb
    both(lambda m:raw(m,MODE18))
    both(lambda m:raw(m,EXTEND))
    assert a.get(TARGET,2)==6528
    for pos in (2300,2920,3686,4516,5816,6315,6653):
        both(lambda m:m.at(pos))
        both(lambda m:m.refresh())
        both(lambda m:m.tick())
    assert not a.get(ENABLED) and not a.get(PENDING)
    # Idle polling or elapsed time alone cannot initiate any movement.
    for _ in range(8):
        both(lambda m:m.refresh())
        both(lambda m:m.send())
        both(lambda m:m.tick())
    assert not b.get(ENABLED)
    both(lambda m:raw(m,EXTEND),parity=False)
    assert a.get(TARGET,2)==6528 and b.get(TARGET,2)==128
    assert ra==rb
    print("ENDPOINT_REPEAT",json.dumps(dict(stock=read(a),candidate=read(b),reply=ra[-1].hex())))
    # The guard is intentionally narrow. Use exact state control to exercise
    # refusal cases; these are synthetic counterfactuals, not observed frames.
    cases=[("other mode",16,1,0,6653,6528,0,0,EXTEND),
           ("closed gate",18,0,0,6653,6528,0,0,EXTEND),
           ("nonzero reference",18,1,833,6653,6528,0,0,EXTEND),
           ("not at endpoint",18,1,0,6400,6528,0,0,EXTEND),
           ("invalid sample",18,1,0,0,6528,0,0,EXTEND),
           ("different prior target",18,1,0,6653,5000,0,0,EXTEND),
           ("motor enabled",18,1,0,6653,6528,1,0,EXTEND),
           ("pending",18,1,0,6653,6528,0,1,EXTEND),
           ("other opcode",18,1,0,6653,6528,0,0,bytes.fromhex("55060c000000004d15ff3f6d")))]
    for name,mode,gate,ref,pos,target,enabled,pending,packet in cases:
        models=[new(img,800) for img in (baseline,candidate)]
        replies=[tap(x) for x in models]
        for x in models:
            x.put(MODE,mode);x.put(RAM+0x82c,gate);x.put(REF,ref,2)
            x.put(SAMPLE,pos,4);x.put(TARGET,target,2)
            x.put(ENABLED,enabled);x.put(PENDING,pending)
            raw(x,packet)
        assert state(models[0])==state(models[1]) and replies[0]==replies[1],name
    # Parking handshake and exact position commands stay unchanged.
    models=[new(img,800) for img in (baseline,candidate)]
    for n in range(52):
        for x in models:x.packet(0x5101)
        assert state(models[0])==state(models[1])
    print("PASS guarded endpoint experiment: initial command, 9 exclusions, no spontaneous motion, unchanged replies and parking")
    print("LIMITATION: repeated search request at extension was NOT established in hardware; this experiment is not a flash candidate.")

if __name__=="__main__":
    assert __debug__
    main(*(Path(x).resolve() for x in sys.argv[1:]))
