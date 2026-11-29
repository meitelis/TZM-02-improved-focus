"""Experimental persistent logger installer. Default is read-only. Uses existing dock protocol."""
import argparse
import json
from pathlib import Path
import persistent as p
import persistent_endpoint as endpoint
import persistent_marker as marker
import persistent_failure as failure
import persistent_recovery as recovery
import early_arrival as arrival
from persistent import v2
r=v2.v1.r
transport=v2.v1.transport

def detect(dev,base,candidate):
    live=r.read_range(dev,r.APP,v2.v1.relocated.READ_END)
    if live==base:return "V2",live
    if p.matches(live,candidate):return "TRACE",live
    raise ValueError("unrecognized live image; no writes")

def detect_any(dev,base,legacy,candidate,marker_image=None,failure_image=None,recovery_image=None,arrival_image=None):
    live=r.read_range(dev,r.APP,v2.v1.relocated.READ_END)
    if live==base:return "V2",live
    if arrival_image is not None and live==arrival_image:return "EARLY-ARRIVAL",live
    if recovery_image is not None and p.matches(live,recovery_image):return "TRACE-RECOVERY",live
    if failure_image is not None and p.matches(live,failure_image):return "TRACE-FAILURE",live
    if marker_image is not None and p.matches(live,marker_image):return "TRACE-MARKER",live
    if p.matches(live,candidate):return "TRACE-ENDPOINT",live
    if p.matches(live,legacy):return "TRACE",live
    raise ValueError("unrecognized live image; no writes")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup",type=Path)
    parser.add_argument("stock",type=Path)
    g=parser.add_mutually_exclusive_group()
    g.add_argument("--install",action="store_true")
    g.add_argument("--upgrade-endpoint",action="store_true")
    g.add_argument("--upgrade-marker",action="store_true")
    g.add_argument("--upgrade-failure",action="store_true")
    g.add_argument("--upgrade-recovery",action="store_true")
    g.add_argument("--upgrade-arrival",action="store_true")
    g.add_argument("--restore-v2",action="store_true")
    g.add_argument("--rearm",action="store_true")
    g.add_argument("--extract",type=Path)
    a=parser.parse_args()
    if not __debug__:parser.error("assertions required")
    prefix,_,known=v2.images(a.backup,a.stock)
    base=known[v2.NAME]
    candidate=p.build(base)
    endpoint_image=endpoint.build(base)
    marker_image=marker.build(base)
    failure_image=failure.build(base)
    recovery_image=recovery.build(base)
    arrival_image=arrival.build(base)
    import usb.util
    dev=r.cold_dock()
    try:
        kind,live=detect_any(dev,base,candidate,endpoint_image,marker_image,failure_image,recovery_image,arrival_image)
        transport.preflight(dev,prefix,live,known["stock"])
        print("PASS exact protected prefix and recognized",kind,"image")
        if a.extract:
            if not kind.startswith("TRACE"):raise ValueError("trace firmware is not installed")
            raw=live[p.LOG-p.APP:p.END-p.APP]
            with a.extract.open("xb") as f:f.write(raw)
            rows={"TRACE-RECOVERY":recovery.decode,"TRACE-FAILURE":failure.decode,"TRACE-MARKER":marker.decode,"TRACE-ENDPOINT":endpoint.decode,"TRACE":p.decode}[kind](raw)
            print(json.dumps(rows,indent=2))
            return
        if not (a.install or a.rearm or a.restore_v2 or a.upgrade_endpoint or a.upgrade_marker or a.upgrade_failure or a.upgrade_recovery or a.upgrade_arrival):
            print("Read-only; no writes.");return
        if a.install and kind!="V2":raise ValueError("use --rearm to clear a previous capture")
        if a.rearm and not kind.startswith("TRACE"):raise ValueError("no diagnostic image to rearm")
        if a.restore_v2:target=base
        elif a.upgrade_arrival:target=arrival_image
        elif a.upgrade_recovery or (a.rearm and kind=="TRACE-RECOVERY"):target=recovery_image
        elif a.upgrade_failure or (a.rearm and kind=="TRACE-FAILURE"):target=failure_image
        elif a.upgrade_marker or (a.rearm and kind=="TRACE-MARKER"):target=marker_image
        elif a.upgrade_endpoint or (a.rearm and kind=="TRACE-ENDPOINT"):target=endpoint_image
        else:target=candidate
        if target==live:
            print("Already at requested image");return
        token="RESTORE STOCK PLUS V2" if a.restore_v2 else ("INSTALL EXPERIMENTAL ARRIVAL" if a.upgrade_arrival else "INSTALL EXPERIMENTAL TRACE")
        print("Experimental early-arrival firmware; retain original backup. Physical autofocus improvement is not yet validated." if a.upgrade_arrival else "Experimental diagnostic firmware; retain original backup. Save trigger and flash timing are not hardware validated.")
        if input("Type "+token+" to program: ")!=token:
            print("Cancelled.");return
        transport.preflight(dev,prefix,live,known["stock"])
        try:transport.program(dev,prefix,target)
        except BaseException:
            print("ABORT: disconnect USB immediately; do not retry or mount on camera.")
            raise
    finally:usb.util.dispose_resources(dev)
    dev=r.cold_dock()
    try:
        transport.verify(dev,prefix,target)
        print("PASS full readback",p.digest(target))
    finally:usb.util.dispose_resources(dev)

if __name__=="__main__":main()
