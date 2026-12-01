"""Install and verify Early Arrival 2.0, export the journal, or restore a known image."""
import argparse
import json
from pathlib import Path
import sys
from build_candidate import ROOT, apply, dock, firmware
from journal import START, SIZE, decode
from install import DEFAULT_BACKUP, DEFAULT_STOCK
sys.path.insert(0, str(ROOT/"upper_probe"))
from install_probe import load as load_probe, read_all
from build_probe import EXPECTED
sys.path.insert(0,str(ROOT/"clean"))
from build_clean import apply as apply_clean

BUNDLES = {"early2": ("early2.json","4d28fe187f96e7bbbd8bd6dc506ee428c6e615bed883ada5086e41e9313953ea"),
           "clear": ("early2-clear.json","d3b9937608c02fe523e1bdecfb58a6cd4e94dd913ade685cc245c94ebf420ecd")}
# Full physical readbacks with the original 256-byte pattern still in row zero.
PROBE_PATTERN_SHA = {
    "probe-write": "388b4e7c215d85495feb82152773b578afc18aff1c5d5ea2d356328bdb6cc268",
    "probe-clear": "ae42bc2972357d844ff1240846bf0ca834ddf200052d7a030d1e0bc150e2fa5d",
}

def load(backup, stock, original):
    prefix, images = firmware.images(backup, stock)
    if (dock.digest(original)!=EXPECTED or original[:dock.READ_END]!=prefix+images["early-arrival"]
            or len(original)!=0x20000):
        raise ValueError("the verified full Early Arrival backup is required")
    for name,(filename,digest) in BUNDLES.items():
        spec=json.loads((ROOT/"release"/filename).read_text())
        image=apply(images,spec,maintenance=name=="clear")
        if dock.digest(image)!=digest or spec["image_sha256"]!=digest:
            raise ValueError("pinned patch digest mismatch")
        images[name]=image
    clean_spec=json.loads((ROOT/"release"/"early2-clean.json").read_text())
    for name,custom,digest in (("clean",False,"8b7551cf338769f1668c76beba9cc2886cf02840bfb47643f069bb3e82f7b7de"),
                               ("clean-custom",True,"0e64e88334dfa372b5f943257ba89c8b6752b7caa45f46d11b7873a3c3c3db32")):
        image=apply_clean(images["stock"],clean_spec,custom)
        if dock.digest(image)!=digest or clean_spec["custom_sha256" if custom else "image_sha256"]!=digest:
            raise ValueError("pinned clean image digest mismatch")
        images[name]=image
    del images["v2"]
    _, probes, _ = load_probe(backup, stock, original)
    images["probe-write"] = probes["write"]
    images["probe-clear"] = probes["clear"]
    return prefix, images

def classify(live, original, images):
    if (len(live)!=len(original) or live[:dock.APP]!=original[:dock.APP]
            or live[dock.READ_END:START]!=original[dock.READ_END:START]
            or live[START+SIZE:]!=original[START+SIZE:]):
        raise ValueError("protected or outside-journal bytes differ")
    image=live[dock.APP:dock.READ_END]
    name=next((k for k,v in images.items() if v==image),None)
    if name is None:
        raise ValueError("unknown installed image")
    journal=live[START:START+SIZE]
    if name in PROBE_PATTERN_SHA:
        if name == "probe-clear" and journal == b"\xff"*SIZE:
            return name,journal
        if dock.digest(live) != PROBE_PATTERN_SHA[name]:
            raise ValueError(f"{name} differs from its verified full probe-pattern readback")
    if name in ("early-arrival","stock") and journal!=b"\xff"*SIZE:
        raise ValueError("expected an erased journal on this image")
    return name,journal

def choose(name, journal, action):
    empty=journal==b"\xff"*SIZE
    if action in ("install-clean","install-clean-stock-profiles") and (name in ("probe-write","probe-clear","early2","clean","clean-custom") or empty):
        return "clean-custom" if action=="install-clean" else "clean"
    if name in ("probe-write","probe-clear"):
        if action=="install":
            return "early2"
        raise ValueError("use --install for a direct upgrade from the recognized probe")
    if action=="install" and name in ("stock","early-arrival","early2","clear","clean","clean-custom") and (name in ("early2","clean","clean-custom") or empty):
        return "early2"
    if action=="reinstall" and name in ("early2","clean","clean-custom"):
        return name
    if action=="clear" and name in ("early2","clean","clean-custom") and not empty:
        return "clear"
    if empty and action in ("restore-early-arrival","restore-stock"):
        return "early-arrival" if action=="restore-early-arrival" else "stock"
    raise ValueError("transition unavailable; populated journals require --stage-clear and an erased readback before restoration")

def save(path,data):
    with path.open("xb") as f:
        f.write(data)
    if path.read_bytes()!=data:
        raise OSError("saved journal does not match readback")
    print("Saved",path,dock.digest(data))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dump",type=Path,required=True)
    p.add_argument("--backup",type=Path,default=DEFAULT_BACKUP)
    p.add_argument("--stock",type=Path,default=DEFAULT_STOCK)
    g=p.add_mutually_exclusive_group()
    for flag in ("install","install-clean","install-clean-stock-profiles","reinstall","restore-early-arrival","restore-stock","check-image"):
        g.add_argument("--"+flag,dest="action",action="store_const",const=flag)
    g.add_argument("--extract",type=Path,metavar="NEW_BIN")
    g.add_argument("--stage-clear",type=Path,metavar="NEW_BACKUP_BIN")
    a=p.parse_args()
    if not __debug__: p.error("assertions required")
    original=a.dump.read_bytes()
    prefix,images=load(a.backup,a.stock,original)
    if a.action=="check-image":
        print("PASS offline baseline and pinned payloads; clean custom",dock.digest(images["clean-custom"]))
        return
    import usb.util
    dev=dock.cold_dock()
    try:
        live=read_all(dev)
        name,journal=classify(live,original,images)
        used=sum(journal[i:i+256]!=b"\xff"*256 for i in range(0,SIZE,256))
        print(f"PASS dual full reads: {name}, {used}/128 rows occupied")
        if a.extract:
            save(a.extract,journal)
            for row in decode(journal):
                print(json.dumps(row))
            return
        action="clear" if a.stage_clear else a.action
        if not action: return
        target=choose(name,journal,action)
        if target==name and action!="reinstall":
            print("Already installed")
            return
        if a.stage_clear: save(a.stage_clear,journal)
        token=action.upper().replace("-"," ")
        if input("Type "+token+" to proceed: ")!=token:
            print("Cancelled")
            return
        if read_all(dev)!=live: raise ValueError("device changed after confirmation")
        dock.full_preflight(dev,prefix,images[name],images["stock"])
        try:
            dock.program(dev,prefix,images[target])
        except BaseException:
            print("Programming interrupted. Disconnect USB and retain the output for diagnosis.")
            raise
    finally:
        usb.util.dispose_resources(dev)
    dev=dock.cold_dock()
    try:
        expected=prefix+images[target]+live[dock.READ_END:]
        if read_all(dev)!=expected:
            raise ValueError("post-write full readback mismatch; do not mount")
        print("PASS full physical readback:",target,dock.digest(expected))
    finally:
        usb.util.dispose_resources(dev)

if __name__=="__main__":
    main()
