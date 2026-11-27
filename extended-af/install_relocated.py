"""Read-only default. Relocated experimental AF install and complete rollback."""
import argparse,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'candidate'))
import stock_restore_v2 as r
from relocated_build import build,ROW_END,READ_END,sha

def images(folder,stock_path,extra_path):
    prefix,stock=r.inputs(folder,stock_path)
    extra=extra_path.read_bytes()
    return prefix,stock+extra,build(stock,extra)

def preflight(dev,prefix,source,original,recover=False):
    if len(source)!=READ_END-r.APP or len(original)!=len(source):raise ValueError('wrong image extent')
    tail=r.read_range(dev,r.END,READ_END)
    if tail[ROW_END-r.END:]!=original[ROW_END-r.APP:]:raise ValueError('flash outside writable range differs; no programming')
    if not recover and tail!=source[r.END-r.APP:]:raise ValueError('extended flash differs from expected image; no programming')
    # Must be last: this leaves the bootloader read address zero.
    r.preflight(dev,prefix,source[:r.END-r.APP],recover)

def packets(prefix,target):
    if len(prefix)!=r.APP or len(target)!=READ_END-r.APP or prefix[0x403a:0x403e]!=bytes(4):raise ValueError('wrong image or metadata')
    yield r.MAGIC+b'\x01\x01'+prefix[0x4000:0x403a]
    for off in range(0,ROW_END-r.APP,r.PAGE):yield target[off:off+r.PAGE]

def program(dev,prefix,target):
    for n,p in enumerate(packets(prefix,target)):
        if r.exchange(dev,p)!=p:raise OSError(f'echo mismatch at packet {n}; physical reset required')
        if n%32==0 or n==(ROW_END-r.APP)//r.PAGE:print(f'Programming packet {n}/{(ROW_END-r.APP)//r.PAGE}',flush=True)

def verify(dev,prefix,target):
    if r.read_range(dev,0,r.APP)!=prefix or r.read_range(dev,r.APP,READ_END)!=target:raise ValueError('post-write verification failed; do not mount on camera')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('backup',type=Path);p.add_argument('stock',type=Path);p.add_argument('extra',type=Path)
    g=p.add_mutually_exclusive_group();g.add_argument('--install',action='store_true');g.add_argument('--restore',action='store_true');g.add_argument('--recover',action='store_true')
    p.add_argument('--libusb',action='store_true');a=p.parse_args()
    prefix,original,candidate=images(a.backup,a.stock,a.extra)
    source,target=(candidate,original) if a.restore or a.recover else (original,candidate)
    if a.libusb:
        import usb.util
        dock,close=r.cold_dock,usb.util.dispose_resources
    else:
        import stock_endpoint_hid as h
        dock,close=h.cold_dock,lambda d:d.close()
    print('Relocated AF v1 image SHA256:',sha(candidate))
    print('Factory flash backup verified. Experimental optical performance, not hardware validated.')
    dev=dock()
    try:
        preflight(dev,prefix,source,original,a.recover)
        print('PASS: protected prefix and complete flash readback match expected source (recover permits writable-range mismatch).')
        if not (a.install or a.restore or a.recover):print('Read-only preflight; no writes.');return
        token='INSTALL EXTENDED AF TEST' if a.install else 'RESTORE EXTENDED STOCK'
        if input('Type '+token+' to program: ')!=token:print('Cancelled.');return
        preflight(dev,prefix,source,original,a.recover)
        try:program(dev,prefix,target)
        except BaseException:
            print('ABORT: disconnect USB immediately. Do not retry packets or mount the adapter.',flush=True);raise
    finally:close(dev)
    dev=dock()
    try:verify(dev,prefix,target);print('PASS: full flash readback 0x0000–0x14000 matches target, including secondary firmware and calibration')
    finally:close(dev)
if __name__=='__main__':main()
