"""Install the pinned AF-feedback experiment, or restore stock. USB read-only by default."""
import argparse
from pathlib import Path
import stock_restore_v2 as recovery
from af_precision import build, EXPECTED

def images(backup, stock_path):
    prefix, original = recovery.inputs(backup, stock_path)
    stock = stock_path.read_bytes()
    return prefix, original, build(stock) + original[len(stock):]

def verify(dev, prefix, image):
    if recovery.read_range(dev, 0, recovery.APP) != prefix:
        raise ValueError('protected flash differs; do not mount or retry')
    if recovery.read_range(dev, recovery.APP, recovery.END) != image:
        raise ValueError('application differs; do not mount; stock recovery required')

def transfer(dev, prefix, source, target):
    recovery.preflight(dev, prefix, source)
    recovery.program_stock(dev, prefix, target)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('backup', type=Path)
    p.add_argument('stock', type=Path)
    group = p.add_mutually_exclusive_group()
    group.add_argument('--install', action='store_true')
    group.add_argument('--restore', action='store_true')
    p.add_argument('--libusb', action='store_true', help='use previously verified libusb transport if already installed')
    a = p.parse_args()
    prefix, original, candidate = images(a.backup, a.stock)
    source,target = (candidate,original) if a.restore else (original,candidate)
    if a.libusb:
        import usb.util
        dock, close = recovery.cold_dock, usb.util.dispose_resources
    else:
        import stock_endpoint_hid as hid
        dock, close = hid.cold_dock, lambda d:d.close()
    print('Experimental image SHA256:', EXPECTED)
    print('Optical performance is not hardware-validated.')
    dev = dock()
    try:
        recovery.preflight(dev, prefix, source)
        print('PASS: exact application, protected prefix and metadata tail')
        if not (a.install or a.restore):
            print('Read-only preflight; no flash programming.'); return
        token = 'RESTORE STOCK' if a.restore else 'INSTALL AF PRECISION TEST'
        if input('Type '+token+' to program: ') != token:
            print('Cancelled without programming.'); return
        try:
            transfer(dev,prefix,source,target)
        except BaseException:
            print('ABORT: disconnect USB immediately. Do not retry packets or mount the adapter.',flush=True)
            raise
    finally:
        close(dev)
    dev = dock()
    try:
        verify(dev,prefix,target)
        print('PASS: complete application and protected flash verified after cold reconnect')
    finally:
        close(dev)

if __name__ == '__main__':
    main()
