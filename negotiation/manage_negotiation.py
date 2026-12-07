"""Install the qualified candidate or restore clean-custom, preserving the journal."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"early2"))
import manage as baseline
from build_negotiation import apply,dock
from journal_negotiation import decode,START,SIZE
BUNDLE=ROOT/"release/negotiation.json"
def load(backup,stock,original,bundle=BUNDLE):
    prefix,images=baseline.load(backup,stock,original)
    spec=json.loads(bundle.read_text())
    image=apply(images["stock"],spec)
    if dock.digest(image)!=spec["image_sha256"]:raise ValueError("candidate digest mismatch")
    images["negotiation"]=image
    return prefix,images
def main():
    p=argparse.ArgumentParser(description="New Arrival 3.0 — guarded installation, extraction and restoration")
    p.add_argument("--dump",type=Path,required=True)
    p.add_argument("--backup",type=Path,default=baseline.DEFAULT_BACKUP)
    p.add_argument("--stock",type=Path,default=baseline.DEFAULT_STOCK)
    g=p.add_mutually_exclusive_group()
    for flag in ("install","restore-clean","check-image"):
        g.add_argument("--"+flag,dest="action",action="store_const",const=flag)
    g.add_argument("--extract",type=Path)
    a=p.parse_args()
    if not __debug__:p.error("assertions required")
    original=a.dump.read_bytes()
    prefix,images=load(a.backup,a.stock,original)
    if a.action=="check-image":
        print("PASS offline pinned candidate",dock.digest(images["negotiation"]));return
    import usb.util
    dev=dock.cold_dock()
    try:
        live=baseline.read_all(dev)
        name,journal=baseline.classify(live,original,images)
        used=sum(journal[i:i+256]!=b"\xff"*256 for i in range(0,SIZE,256))
        print(f"PASS dual full reads: {name}, {used}/128 rows occupied")
        if a.extract:
            baseline.save(a.extract,journal)
            for row in decode(journal):print(json.dumps(row))
            return
        if not a.action:return
        if name not in ("clean","clean-custom","early2","negotiation"):
            raise ValueError("install or rollback requires a recognized 2.0 image")
        target="negotiation" if a.action=="install" else "clean-custom"
        if target==name:print("Already installed");return
        if target=="negotiation" and used==128:raise ValueError("journal full; archive and clear using the existing clean maintenance path")
        token=a.action.upper().replace("-"," ")
        if input("Type "+token+" to proceed: ")!=token:print("Cancelled");return
        if baseline.read_all(dev)!=live:raise ValueError("device changed after confirmation")
        dock.full_preflight(dev,prefix,images[name],images["stock"])
        try:dock.program(dev,prefix,images[target])
        except BaseException:
            print("Programming interrupted; disconnect and retain the output. Do not mount.");raise
    finally:usb.util.dispose_resources(dev)
    dev=dock.cold_dock()
    try:
        expected=prefix+images[target]+live[dock.READ_END:]
        if baseline.read_all(dev)!=expected:raise ValueError("full post-write mismatch; do not mount")
        print("PASS full physical readback:",target,dock.digest(expected))
    finally:usb.util.dispose_resources(dev)
if __name__=="__main__":main()
