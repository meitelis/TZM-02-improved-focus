"""Run the repository's actual programming logic against a RAM-only mock dock."""
import sys
from pathlib import Path
from candidate import build
sys.path.append(str(Path(__file__).resolve().parents[1]/"candidate"))
from test_install_stock_af_recovery import Dock,rejects
from install_stock_af_recovery import verify
import stock_restore_v2 as recovery

def verify_model(path,root):
    prefix,original=recovery.inputs(root,path)
    stock=path.read_bytes()
    custom=build(stock)+original[len(stock):]
    dock=Dock(prefix,original)
    for source,target in ((original,custom),(custom,original)):
        count=dock.writes
        recovery.preflight(dock,prefix,source)
        assert dock.writes==count
        recovery.program_stock(dock,prefix,target)
        assert dock.writes-count==322
        dock.writing=False
        dock.pointer=0
        verify(dock,prefix,target)
    assert bytes(dock.flash)==(root/"flash-prefix.bin").read_bytes()
    for p in (0x403f,0x4100,0x5000,len(dock.flash)-1):
        dock.flash[p]^=1
        count=dock.writes
        rejects(lambda:recovery.preflight(dock,prefix,original))
        assert dock.writes==count
        dock.flash[p]^=1
    print("PASS candidate and rollback on owner's backup in RAM; rejected protected, app and tail mismatches")

if __name__=="__main__":
    verify_model(Path(sys.argv[1]),Path(sys.argv[2]))
