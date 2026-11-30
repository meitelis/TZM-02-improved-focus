"""Offline, actual Thumb PID counterfactual; no output image or USB.

Tests the concrete stored-accumulator saturation discrepancy. Uses stock
controller, not a surrogate PID. No optical or mechanical validation claim.
"""
import json,struct,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import build,firmware,dock
backup,stock,reference=map(Path,sys.argv[1:])
_,images=firmware.images(backup,stock)
base=images["stock"]
compiled=build.compile_patches((("bound_pid","asm/bound_pid.s",0xfc00,0xfd00),("reversal_reset","src/reversal_reset.c",0xfd00,0xff00)))
payload=compiled["bound_pid"]
sys.modules.pop("build",None)
sys.path.insert(0,str(reference.resolve()/"trace"))
import persistent
from test_v6_subset import Firmware,RAM,SAMPLE,TARGET,ENABLED,PENDING
from thumb_subset import UC_HOOK_CODE
from test_recovery import raw,tap,MODE18,EXTEND
from isolate_retry import state
PID=RAM+0x774
ACC=PID+52
LIMIT=256000
cal=(backup/"calibration.bin").read_bytes()
# Resolve actual aligned literal pointer references, with a matching Thumb
# LDR literal followed by BLX of the same register. Do not patch data
# merely because its numeric value resembles the PID address.
refs=[]
for p in range(dock.APP,0x9800,4):
    if struct.unpack_from("<I",base,p-dock.APP)[0]!=0x8d61:continue
    for pc in range(max(dock.APP,p-1024),p,2):
        ins,call=struct.unpack_from("<HH",base,pc-dock.APP)
        if ins&0xf800!=0x4800 or ((pc+4)&~3)+(ins&255)*4!=p:continue
        reg=(ins>>8)&7
        if call==0x4780|(reg<<3):refs.append((p,pc))
assert len(refs)==1,refs
literal,site=refs[0]
print("PID_HOOK",hex(literal),hex(site),flush=True)
patched=bytearray(base)
firmware.extension(patched,0xfc00,payload)
firmware.replace(patched,literal,firmware.word(0x8d61),firmware.word(0xfc01))
candidate=bytes(patched)
firmware.extension(patched,0xfd00,compiled["reversal_reset"])
firmware.replace(patched,0x54bc,firmware.word(0x8a49),firmware.word(0xfd01))
reset_candidate=bytes(patched)
def new(image,pos=800):
    m=Firmware(image,initial=pos,calibration=cal)
    m.exact_mode()
    limits=[m.get(PID+off,4,signed=True) for off in (0x28,0x2c,0x30)]
    assert limits==[1280,100,200],limits
    return m
def signed(v):return v if v<1<<31 else v-(1<<32)
# Actual instruction wrapper checked against direct stock function for a
# large matrix of initial state/inputs. First call output must be exact.
cases=0
for acc in (-1200000,-256001,-256000,-200000,-20000,0,20000,200000,256000,256001,1200000):
    for e1 in (-200,-50,0,50,200):
        for e2 in (-200,0,200):
            for e in (-800,-200,-50,0,50,200,800):
                a,b=[new(i) for i in (base,candidate)]
                for m in (a,b):
                    m.put(ACC,acc,4);m.put(PID+0x10,e1,4);m.put(PID+0x14,e2,4)
                out_a=signed(a.call(0x8d60,PID,e))
                out_b=signed(b.call(0xfc00,PID,e))
                s=a.get(ACC,4,signed=True)
                assert out_a==out_b and abs(out_b)<=1280
                assert b.get(ACC,4,signed=True)==max(-LIMIT,min(LIMIT,s))
                assert a.get(PID+0x10,4)==b.get(PID+0x10,4)
                assert a.get(PID+0x14,4)==b.get(PID+0x14,4)
                cases+=1
