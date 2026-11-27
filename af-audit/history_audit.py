"""Rebuild historical images from stock and exercise the same prescribed open-gate move."""
from hashlib import sha256
from importlib import import_module
from pathlib import Path
import csv
import sys

from fixture import Firmware, ENABLED, LATCH, TARGET, SAMPLE
from check_af import full_interval

sys.path.insert(0,str(Path(__file__).with_name("history")))


def builds(stock):
    for name in ("offline_patch","precision_v2"):
        yield name+"(4)",import_module(name).patch(stock,4)
    for v in ("3","4","5","6","61","62","63","64","65","66","67"):
        module=import_module("precision_v"+v)
        builder=module.build if hasattr(module,"build") else module.patch
        version="6."+v[1] if len(v)==2 else v
        yield "v"+version,builder(stock)
    yield "endpoint",import_module("stock_endpoint_candidate").patch(stock)
    af=import_module("stock_af_research")
    for name,flags in (("all-phase refresh",(1,0,0)),("invalid guard",(0,0,1)),("early combined",(1,1,1))):
        yield name,af.build(stock,*flags)
    gate=import_module("stock_active_gate")
    yield "active refresh",gate.build(stock,False)
    yield "active refresh + endpoint",gate.build(stock,True)
    yield "277 combined",import_module("stock_af_recovery").patch(stock)
    yield "local sample",import_module("candidate").build(stock)


def regions(stock,im):
    # Bounds for human review; each description identifies a block even when
    # a revision replaces its original function with a different helper.
    areas=[(0x5000,0x5148,"vectors/start"),(0x5148,0x51c4,"timer"),
           (0x5450,0x54c8,"target selection"),(0x5c74,0x5cf8,"service"),
           (0x5cf8,0x5dc0,"report"),(0x8858,0x8884,"startup"),
           (0x8930,0x8998,"encoder"),(0x8998,0x8a08,"speed"),
           (0x8a08,0x8a48,"arrival"),(0x8a48,0x8a94,"setter"),
           (0x8a94,0x8af0,"shutdown"),(0x8af0,0x8c30,"output"),
           (0x8c30,0x8cb4,"drive"),(0x8cb4,0x8d60,"sensor/other"),
           (0x8d60,0x8dc8,"PID"),(0x8dc8,0x8e18,"PWM")]
    changes={a+0x5000 for a,(x,y) in enumerate(zip(stock,im,strict=True)) if x!=y}
    blocks=[]
    for start,end,label in areas:
        hits={p for p in changes if start<=p<end}
        if hits:
            blocks.append(f"{label}({len(hits)})")
            changes-=hits
    if changes:
        blocks.append("other:"+",".join(map(hex,sorted(changes))))
    return " ".join(blocks)


def trace(im,cal):
    m=Firmware(im,initial=800,calibration=cal)
    m.exact_mode()
    m.command(1200)
    samples=[]
    for p in (800,850,900,1000,1100,1196,1200,1200,1200,1200):
        m.at(p)
        full_interval(m)
        samples.append((m.motor_output(),m.get(ENABLED),m.get(LATCH),
                        m.get(TARGET,2),m.get(SAMPLE,4),tuple(m.frames)))
    return samples


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization")
    stock=Path(sys.argv[1]).read_bytes()
    cal=Path(sys.argv[2]).read_bytes()
    baseline=trace(stock,cal)
    out=csv.writer(sys.stdout,lineterminator="\n")
    out.writerow(("version","sha256","changed_vs_stock","changed_blocks","first_PWM","frames_after_10_intervals","first_different_interval"))
    for name,im in builds(stock):
        assert len(stock)==len(im) and stock[0x4804:]==im[0x4804:]
        rows=trace(im,cal)
        first=next((i for i,(a,b) in enumerate(zip(baseline,rows),1) if a!=b),"identical")
        out.writerow((name,sha256(im).hexdigest(),sum(a!=b for a,b in zip(stock,im)),
                      regions(stock,im),rows[0][0],len(rows[-1][-1]),first))
