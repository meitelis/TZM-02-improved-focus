"""Install or restore the isolated two-byte stock 1.3 endpoint candidate.
No writes unless explicit switch, exact backup, exact live image and typed confirmation.
Native HID has not been tested on physical Windows hardware.
"""
import argparse
from pathlib import Path
import stock_restore_v2 as recovery
from stock_endpoint_candidate import patch, EXPECTED
import stock_endpoint_hid as hid


def images(backup,stock_path):
    prefix,original=recovery.inputs(backup,stock_path)
    stock=stock_path.read_bytes()
    candidate=patch(stock)+original[len(stock):]
    return prefix,original,candidate


def verify(dev,prefix,image):
    if recovery.read_range(dev,0,recovery.APP)!=prefix:
        raise ValueError('protected flash differs; no further writes')
    if recovery.read_range(dev,recovery.APP,recovery.END)!=image:
        raise ValueError('application differs; no further writes')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('backup',type=Path);p.add_argument('stock',type=Path)
    g=p.add_mutually_exclusive_group();g.add_argument('--install',action='store_true');g.add_argument('--restore',action='store_true')
    p.add_argument('--libusb',action='store_true',help='use previously verified libusb driver instead of Windows HID')
    a=p.parse_args();prefix,original,candidate=images(a.backup,a.stock)
    source,target=(candidate,original) if a.restore else (original,candidate)
    print('Pinned experimental image SHA256:',EXPECTED)
    print('Only two application bytes differ. Physical AF recovery unverified.')
    if a.libusb:
        import usb.util
        dock=recovery.cold_dock;close=usb.util.dispose_resources
    else:
        dock=hid.cold_dock;close=lambda d:d.close()
    dev=dock()
    try:
        recovery.preflight(dev,prefix,source)
        print('PASS: exact live image, protected prefix and metadata tail')
        if not (a.install or a.restore):
            print('Read-only preflight; no flash programming.');return
        token='RESTORE STOCK' if a.restore else 'INSTALL ENDPOINT TEST'
        if input('Type '+token+' to program: ')!=token:
            print('Cancelled without programming.');return
        recovery.preflight(dev,prefix,source)
        try:recovery.program_stock(dev,prefix,target)
        except BaseException:
            print('ABORT: disconnect USB immediately. Do not retry packets or mount the adapter.',flush=True);raise
    finally:close(dev)
    print('Cold reconnect required to verify.')
    dev=dock()
    try:
        verify(dev,prefix,target)
        print('PASS: complete application and protected flash verified after cold reconnect')
    finally:close(dev)

if __name__=='__main__':main()
