"""Read-only by default. Explicit experimental install/restore with full-row backup."""
import argparse
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'candidate'))
import stock_restore_v2 as r
from build import build,ROW_END,EXPECTED
BACKUP='extension-A040-A600.bin'
TAIL_SIZE=ROW_END-r.END

def images(folder,stock_path):
    prefix,old=r.inputs(folder,stock_path)
    stock=stock_path.read_bytes()
    image=build(stock)
    if image[len(stock):r.END-r.APP]!=old[len(stock):]:
        raise ValueError('original application padding differs')
    return prefix,old,image.ljust(ROW_END-r.APP,b'\xff')

def capture(dev,folder):
    a=r.read_range(dev,r.END,ROW_END)
    b=r.read_range(dev,r.END,ROW_END)
    if a!=b or len(a)!=TAIL_SIZE:raise ValueError('extension readback is inconsistent')
    if a!=b'\xff'*TAIL_SIZE:raise ValueError('extension is not erased; no programming permitted')
    path=folder/BACKUP
    if path.exists():
        if path.read_bytes()!=a:raise ValueError('existing extension backup differs')
    else:
        with path.open('xb') as f:f.write(a);f.flush();os.fsync(f.fileno())
    if path.read_bytes()!=a:raise ValueError('extension backup verification failed')
    return a

def load_tail(folder):
    data=(folder/BACKUP).read_bytes()
    if data!=b'\xff'*TAIL_SIZE:raise ValueError('extension backup invalid')
    return data

def preflight(dev,prefix,source,allow_mismatch=False):
    if len(source)!=ROW_END-r.APP:raise ValueError('wrong application extent')
    tail=r.read_range(dev,r.END,ROW_END)
    if tail!=source[r.END-r.APP:] and not allow_mismatch:raise ValueError('extension differs')
    # Must be last: the stock metadata preflight leaves read pointer zero.
    r.preflight(dev,prefix,source[:r.END-r.APP],allow_mismatch)

def packets(prefix,target):
    if len(prefix)!=r.APP or len(target)!=ROW_END-r.APP:raise ValueError('wrong image extent')
    if prefix[0x403a:0x403e]!=bytes(4):raise ValueError('metadata address differs')
    yield r.MAGIC+b'\x01\x01'+prefix[0x4000:0x403a]
    for off in range(0,len(target),r.PAGE):yield target[off:off+r.PAGE]

def program(dev,prefix,target):
    for n,packet in enumerate(packets(prefix,target)):
        if r.exchange(dev,packet)!=packet:raise OSError(f'echo mismatch at packet {n}; physical reset required')
        if n%32==0:print('Programming packet',n,flush=True)

def verify(dev,prefix,target):
    if r.read_range(dev,0,r.APP)!=prefix or r.read_range(dev,r.APP,ROW_END)!=target:
        raise ValueError('post-write verification failed; do not mount on camera')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('backup',type=Path);p.add_argument('stock',type=Path)
    g=p.add_mutually_exclusive_group();g.add_argument('--install',action='store_true');g.add_argument('--restore',action='store_true');g.add_argument('--recover',action='store_true')
    p.add_argument('--libusb',action='store_true');a=p.parse_args()
    prefix,stock,custom=images(a.backup,a.stock)
    if a.libusb:
        import usb.util
        dock,close=r.cold_dock,usb.util.dispose_resources
    else:
        import stock_endpoint_hid as h
        dock,close=h.cold_dock,lambda d:d.close()
    print('Extended experimental candidate',EXPECTED)
    dev=dock()
    try:
        if a.restore or a.recover:
            original=stock+load_tail(a.backup);source,target=custom,original
        else:
            r.preflight(dev,prefix,stock)
            original=stock+capture(dev,a.backup);source,target=original,custom
        preflight(dev,prefix,source,a.recover)
        print('PASS: protected prefix, image and extension backup verified (recover permits application mismatch).')
        if not (a.install or a.restore or a.recover):
            print('Read-only preflight. No programming reports sent.');return
        token='INSTALL EXTENDED AF TEST' if a.install else 'RESTORE EXTENDED STOCK'
        if input('Type '+token+' to program: ')!=token:return
        preflight(dev,prefix,source,a.recover)
        try:program(dev,prefix,target)
        except BaseException:
            print('ABORT: disconnect USB immediately. Do not retry or mount on camera.',flush=True);raise
    finally:close(dev)
    dev=dock()
    try:verify(dev,prefix,target);print('PASS: full extended application and protected flash readback')
    finally:close(dev)
if __name__=='__main__':main()
