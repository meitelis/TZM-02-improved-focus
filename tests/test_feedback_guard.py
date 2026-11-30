"""Run the actual patched Thumb code; no USB or physical motor."""
import contextlib
import io
import json
from pathlib import Path
import sys
import types
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import guard_build
import dock
import firmware
import install

def run(backup,stock,reference,bundle):
    prefix,known=firmware.images(backup,stock)
    base=known["early-arrival"]
    spec=json.loads(bundle.read_text())
    _,candidate=guard_build.apply(backup,stock,{n:bytes.fromhex(v) for n,v in spec["patches"].items()})
    assert dock.digest(candidate)==spec["image_sha256"]
    sys.modules.pop("build",None)
    sys.path.insert(0,str(reference/"trace"))
    from test_recovery import raw,tap,MODE18,EXTEND
    from test_v6_subset import Firmware,RAM,SAMPLE,TARGET,REFERENCE,PENDING,ENABLED,LATCH,AGE
    from test_relocated_install import Dock
    from isolate_retry import state
    cal=(backup/"calibration.bin").read_bytes()
    ACC=RAM+0x7a8
    VEL=RAM+0x758
    RESYNC=RAM+0x1000
    class Device(Firmware):
        def service(self):
            self.call(self.get(0x8904,4)&~1)
        def tick(self):
            count=self.get(RAM+0x82e,2)
            for advance in (95,100):
                self.put(RAM+0x82e,(count+advance-1)%2000,2)
                self.call(0x5148)
                self.call(0x5cf8)
            self.service()
    def new(image,position=800):
        m=Device(image,initial=position,calibration=cal)
        m.exact_mode()
        for _ in range(3):m.tick()
        return m
    # On a persistent invalid sample the corrected image shuts down before the
    # PID can use zero. It does not mark arrival; the next valid command works.
    for target in (400,1200):
        m=new(candidate)
        m.command(target);m.tick()
        assert m.get(ENABLED)
        m.put(REFERENCE,10000,2);m.invalid();m.refresh()
        assert m.get(SAMPLE,4)==0
        m.motor_off()
        assert not m.get(PENDING) and not m.get(LATCH) and m.get(RESYNC)
        assert not m.get(ACC,4) and not m.get(VEL,2)
        m.tick()
        assert not m.get(LATCH) and m.motor_output()==0
        m.command(target)
        assert not m.get(PENDING) and not m.get(ENABLED)
        m.at(800);m.refresh()
        assert not m.get(RESYNC) and m.get(SAMPLE,4)==800
        m.command(target);m.tick()
        assert m.get(ENABLED) and m.motor_output()*(target-800)>0
        assert m.get(VEL,2,signed=True)==0
    print("PASS invalid feedback: both directions, no false arrival, no drive, valid recovery")
    # Control-service guard also catches invalid cache if no sample flag was
    # dispatched; preserve stock idle/calibration paths with valid feedback.
    m=new(candidate);m.command(1200);m.tick()
    m.put(RAM+0x748,8190,2);m.put(REFERENCE,10000,2);m.put(SAMPLE,0,4)
    m.put(RAM+0x830,1);m.service()
    m.motor_off();assert not m.get(LATCH) and not m.get(PENDING)
    # Genuine normalized zero is not misclassified as invalid.
    m=new(candidate);m.put(REFERENCE,10000,2);m.at(0);m.refresh()
    assert m.get(SAMPLE,4)==0 and not m.get(RESYNC)
    m.command(400);m.tick()
    assert m.get(ENABLED) and m.motor_output()>0
    print("PASS service guard and legitimate calibrated zero")
    # Continuous identical no-progress request retains the 50-service limit.
    for target in (400,1200):
        a,b=[new(x) for x in (base,candidate)]
        for m in (a,b):m.command(target)
        for n in range(51):
            for m in (a,b):
                m.command(target);m.tick()
            if n<50:
                assert a.get(PENDING) and b.get(PENDING)
                assert a.motor_output()==b.motor_output()
        assert a.get(PENDING) and not b.get(PENDING)
        b.motor_off()
        assert b.get(AGE,2)==50 and b.get(ACC,4)==0
        # The next legitimate request is allowed; this is not a permanent
        # lockout or a cooldown across independently restarted moves.
        b.command(1600-target);b.tick()
        assert b.get(ENABLED) and b.motor_output()*(800-target)>0
    print("PASS duplicate no-progress requests retain timeout; new target accepted")
    # Valid progressing and retargeted commands: state and wire report parity.
    a,b=[new(x) for x in (base,candidate)]
    replies=[tap(x) for x in (a,b)]
    for target,positions in ((1200,(800,880,960,1040,1200)),(400,(1200,1100,900,400)),(804,(400,500,700,804))):
        for m in (a,b):m.command(target)
        for pos in positions:
            for m in (a,b):
                m.at(pos);m.refresh();m.tick()
            assert state(a)==state(b)
        assert replies[0]==replies[1]
    # Actual captured search entry; preserve endpoint and replies, no speculative
    # endpoint changes in this candidate.
    a,b=[new(x,2115) for x in (base,candidate)]
    replies=[tap(x) for x in (a,b)]
    for m in (a,b):raw(m,MODE18);raw(m,EXTEND)
    assert a.get(TARGET,2)==b.get(TARGET,2)==6528
    for pos in (2300,2920,3686,4516,5816,6315,6653):
        for m in (a,b):m.at(pos);m.refresh();m.tick()
        assert state(a)==state(b)
    assert replies[0]==replies[1]
    print("PASS normal moves, measured position reports and actual endpoint command unchanged")
    a,b=[new(x) for x in (base,candidate)]
    for _ in range(52):
        for m in (a,b):m.packet(0x5101)
        assert state(a)==state(b)
    # Cold modeled transport upgrade, rollback and stock restoration.
    for source,target in ((base,candidate),(candidate,base),(candidate,known["stock"])):
        d=Dock(prefix,source)
        with contextlib.redirect_stdout(io.StringIO()):
            dock.full_preflight(d,prefix,source,known["stock"])
            dock.program(d,prefix,target)
            d.writing=False;d.pointer=0
            dock.verify(d,prefix,target)
        assert d.writes==701 and bytes(d.flash)==prefix+target
    print("PASS parking and exact upgrade/rollback/stock transport")
    # The released Windows installer must load the exact compiler-tested
    # image without requiring an ARM compiler on the user's computer.
    release=ROOT/"release"/"feedback-guard.json"
    assert json.loads(release.read_text())==spec
    assert install.images_with_guard(backup,stock)[1]["feedback-guard"]==candidate
    usb=types.ModuleType("usb")
    usb.util=types.ModuleType("usb.util")
    usb.util.dispose_resources=lambda d:None
    args=["install.py","--backup",str(backup),"--stock",str(stock)]
    for initial,flags,answer,target,writes in (
        (base,[],"",base,0),
        (base,["--install-guard"],"NO",base,0),
        (base,["--install-guard"],"INSTALL FEEDBACK GUARD",candidate,701),
        (candidate,["--install-guard"],"",candidate,0),
        (candidate,["--restore-early-arrival"],"INSTALL EARLY ARRIVAL",base,701),
        (candidate,["--restore-stock"],"RESTORE STOCK",known["stock"],701),
    ):
        d=Dock(prefix,initial)
        def reconnect():
            d.writing=False
            d.pointer=0
            return d
        with patch.dict(sys.modules,{"usb":usb,"usb.util":usb.util}), patch.object(dock,"cold_dock",reconnect), patch.object(sys,"argv",args+flags), patch("builtins.input",return_value=answer) as prompt, contextlib.redirect_stdout(io.StringIO()):
            install.main()
            assert bytes(d.flash)==prefix+target and d.writes==writes
            if not answer:prompt.assert_not_called()
    with patch.object(dock,"cold_dock",side_effect=AssertionError("unexpected USB access")),patch.object(sys,"argv",args+["--check-image"]),contextlib.redirect_stdout(io.StringIO()):
        install.main()
    import tempfile
    with tempfile.TemporaryDirectory() as temporary:
        corrupt=Path(temporary)/"bad.json"
        modified=json.loads(release.read_text())
        first=modified["patches"]["guard_arrival"]
        modified["patches"]["guard_arrival"]=("00" if first[:2]!="00" else "01")+first[2:]
        corrupt.write_text(json.dumps(modified))
        with patch.object(install,"GUARD_BUNDLE",corrupt):
            try:install.images_with_guard(backup,stock)
            except ValueError:pass
            else:raise AssertionError("Corrupt release accepted")
    print("PASS exact release bundle, guarded CLI install, cancellation, no-op, rollback, corruption refusal")
    print("QUALIFIED_CANDIDATE",spec["image_sha256"])

if __name__=="__main__":
    assert __debug__
    run(*(Path(x).resolve() for x in sys.argv[1:]))
