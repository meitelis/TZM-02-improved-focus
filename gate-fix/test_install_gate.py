"""Uses prior installer mock and exact hash-matched original backup."""
from pathlib import Path
import sys,contextlib,io
from install_gate import images,detect,transport,gate
from test_relocated_install import Dock,reject

def main(stock,backup,extra):
    prefix,original,old,candidate=images(backup,stock,extra)
    assert candidate==gate.build(original[:0x5040],original[0x5040:])
    for first in (original,old):
        d=Dock(prefix,first)
        with contextlib.redirect_stdout(io.StringIO()):
            for source,target in ((first,candidate),(candidate,original)):
                n=d.writes;_,actual=detect(d,original,old,candidate);assert actual==source
                transport.preflight(d,prefix,source,original);assert n==d.writes
                transport.program(d,prefix,target);assert d.writes-n==701
                d.writing=False;d.pointer=0;transport.verify(d,prefix,target)
            assert bytes(d.flash)==prefix+original
            for addr in (0x403f,0x4100,0x5174,0xa480,0xf900,0x13fff):
                d.flash[addr]^=1;n=d.writes
                reject(lambda:transport.preflight(d,prefix,detect(d,original,old,candidate)[1],original))
                assert d.writes==n;d.flash[addr]^=1
        print('PASS:', 'stock' if first==original else 'failed v1','-> gate fix -> stock; 701 packets per write, full readback, 6 mismatch refusals')
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
