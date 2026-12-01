"""Fixed-row probe installation, read-only unless explicitly selected.

Requires exact full physical backup. The USB updater still writes only its
previously verified lower extent. Upper erase/program is performed only by
the separate camera-powered probes, never by USB.
"""
import argparse,json,sys
from pathlib import Path
from build_probe import ROOT,ROW,CAPACITY,PATTERN,EXPECTED,base_images,apply,sha
import dock
from install import DEFAULT_BACKUP,DEFAULT_STOCK
sys.path.insert(0,str(ROOT/"research"))
from full_flash_audit import scan,BASE,geometry
from read_nvm_config import decode,USER_ROW

BUNDLE=ROOT/"release"/"upper-probe.json"
def load(backup,stock,dump):
    prefix,base,original=base_images(backup,stock)
    if dump!=original or sha(dump)!=EXPECTED:raise ValueError("not exact original full backup")
    spec=json.loads(BUNDLE.read_text())
    if spec["format"]!=1:raise ValueError("unsupported manifest")
    images={"original":base}
    for name in ("write","clear"):
        image=apply(base,spec[name])
        if sha(image)!=spec[name]["image_sha256"]:raise ValueError("manifest mismatch")
        images[name]=image
    return prefix,images,original

def classify(live,prefix,images,original):
    if len(live)!=CAPACITY or live[:dock.APP]!=prefix or live[dock.READ_END:ROW]!=original[dock.READ_END:ROW] or live[ROW+256:]!=original[ROW+256:]:
        raise ValueError("full protected/outside-row comparison failed")
    lower=live[dock.APP:dock.READ_END]
    name=next((k for k,v in images.items() if v==lower),None)
    if name is None:raise ValueError("unknown lower image")
    row=live[ROW:ROW+256]
    state="erased" if row==b"\xff"*256 else "pattern" if row==PATTERN else "other"
    if name=="original" and state!="erased":raise ValueError("occupied test row with original firmware; refuse")
    return name,state

def read_all(dev):
    g=geometry(dev)
    if g["lock"]!="0xffff" or g["param"]!="0x30800":raise ValueError("unexpected runtime NVM geometry/lock")
    a=scan(dev,BASE);b=scan(dev,0,True)
    if a!=b:raise ValueError("full reads disagree")
    p=dock.read_request(USER_ROW)
    f=dock.exchange(dev,p)
    if f!=dock.exchange(dev,p) or f[:8]!=bytes.fromhex("ffc7e0d85dfcffff"):
        raise ValueError("user configuration differs from verified specimen")
    if geometry(dev)!=g:raise ValueError("geometry changed")
    return a

def transition(name,state,action):
    if action=="write":
        if name!="original" or state!="erased":raise ValueError("write probe requires exact original and erased test row")
        return "write"
    if action=="clear":
        if name!="write":raise ValueError("cleanup requires the exact write probe")
        return "clear"
    if action=="restore":
        if name not in ("write","clear") or state!="erased":raise ValueError("restore requires erased upper row")
        return "original"
    raise ValueError("unknown action")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--backup",type=Path,default=DEFAULT_BACKUP)
    p.add_argument("--stock",type=Path,default=DEFAULT_STOCK)
    p.add_argument("--dump",type=Path,required=True)
    g=p.add_mutually_exclusive_group()
    g.add_argument("--stage-write",action="store_true")
    g.add_argument("--stage-clear",action="store_true")
    g.add_argument("--restore",action="store_true")
    g.add_argument("--check-image",action="store_true")
    a=p.parse_args()
    if not __debug__:p.error("assertions required")
    prefix,images,original=load(a.backup,a.stock,a.dump.read_bytes())
    for name,image in images.items():print(name,sha(image))
    if a.check_image:return
    import usb.util
    dev=dock.cold_dock()
    action="write" if a.stage_write else "clear" if a.stage_clear else "restore" if a.restore else None
    try:
        live=read_all(dev);name,state=classify(live,prefix,images,original)
        print("PASS dual full reads and unchanged outside-row bytes:",name,state)
        print("Row SHA-256:",sha(live[ROW:ROW+256]),"Full SHA-256:",sha(live))
        if not action:return
        target=transition(name,state,action)
        token={"write":"INSTALL UPPER ROW WRITE PROBE","clear":"INSTALL UPPER ROW CLEAR PROBE","original":"RESTORE ORIGINAL EARLY ARRIVAL"}[target]
        if input("Type "+token+" to program: ")!=token:print("Cancelled");return
        # The new upper row is never sent as updater data. Recheck all bytes,
        # then use the exact legacy metadata preflight as the last operation.
        if read_all(dev)!=live:raise ValueError("device changed after confirmation")
        dock.full_preflight(dev,prefix,images[name],images["original"])
        try:dock.program(dev,prefix,images[target])
        except BaseException:
            print("ABORT: disconnect USB, do not mount or retry blindly",flush=True);raise
    finally:usb.util.dispose_resources(dev)
    dev=dock.cold_dock()
    try:
        result=read_all(dev)
        expected=prefix+images[target]+live[dock.READ_END:]
        if result!=expected:raise ValueError("full post-install readback mismatch; do not mount")
        print("PASS full physical readback:",target,sha(result))
        if target=="original" and result!=original:raise ValueError("original restoration mismatch")
    finally:usb.util.dispose_resources(dev)
if __name__=="__main__":main()
