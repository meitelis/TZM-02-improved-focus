"""Install Feedback Guard, restore Early Arrival or factory firmware. Read-only by default."""
import argparse
from pathlib import Path
import dock
import firmware
import guard_build
import json

ROOT = Path(__file__).resolve().parent
DEFAULT_BACKUP = ROOT/"specimens"/"TZM02-backup-20261126-165713"
DEFAULT_STOCK = ROOT/"specimens"/"TZM-02-VER-1-3-0.bin"

GUARD_SHA = "7a2f8b16a471b6f2f76879312fff3ae9f3aa5ec7de306453831ea851caa0bb4a"
GUARD_BUNDLE = ROOT/"release"/"feedback-guard.json"

def images_with_guard(backup,stock):
    prefix,images=firmware.images(backup,stock)
    spec=json.loads(GUARD_BUNDLE.read_text(encoding="utf-8"))
    if spec.get("format")!=1 or spec.get("image_sha256")!=GUARD_SHA:
        raise ValueError("Unqualified Feedback Guard bundle")
    candidate_prefix,candidate=guard_build.apply(
        backup,stock,{name:bytes.fromhex(code) for name,code in spec["patches"].items()})
    if candidate_prefix!=prefix or dock.digest(candidate)!=GUARD_SHA:
        raise ValueError("Feedback Guard image verification failed")
    images["feedback-guard"]=candidate
    return prefix,images

def detect(dev, images):
    live = dock.read_range(dev, dock.APP, dock.READ_END)
    for name, image in images.items():
        if live == image:
            return name, live
    raise ValueError("Unsupported live firmware; no programming allowed")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup",type=Path,default=DEFAULT_BACKUP)
    parser.add_argument("--stock",type=Path,default=DEFAULT_STOCK)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--install-guard",action="store_true",help="install qualified experimental Feedback Guard")
    group.add_argument("--install","--restore-early-arrival",dest="install",action="store_true",help="install or restore Early Arrival")
    group.add_argument("--restore-stock",action="store_true",help="restore verified factory 1.3.0")
    group.add_argument("--restore-v2",action="store_true",help="restore Stock Plus V2")
    group.add_argument("--check-image",action="store_true",help="build and print image hash without USB")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Assertions must remain enabled")
    prefix, images = images_with_guard(args.backup,args.stock)
    print("Early Arrival SHA-256:",dock.digest(images["early-arrival"]))
    print("Feedback Guard SHA-256:",dock.digest(images["feedback-guard"]))
    if args.check_image:
        return
    import usb.util
    dev = dock.cold_dock()
    try:
        kind, live = detect(dev,images)
        dock.full_preflight(dev,prefix,live,images["stock"])
        print("PASS exact protected prefix and recognized",kind,"image")
        if not (args.install or args.install_guard or args.restore_stock or args.restore_v2):
            print("Read-only; no writes.")
            return
        target_name = "stock" if args.restore_stock else "v2" if args.restore_v2 else "feedback-guard" if args.install_guard else "early-arrival"
        target = images[target_name]
        if target == live:
            print("Already at requested image; no writes.")
            return
        token = {"stock":"RESTORE STOCK","v2":"RESTORE STOCK PLUS V2","early-arrival":"INSTALL EARLY ARRIVAL","feedback-guard":"INSTALL FEEDBACK GUARD"}[target_name]
        print("Retain your verified factory backup. Experimental firmware is not vendor-supported.")
        if input("Type "+token+" to program: ") != token:
            print("Cancelled.")
            return
        dock.full_preflight(dev,prefix,live,images["stock"])
        try:
            dock.program(dev,prefix,target)
        except BaseException:
            print("ABORT: disconnect USB immediately. Do not retry or mount on camera.",flush=True)
            raise
    finally:
        usb.util.dispose_resources(dev)
    dev = dock.cold_dock()
    try:
        dock.verify(dev,prefix,target)
        print("PASS full readback",dock.digest(target))
    finally:
        usb.util.dispose_resources(dev)

if __name__ == "__main__":
    main()
