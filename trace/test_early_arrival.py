"""Instruction-level tests: earlier stock motor shutdown, real Z9 RX/TX replay.
The physical plant is NOT modeled here. No claim about optical or settling accuracy.
"""
import argparse,contextlib,io
from pathlib import Path
import persistent as old
import persistent_endpoint as endpoint
import persistent_marker as marker
import persistent_failure as failure
import persistent_recovery as recovery
import early_arrival as p
from persistent import v2
from test_recovery import raw,tap,MODE18,EXTEND
from test_v6_subset import Firmware,RAM,SAMPLE,TARGET,ENABLED,PENDING,LATCH
from isolate_retry import state

def run(backup,stock):
    prefix,_,known=v2.images(backup,stock)
    base=known[v2.NAME];image=p.build(base)
    cal=(backup/"calibration.bin").read_bytes()
    def pair(pos):
        a,b=[Firmware(i,initial=pos,calibration=cal) for i in (base,image)]
        return a,b
    def parity(a,b):assert state(a)==state(b)
    def both(a,b,action):
        for m in (a,b):action(m)
    def cross(a,b,pos):
        both(a,b,lambda m:m.at(pos))
        both(a,b,lambda m:m.refresh())
        assert a.get(LATCH)==b.get(LATCH)==1
        assert a.get(ENABLED)==1 and a.get(PENDING)==1
        b.motor_off()
        assert not b.get(PENDING)
        assert a.get(SAMPLE,4)==b.get(SAMPLE,4)==pos
        assert a.send()==b.send()
        a.tick();a.motor_off()
        assert not a.get(PENDING)
    # Both directions: no change in instruction-level state before crossing,
    # same measured report at crossing, earlier use of the stock shutdown.
    for start,target,before,after in ((800,1200,1192,1204),(1600,1200,1208,1196)):
        a,b=pair(start);both(a,b,lambda m:m.exact_mode())
        both(a,b,lambda m:m.tick())
        both(a,b,lambda m:m.command(target));parity(a,b)
        both(a,b,lambda m:m.tick());parity(a,b)
        both(a,b,lambda m:m.at(before))
        both(a,b,lambda m:m.refresh());parity(a,b)
        assert a.get(ENABLED)
        cross(a,b,after)
        # New movement must be accepted in either direction.
        for m in (a,b):
            m.command(800 if target>start else 1600)
            assert m.get(ENABLED) and m.get(PENDING)
    print("PASS early arrival in both directions, unchanged moving state and measured reports")
    # Actual mode-18 search entry. Neither the endpoint decision nor response
    # changes. The model uses a sampled crossing, not a physical coast estimate.
    a,b=pair(2115);ra,rb=tap(a),tap(b)
    both(a,b,lambda m:m.exact_mode())
    both(a,b,lambda m:raw(m,MODE18))
    both(a,b,lambda m:raw(m,EXTEND));parity(a,b)
    assert a.get(TARGET,2)==6528 and ra==rb
    for pos in (2300,2920,3686,4516,5816,6315):
        both(a,b,lambda m:m.at(pos))
        both(a,b,lambda m:m.refresh())
        both(a,b,lambda m:m.tick())
        parity(a,b)
    cross(a,b,6532)
    print("PASS real endpoint request and response preserved; first sampled crossing shuts down")
    # Actual captured mode-16 recovery prefixes and target updates.
    a,b=pair(3848);ra,rb=tap(a),tap(b)
    both(a,b,lambda m:m.exact_mode())
    sequence=(
        (3848,"55ed017e02070036","550608ff3f770300",3548),
        (3752,"55ed017e02070036","550608ff3f6c0300",3504),
        (3664,"55ef017e02070034","550608ff3f480300",3360),
        (3605,"55f5017e0207002e","550608ff3f620300",3464),
        (3570,"55f7017e0207002c","550608ff3f620300",3464),
        (3533,"55fc017e02070027","550608ff3f460300",3352),
        (3485,"55fe017e02070025","550608ff3f560300",3416),
        (3421,"5503017e02070020","550608ff3f560300",3416))
    for pos,mode,cmd,target in sequence:
        both(a,b,lambda m:m.at(pos))
        both(a,b,lambda m:m.refresh())
        both(a,b,lambda m:raw(m,bytes.fromhex(mode)))
        both(a,b,lambda m:raw(m,bytes.fromhex(cmd)))
        assert a.get(TARGET,2)==b.get(TARGET,2)==target
        assert ra==rb
        both(a,b,lambda m:m.tick());parity(a,b)
    cross(a,b,3379)
    print("PASS real recovery retargets preserved, same replies and active controller states")
    # Stale arrival latch, invalid sample, inactive/pending guards: preserve
    # stock return value but do not initiate an earlier shutdown.
    for sample,direction,latch,enabled,pending in (
        (0,2,1,1,1),(10001,1,1,1,1),(800,1,1,1,1),
        (1600,2,1,1,1),(1200,0,1,1,1),(1200,1,1,0,1),
        (1200,1,1,1,0),(800,1,0,1,1)):
        a,b=pair(800)
        for m in (a,b):
            m.exact_mode();m.command(1200)
            m.put(SAMPLE,sample,4);m.put(RAM+0x764,direction)
            m.put(LATCH,latch);m.put(ENABLED,enabled);m.put(PENDING,pending)
        assert a.call(0x8a08)==b.call(p.EXT)
        parity(a,b)
    # Exercise stock parking handshake and ordinary reporting without arrival.
    a,b=pair(800)
    for m in (a,b):m.exact_mode();m.put(RAM+0x834,1)
    for _ in range(52):
        both(a,b,lambda m:m.packet(0x5101));parity(a,b)
    print("PASS guard cases and stock parking command sequence")
    # Verify live V5 -> candidate -> V2 full flash and exact recognition.
    from test_relocated_install import Dock
    from install_persistent import detect_any
    legacy=old.build(base);ep=endpoint.build(base);mk=marker.build(base)
    fl=failure.build(base);rec=recovery.build(base)
    tr=v2.v1.transport;d=Dock(prefix,rec)
    with contextlib.redirect_stdout(io.StringIO()):
        assert detect_any(d,base,legacy,ep,mk,fl,rec,image)[0]=="TRACE-RECOVERY"
        tr.preflight(d,prefix,rec,known["stock"]);tr.program(d,prefix,image);d.writing=False;d.pointer=0
        tr.verify(d,prefix,image)
        assert detect_any(d,base,legacy,ep,mk,fl,rec,image)[0]=="EARLY-ARRIVAL"
        tr.preflight(d,prefix,image,known["stock"]);tr.program(d,prefix,base);d.writing=False;d.pointer=0
        tr.verify(d,prefix,base)
    assert bytes(d.flash)==prefix+base
    print("PASS exact V5 upgrade and V2 rollback in USB model")
if __name__=="__main__":
    if not __debug__:raise SystemExit("assertions required")
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("backup",type=Path);a.add_argument("stock",type=Path)
    args=a.parse_args();run(args.backup,args.stock)
