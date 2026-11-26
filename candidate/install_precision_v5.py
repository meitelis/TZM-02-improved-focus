"""Install the exact experimental v5 over verified v4 or stock; read-only by default."""
import argparse
from pathlib import Path
import stock_restore_v2 as recovery
import precision_v4 as v4
import precision_v5 as v5

def validated_images(backup,stock_path,candidate_path):
    prefix,original=recovery.inputs(backup,stock_path)
    stock=stock_path.read_bytes()
    prior=v4.patch(stock)
    candidate=candidate_path.read_bytes()
    if v5.digest(prior)!=v5.V4_SHA or candidate!=v5.patch(stock) or v5.digest(candidate)!=v5.V5_SHA:
        raise ValueError('unexpected candidate or v4 baseline')
    tail=original[20500:]
    return prefix,original,prior+tail,candidate+tail

def check_live(dev,prefix,stock,prior):
    live=recovery.read_range(dev,recovery.APP,recovery.END)
    if live not in (stock,prior):
        raise ValueError('installed application is neither verified stock nor verified v4')
    recovery.preflight(dev,prefix,live)
    return live

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('backup',type=Path);p.add_argument('stock',type=Path);p.add_argument('candidate',type=Path)
    p.add_argument('--install',action='store_true');a=p.parse_args()
    prefix,stock,prior,candidate=validated_images(a.backup,a.stock,a.candidate)
    import usb.util
    dev=recovery.cold_dock()
    try:
        live=check_live(dev,prefix,stock,prior)
        print('PASS: protected prefix, verified installed application and pinned v5')
        if not a.install:
            print('Read-only preflight; no programming reports sent.');return
        if input('Type INSTALL PRECISION V5 to program experimental firmware: ')!='INSTALL PRECISION V5':
            print('Cancelled without programming.');return
        if check_live(dev,prefix,stock,prior)!=live:raise ValueError('live application changed during confirmation')
        try:recovery.program_stock(dev,prefix,candidate)
        except BaseException:
            print('ABORT: unplug USB immediately. Do not retry packets or mount the adapter on a camera. Recovery required.',flush=True);raise
    finally:usb.util.dispose_resources(dev)
    print('All reports acknowledged; physical reset required before verification.')
    dev=recovery.cold_dock()
    try:
        if recovery.read_range(dev,0,recovery.APP)!=prefix:
            raise ValueError('PROTECTED PREFIX MISMATCH: do not mount or write again; investigate')
        if recovery.read_range(dev,recovery.APP,recovery.END)!=candidate:
            raise ValueError('APPLICATION MISMATCH: do not mount; stock recovery required')
        print('PASS: Precision v5 and protected bytes verified after cold reconnect')
        print('Experimental: monitor for stalling, hunting and timeout. Optical performance unverified.')
    finally:usb.util.dispose_resources(dev)
if __name__=='__main__':main()
