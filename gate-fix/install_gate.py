"""Read-only default. Install gate-only fix from exact stock or exact failed v1, or restore stock."""
import argparse,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'extended-af'),str(root/'candidate')]
import install_relocated as transport
import relocated_build as failed
import stock_restore_v2 as r
import gate_build as gate

def images(folder,stock_path,extra_path):
    prefix,app=r.inputs(folder,stock_path);extra=extra_path.read_bytes()
    return prefix,app+extra,failed.build(app,extra),gate.build(app,extra)

def detect(dev,original,old,candidate):
    live=r.read_range(dev,r.APP,gate.END)
    if live==original:return 'stock',original
    if live==old:return 'failed extended v1',old
    if live==candidate:return 'gate-only fix',candidate
    raise ValueError('live application is not any exact supported image; no programming')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('backup',type=Path);p.add_argument('stock',type=Path);p.add_argument('extra',type=Path)
    g=p.add_mutually_exclusive_group();g.add_argument('--install',action='store_true');g.add_argument('--restore',action='store_true')
    a=p.parse_args();prefix,original,old,candidate=images(a.backup,a.stock,a.extra)
    import usb.util
    print('Gate-only candidate SHA256:',gate.EXPECTED)
    dev=r.cold_dock()
    try:
        name,source=detect(dev,original,old,candidate)
        transport.preflight(dev,prefix,source,original)
        print('PASS: exact live image, protected prefix, secondary firmware and full original backup verified. Live:',name)
        if not (a.install or a.restore):print('Read-only. No writes.');return
        target=original if a.restore else candidate
        if source==target:print('Already at requested image; no writes.');return
        token='RESTORE STOCK' if a.restore else 'INSTALL GATE FIX'
        if input('Type '+token+' to program: ')!=token:print('Cancelled');return
        transport.preflight(dev,prefix,source,original)
        try:transport.program(dev,prefix,target)
        except BaseException:
            print('ABORT: disconnect USB immediately. Do not retry packets or mount the adapter.',flush=True);raise
    finally:usb.util.dispose_resources(dev)
    dev=r.cold_dock()
    try:
        transport.verify(dev,prefix,target)
        print('PASS: complete 0x0000–0x14000 readback verified. SHA256:',gate.sha(target))
    finally:usb.util.dispose_resources(dev)
if __name__=='__main__':main()
