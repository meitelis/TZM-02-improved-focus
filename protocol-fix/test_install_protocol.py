"""Simulate programming using the original device-specific backup, no USB."""
from pathlib import Path
import sys,contextlib,io
from install_protocol import images,detect,transport,protocol
from test_relocated_install import Dock,reject

def main(stock,backup,extra):
    prefix,known=images(backup,stock,extra);original=known['stock'];candidate=known['protocol retry']
    for name,initial in known.items():
        d=Dock(prefix,initial)
        with contextlib.redirect_stdout(io.StringIO()):
            for source,target in ((initial,candidate),(candidate,original)):
                n=d.writes;_,actual=detect(d,known);assert actual==source
                transport.preflight(d,prefix,source,original);assert n==d.writes
                if source!=target:
                    transport.program(d,prefix,target);assert d.writes-n==701
                    d.writing=False;d.pointer=0
                transport.verify(d,prefix,target)
            assert bytes(d.flash)==prefix+original
            for addr in (0x403f,0x4100,0x5174,0x5db4,0xa480,0xf900,0xf940,0x13fff):
                d.flash[addr]^=1;n=d.writes
                reject(lambda:transport.preflight(d,prefix,detect(d,known)[1],original))
                assert d.writes==n;d.flash[addr]^=1
        print('PASS',name,'-> protocol retry -> stock; complete flash readback and 8 mismatch refusals')
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