print("PID_MATRIX_PASS",cases,flush=True)
# Execute full stock motor service with an identical fixed position and
# retarget before the timeout. Compare PWM direction and peak power.
# Fixed position is a deliberate stress fixture, not a motor/optical model.
for initial,target,reverse in ((800,6528,128),(6000,128,6528)):
    a,b=[new(im,initial) for im in (base,candidate)]
    hits=[]
    b.cpu.hook_add(UC_HOOK_CODE,lambda c,x,s,d:hits.append(x),begin=0xfc00,end=0xfc00)
    ra,rb=tap(a),tap(b)
    for m in (a,b):
        for _ in range(3):m.tick()
        m.command(target)
    traces=[[],[]]
    for _ in range(40):
        for i,m in enumerate((a,b)):
            m.tick();traces[i].append((m.motor_output(),m.get(ACC,4,signed=True)))
    assert hits and ra==rb
    assert max(abs(p) for p,_ in traces[0])==max(abs(p) for p,_ in traces[1])==1280
    assert abs(traces[0][-1][1])>LIMIT and all(abs(v)<=LIMIT for _,v in traces[1])
    for m in (a,b):m.command(reverse)
    reversal=[[],[]]
    for _ in range(12):
        for i,m in enumerate((a,b)):
            m.tick();reversal[i].append(m.motor_output())
    direction=1 if reverse>initial else -1
    def delay(seq):return next((i+1 for i,v in enumerate(seq) if v*direction>0),None)
    old,new_delay=map(delay,reversal)
    assert new_delay is not None and (old is None or new_delay<=old),(old,new_delay,reversal)
    print("PID_REVERSAL",json.dumps(dict(initial=initial,target=target,reverse=reverse,
        stock_acc=traces[0][-1][1],bounded_acc=traces[1][-1][1],
        stock=old,bounded=new_delay,pwm=reversal,peak=1280)),flush=True)
# Low-amplitude direct state parity (including error history), and stock
# transport behavior under observed exact and search command prefixes.
a,b=[new(im,2115) for im in (base,candidate)]
ra,rb=tap(a),tap(b)
for m in (a,b):
    raw(m,MODE18);raw(m,EXTEND)
assert a.get(TARGET,2)==b.get(TARGET,2)==6528 and ra==rb
for m in (a,b):assert m.send()==a.frames[-1]
print("PID_COUNTERFACTUAL_PASS; no firmware artifact published",flush=True)

# Compare stock, bounded-only and bounded+reset on actual active
# request reversal. Both retarget directions must drive correctly
# immediately and on every remaining stationary fixture service.
for initial,target,reverse in ((800,6528,128),(6000,128,6528)):
    models=[new(im,initial) for im in (base,candidate,reset_candidate)]
    replies=[tap(m) for m in models]
    for m in models:
        for _ in range(3):m.tick()
        m.command(target)
    for _ in range(40):
        for m in models:m.tick()
    assert all(abs(m.motor_output())==1280 for m in models)
    for m in models:m.command(reverse)
    assert models[2].get(ACC,4,signed=True)==0
    assert all(m.get(TARGET,2)==reverse for m in models)
    assert replies[0]==replies[1]==replies[2]
    direction=1 if reverse>initial else -1
    traces=[[],[],[]]
    for _ in range(12):
        for i,m in enumerate(models):m.tick();traces[i].append(m.motor_output())
    assert all(v*direction>0 for v in traces[2]),traces
    assert all(abs(v)<=1280 for seq in traces for v in seq)
    print("PID_ACTIVE_REVERSAL_CORRECTED",json.dumps(dict(initial=initial,target=target,reverse=reverse,
        stock=traces[0],bounded=traces[1],reset=traces[2])),flush=True)
# Compare reset-only request effects with bounded-only code. This is
# byte-for-byte parity on the original RAM/peripherals, not simply targets.
for start,old,new_target,active in (
    (800,1200,1600,True),(800,1200,1200,True),(800,400,128,True),
    (800,400,400,True),(800,1200,400,False),(800,400,1200,False),
    (800,1200,800,True),(800,400,800,True)):
    a,b=[new(im,start) for im in (candidate,reset_candidate)]
    for m in (a,b):
        for _ in range(3):m.tick()
        m.command(old)
        for _ in range(3):m.tick()
        if not active:m.call(0x8a94);m.motor_off()
    ra,rb=tap(a),tap(b)
    for m in (a,b):m.command(new_target)
    assert state(a)==state(b) and ra==rb,(start,old,new_target,active)
print("PID_REVERSAL_EXCLUSION_PASS",flush=True)
