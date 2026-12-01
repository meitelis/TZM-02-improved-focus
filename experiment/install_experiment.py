"""Logged service guard. Default: read-only; exact image recognition and protected rollback."""
import argparse,json,sys
from pathlib import Path
from build_trace import ROOT,LOG,END,SIZE,apply,decode,sha
sys.path.insert(0,str(ROOT))
import dock
from install import images_with_guard,DEFAULT_BACKUP,DEFAULT_STOCK
BUNDLE=ROOT/"release"/"logged-service-guard.json"
QUALIFIED_IMAGE_SHA="104f26d19d9b7cde6fa062086d75375b25c4ce181ba7c5466ed474ddf913d83a"
QUALIFIED_CODE_SHA="ee1a910f1d076faadc09369064a0dbf00de052866bbded6a9e5df1b7a177eefe"
OLD_LOG=0xfc00
BASELINE_LOG=0xfd00
BASELINE_SHA="fb52fa83d016a472cdffef0c2a70b31cc736a16a9f2737c292bb149bc5c3a695"
def normalized(live,start):
    return live[:start-dock.APP]+b"\xff"*(END-start)+live[END-dock.APP:]
def detect_image(live,images,candidate,legacy):
    if len(live)!=dock.READ_END-dock.APP:raise ValueError("unexpected live image extent")
    for name,image in images.items():
        if live==image:return name
    if normalized(live,LOG)==candidate:return "experiment"
    if sha(normalized(live,BASELINE_LOG))==BASELINE_SHA:return "diagnostic"
    match=sha(normalized(live,OLD_LOG))
    for name,digest in legacy.items():
        if match==digest:return name
    raise ValueError("Unrecognized live image; no programming allowed")
def preserve(live,kind):
    if kind=="experiment":start=LOG
    elif kind=="diagnostic":start=BASELINE_LOG
    elif kind.startswith("legacy-"):start=OLD_LOG
    else:return
    raw=live[start-dock.APP:END-dock.APP]
    if raw==b"\xff"*len(raw):return
    p=Path.cwd()/("preserved-"+kind+"-"+sha(raw)[:16]+".bin")
    if p.exists():
        if p.read_bytes()!=raw:raise ValueError("existing preserved capture mismatch")
    else:
        with p.open("xb") as f:f.write(raw)
    print("Preserved prior capture:",p)
def load(backup,stock):
    prefix,images=images_with_guard(backup,stock)
    spec=json.loads(BUNDLE.read_text(encoding="utf-8"))
    if spec.get("image_sha256")!=QUALIFIED_IMAGE_SHA or spec.get("code_sha256")!=QUALIFIED_CODE_SHA:
        raise ValueError("unqualified release manifest")
    candidate=apply(images["stock"],spec)
    if sha(candidate)!=spec["image_sha256"]:raise ValueError("candidate SHA-256 mismatch")
    legacy=spec["legacy_hashes"]
    if not legacy or any(not k.startswith("legacy-") or len(v)!=64 for k,v in legacy.items()):raise ValueError("invalid legacy hashes")
    return prefix,images,candidate,legacy
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--backup",type=Path,default=DEFAULT_BACKUP)
    p.add_argument("--stock",type=Path,default=DEFAULT_STOCK)
    g=p.add_mutually_exclusive_group()
    g.add_argument("--install",action="store_true")
    g.add_argument("--rearm",action="store_true")
    g.add_argument("--extract",type=Path)
    g.add_argument("--restore-stock",action="store_true")
    g.add_argument("--restore-v2",action="store_true")
    g.add_argument("--restore-early-arrival",action="store_true")
    g.add_argument("--restore-feedback-guard",action="store_true")
    g.add_argument("--check-image",action="store_true")
    a=p.parse_args()
    if not __debug__:p.error("Assertions required")
    prefix,images,candidate,legacy=load(a.backup,a.stock)
    print("Logged service guard SHA-256:",sha(candidate))
    if a.check_image:return
    import usb.util
    dev=dock.cold_dock()
    try:
        live=dock.read_range(dev,dock.APP,dock.READ_END)
        kind=detect_image(live,images,candidate,legacy)
        dock.full_preflight(dev,prefix,live,images["stock"])
        print("PASS exact protected prefix and recognized",kind,"image")
        if a.extract:
            if kind!="experiment":raise ValueError("Logged service guard not installed")
            raw=live[LOG-dock.APP:END-dock.APP]
            with a.extract.open("xb") as f:f.write(raw)
            print(json.dumps(decode(raw),indent=2));return
        if not (a.install or a.rearm or a.restore_stock or a.restore_v2 or a.restore_early_arrival or a.restore_feedback_guard):
            print("Read-only; no writes");return
        if a.rearm and kind!="experiment":raise ValueError("No experiment to rearm")
        if a.install and kind=="experiment" and live!=candidate:raise ValueError("Use --rearm to preserve and clear previous capture")
        name="stock" if a.restore_stock else "v2" if a.restore_v2 else "early-arrival" if a.restore_early_arrival else "feedback-guard" if a.restore_feedback_guard else "experiment"
        target=candidate if name=="experiment" else images[name]
        if target==live:
            print("Already at requested image");return
        token={"stock":"RESTORE STOCK","v2":"RESTORE STOCK PLUS V2","early-arrival":"RESTORE EARLY ARRIVAL",
               "feedback-guard":"RESTORE FEEDBACK GUARD","experiment":"INSTALL LOGGED SERVICE GUARD"}[name]
        print("Experimental due-service feedback guard only; stock arrival, request, motor power and capability policy.")
        print("Physical timing and autofocus are not qualified; retain verified backup.")
        if input("Type "+token+" to program: ")!=token:
            print("Cancelled");return
        preserve(live,kind)
        dock.full_preflight(dev,prefix,live,images["stock"])
        try:dock.program(dev,prefix,target)
        except BaseException:
            print("ABORT: disconnect USB immediately; do not retry or mount on camera.",flush=True)
            raise
    finally:usb.util.dispose_resources(dev)
    dev=dock.cold_dock()
    try:
        dock.verify(dev,prefix,target)
        print("PASS full readback",sha(target))
    finally:usb.util.dispose_resources(dev)
if __name__=="__main__":main()
