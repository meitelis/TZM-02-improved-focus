"""Read-only default. Install or restore known exact stock-derived images via libusb."""
import argparse,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'gate-fix'),str(root/'extended-af'),str(root/'candidate')]
import install_relocated as transport
import relocated_build as failed
import stock_restore_v2 as r
import gate_build as gate
import protocol_build as protocol

def images(folder,stock_path,extra_path):
    prefix,app=r.inputs(folder,stock_path);extra=extra_path.read_bytes()
    return prefix,{'stock':app+extra,'failed extended v1':failed.build(app,extra),'gate-only':gate.build(app,extra),'protocol retry':protocol.build(app,extra)}

def detect(dev,known):
    live=r.read_range(dev,r.APP,protocol.END)
    for name,expected in known.items():
        if live==expected:return name,expected
    raise ValueError('unsupported live image; no programming')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('backup',type=Path);p.add_argument('stock',type=Path);p.add_argument('extra',type=Path)
    g=p.add_mutually_exclusive_group();g.add_argument('--install',action='store_true');g.add_argument('--restore',action='store_true')
    a=p.parse_args();prefix,known=images(a.backup,a.stock,a.extra);original=known['stock']
    import usb.util
    print('Protocol retry candidate:',protocol.EXPECTED)
    dev=r.cold_dock()
    try:
        name,source=detect(dev,known);transport.preflight(dev,prefix,source,original)
        print('PASS: exact live image, factory prefix and full extra flash verified. Live:',name)
        if not (a.install or a.restore):print('Read-only. No writes.');return
        target=original if a.restore else known['protocol retry']
        if source==target:print('Already at requested image; no writes.');return
        token='RESTORE STOCK' if a.restore else 'INSTALL PROTOCOL FIX'
        if input('Type '+token+' to program: ')!=token:print('Cancelled');return
        transport.preflight(dev,prefix,source,original)
        try:transport.program(dev,prefix,target)
        except BaseException:
            print('ABORT: disconnect USB immediately. Do not retry packets or mount the adapter.',flush=True);raise
    finally:usb.util.dispose_resources(dev)
    dev=r.cold_dock()
    try:
        transport.verify(dev,prefix,target)
        print('PASS: full 0x0000–0x14000 flash readback verified. SHA256:',protocol.sha(target))
    finally:usb.util.dispose_resources(dev)
if __name__=='__main__':main()
