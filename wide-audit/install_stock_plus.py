"""TZM-02 stock-plus v1: two narrow AF corrections. No motor tuning.

Default: read-only device preflight. --install and --restore require typed
confirmation, exact source flash, a cold reconnect and full readback.
--self-test runs the actual candidate in the CPU/USB models without device I/O.
"""
import argparse
import contextlib
import io
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'protocol-fix'), str(root / 'gate-fix'),
                str(root / 'extended-af'), str(root / 'candidate')]
import stock_restore_v2 as r
import install_relocated as transport
import relocated_build as relocated
import gate_build as gate
import protocol_build as protocol
from isolate_retry import retry_model, timeout_model, digest

def images(backup, stock_path):
    prefix, app = r.inputs(backup, stock_path)
    stock = stock_path.read_bytes()
    # Reconstruct the extra area from the owner's previously verified readback.
    # This is accepted ONLY if the entire reconstructed range has its exact
    # recorded SHA-256. Preflight also checks the actual live flash.
    extra = (bytes(1088) + app[0x3c0:]).ljust(relocated.EXT-r.END, b'\0')
    extra += b'\xff'*(relocated.READ_END-relocated.EXT)
    if len(extra) != relocated.READ_END-r.END or digest(extra) != relocated.EXTRA_SHA:
        raise ValueError('extra flash reconstruction does not match verified backup')
    original = app + extra
    retry = retry_model(stock, app)
    timeout = timeout_model(app)
    out = bytearray(original)
    regions = ((0x5db4, 4, retry), (0xf940, len(protocol.PAYLOAD), retry),
               (0x5cc8, 4, timeout), (0xf980, 20, timeout))
    permitted = set()
    for addr, length, model in regions:
        off = addr-r.APP
        if addr >= r.END and original[off:off+length] != b'\xff'*length:
            raise ValueError('extension not erased')
        replacement = model[off:off+length]
        if len(replacement) != length:
            raise ValueError('truncated replacement')
        out[off:off+length] = replacement
        permitted.update(range(off, off+length))
    candidate = bytes(out)
    changed = {i for i,(a,b) in enumerate(zip(original,candidate)) if a!=b}
    if not changed or not changed <= permitted:
        raise ValueError('unintended flash modifications')
    for addr, length, model in regions:
        off = addr-r.APP
        if candidate[off:off+length] != model[off:off+length]:
            raise ValueError('candidate patch mismatch')
    known = {'stock': original, 'failed extended v1': relocated.build(app, extra),
             'gate-only': gate.build(app,extra), 'protocol retry': protocol.build(app,extra),
             'stock-plus v1': candidate}
    return prefix, app, known

def detect(dev, known):
    live = r.read_range(dev, r.APP, relocated.READ_END)
    for name, image in known.items():
        if live == image:
            return name, image
    raise ValueError('unsupported live image; no programming')

def self_test(backup, stock_path, prefix, app, known):
    from isolate_retry import transient, parity, timeout_isolation
    from test_relocated_install import Dock, reject
    stock = stock_path.read_bytes()
    cal = (backup/'calibration.bin').read_bytes()
    original, candidate = known['stock'], known['stock-plus v1']
    transient(stock, candidate, cal)
    parity(stock, candidate, cal)
    timeout_isolation(stock, app, cal, model=candidate)
    for name, initial in known.items():
        d = Dock(prefix, initial)
        with contextlib.redirect_stdout(io.StringIO()):
            for source, target in ((initial,candidate),(candidate,original)):
                n = d.writes
                assert detect(d,known)[1] == source
                transport.preflight(d,prefix,source,original)
                assert d.writes == n
                if source != target:
                    transport.program(d,prefix,target)
                    assert d.writes-n == 701
                    d.writing=False
                    d.pointer=0
                transport.verify(d,prefix,target)
            assert bytes(d.flash)==prefix+original
            for addr in (0x403f,0x4100,0x5cc8,0x5db4,0xa480,0xf940,0xf980,0x13fff):
                d.flash[addr] ^= 1
                n = d.writes
                reject(lambda:transport.preflight(d,prefix,detect(d,known)[1],original))
                assert d.writes == n
                d.flash[addr] ^= 1
        print('PASS',name,'-> stock-plus v1 -> stock; complete flash readback and 8 refusals',flush=True)
    print('PASS combined candidate SHA256:',digest(candidate),flush=True)

def main(image_builder=images, tester=self_test, name='stock-plus v1', install_token='INSTALL STOCK PLUS'):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('backup',type=Path)
    p.add_argument('stock',type=Path)
    g = p.add_mutually_exclusive_group()
    g.add_argument('--install',action='store_true')
    g.add_argument('--restore',action='store_true')
    g.add_argument('--self-test',action='store_true')
    a = p.parse_args()
    if not __debug__:
        p.error('Do not disable assertions')
    prefix, app, known = image_builder(a.backup,a.stock)
    original, candidate = known['stock'],known[name]
    print(name+' SHA256:',digest(candidate),flush=True)
    if a.self_test:
        tester(a.backup,a.stock,prefix,app,known)
        return
    import usb.util
    dev = r.cold_dock()
    try:
        name,source = detect(dev,known)
        transport.preflight(dev,prefix,source,original)
        print('PASS exact source, protected factory prefix and full flash preflight:',name)
        if not (a.install or a.restore):
            print('Read-only. No writes.')
            return
        target = original if a.restore else candidate
        if source == target:
            print('Already at requested image; no writes.')
            return
        token = 'RESTORE STOCK' if a.restore else install_token
        print('Experimental optical performance; retain your original backup.')
        if input('Type '+token+' to program: ') != token:
            print('Cancelled.')
            return
        transport.preflight(dev,prefix,source,original)
        try:
            transport.program(dev,prefix,target)
        except BaseException:
            print('ABORT: disconnect USB immediately. Do not retry or mount on camera.',flush=True)
            raise
    finally:
        usb.util.dispose_resources(dev)
    dev = r.cold_dock()
    try:
        transport.verify(dev,prefix,target)
        print('PASS full 0x0000–0x14000 flash readback:',digest(target),flush=True)
    finally:
        usb.util.dispose_resources(dev)

if __name__ == '__main__':
    main()
