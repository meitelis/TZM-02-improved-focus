"""Explicit installer for the exact experimental Precision v4 image.

Requires the original private backup, pinned stock firmware and a byte-exact
candidate. Uses the stock-proven programming sequence. No writes by default.
Stock reprogramming/readback succeeded on the user's actual adapter; custom
firmware execution, camera operation and rollback from it are untested.
"""
import argparse
from pathlib import Path
import stock_restore_v2 as recovery

CANDIDATE_SHA = 'db7255e75cfbb95639eaded0ae3f1903a90375c9dab1f06e4567c1be1a1586d8'
SIZE = 20500

def validated_images(backup, stock, candidate):
    prefix, original = recovery.inputs(backup, stock)
    image = candidate.read_bytes()
    if len(image) != SIZE or recovery.digest(image) != CANDIDATE_SHA:
        raise ValueError('not the exact tested Precision v4 image')
    # Preserve the device's original bytes outside the supplied application.
    padded = image + original[SIZE:]
    if len(padded) != recovery.END - recovery.APP:
        raise ValueError('unexpected padded application size')
    if sum(a != b for a,b in zip(original,padded)) != 264:
        raise ValueError('unexpected candidate difference count')
    return prefix, original, padded

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('backup', type=Path)
    parser.add_argument('stock', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--install', action='store_true', help='authorize experimental image programming after typed confirmation')
    args = parser.parse_args()
    prefix, original, candidate = validated_images(args.backup,args.stock,args.candidate)
    import usb.util
    dev = recovery.cold_dock()
    try:
        # Installation is only permitted over the byte-exact backed-up stock.
        recovery.preflight(dev,prefix,original)
        print('PASS: protected prefix, installed stock, metadata-tail and pinned Precision v4')
        print('Plan: 1 metadata start packet plus', len(candidate)//recovery.PAGE, 'application pages')
        if not args.install:
            print('Read-only preflight complete; no programming reports sent.')
            return
        if input('Type INSTALL PRECISION V4 to program experimental firmware: ') != 'INSTALL PRECISION V4':
            print('Cancelled without programming.')
            return
        recovery.preflight(dev,prefix,original)
        try:
            # Despite its name, program_stock is the generic packet writer.
            # Only the exact validated candidate above can reach this call.
            recovery.program_stock(dev,prefix,candidate)
        except BaseException:
            print('ABORT: unplug USB immediately. Do not retry packets or mount the adapter on a camera. Recovery required.',flush=True)
            raise
    finally:
        usb.util.dispose_resources(dev)
    print('All reports acknowledged (not verified). A physical reset is mandatory before reading.')
    dev = recovery.cold_dock()
    try:
        actual_prefix = recovery.read_range(dev,0,recovery.APP)
        actual_app = recovery.read_range(dev,recovery.APP,recovery.END)
        if actual_prefix != prefix:
            raise ValueError('PROTECTED PREFIX MISMATCH: do not mount or write again; investigate')
        if actual_app != candidate:
            raise ValueError('APPLICATION MISMATCH: do not mount; stock recovery required')
        print('PASS: Precision v4 and all backed-up protected bytes verified after cold reconnect')
        print('Experimental firmware only: optical performance and camera behavior remain unverified.')
    finally:
        usb.util.dispose_resources(dev)

if __name__ == '__main__':
    main()
