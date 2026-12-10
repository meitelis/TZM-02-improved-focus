"""Exercise the actual command-line entry point with a full-size memory dock."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import types
from unittest.mock import patch
import manage
from build_probe import PATTERN
from mock_dock import Dock

def run(specimens):
    backup=specimens/"TZM02-backup-20261126-165713"
    stock=specimens/"TZM-02-VER-1-3-0.bin"
    prefix,images=manage.firmware.images(backup,stock)
    full=prefix+images["early-arrival"]+b"\xff"*0xc000
    _,images=manage.load(backup,stock,full)
    usb=types.ModuleType("usb")
    usb.util=types.ModuleType("usb.util")
    usb.util.dispose_resources=lambda d:None
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)
        dump=tmp/"original.bin"
        dump.write_bytes(full)
        def invoke(device,*args,answer=""):
            def reconnect():
                device.writing=False
                device.pointer=0
                return device
            command=["manage.py","--dump",str(dump),"--backup",str(backup),"--stock",str(stock),*args]
            with (patch.dict(sys.modules,{"usb":usb,"usb.util":usb.util}),
                  patch.object(sys,"argv",command),patch.object(manage.dock,"cold_dock",reconnect),
                  patch("builtins.input",return_value=answer) as prompt,contextlib.redirect_stdout(io.StringIO())):
                manage.main()
                if not answer: prompt.assert_not_called()
        write_probe=prefix+images["probe-write"]+PATTERN+full[manage.START+len(PATTERN):]
        assert manage.dock.digest(write_probe)==manage.PROBE_PATTERN_SHA["probe-write"]
        clear_probe=prefix+images["probe-clear"]+full[manage.START:]
        clear_with_pattern=prefix+images["probe-clear"]+write_probe[manage.START:]
        assert manage.dock.digest(clear_with_pattern)==manage.PROBE_PATTERN_SHA["probe-clear"]
        for source in (write_probe,clear_probe,clear_with_pattern):
            probe=Dock(source)
            invoke(probe,"--install",answer="INSTALL")
            assert probe.writes==701
            assert bytes(probe.flash)==prefix+images["early2"]+source[manage.START:]
        assert manage.decode(write_probe[manage.START:manage.START+manage.SIZE])==[{"row":0,"status":"probe_pattern"}]
        for source,offset in ((write_probe,0x5000),(write_probe,manage.START),
                              (write_probe,manage.START+256),(write_probe,0x1ffff),
                              (clear_probe,manage.START),(clear_with_pattern,manage.START),
                              (clear_with_pattern,manage.START+256),(clear_with_pattern,0x1ffff)):
            probe=Dock(source)
            probe.flash[offset]^=1
            try: invoke(probe,"--install")
            except ValueError: pass
            else: raise AssertionError(f"unrecognized probe data at {offset:#x}")
            assert probe.writes==0
        print("PASS direct probe upgrades, marker preservation, and altered readback refusal")
        d=Dock(full)
        invoke(d,"--install",answer="cancel")
        assert d.writes==0
        invoke(d,"--install",answer="INSTALL")
        assert d.writes==701 and bytes(d.flash)==prefix+images["early2"]+full[manage.START:]
        invoke(d,"--install")
        assert d.writes==701
        d.flash[manage.START+7]=0
        before=bytes(d.flash)
        log=tmp/"capture.bin"
        invoke(d,"--extract",str(log))
        assert log.read_bytes()==before[manage.START:manage.START+manage.SIZE]
        try: invoke(d,"--extract",str(log))
        except FileExistsError: pass
        else: raise AssertionError("existing journal was overwritten")
        invoke(d,"--reinstall",answer="REINSTALL")
        assert d.writes==1402 and bytes(d.flash)==before
        try: invoke(d,"--restore-stock")
        except ValueError: pass
        else: raise AssertionError("rollback accepted an occupied journal")
        snapshot=tmp/"archive.bin"
        invoke(d,"--stage-clear",str(snapshot),answer="CLEAR")
        assert snapshot.read_bytes()==log.read_bytes() and d.writes==2103
        assert bytes(d.flash)==prefix+images["clear"]+before[manage.START:]
        # The independent Thumb replay tests actual cleanup code. Simulate its
        # observed result here before driving the dock-side restoration step.
        d.flash[manage.START:manage.START+manage.SIZE]=b"\xff"*manage.SIZE
        invoke(d,"--restore-early-arrival",answer="RESTORE EARLY ARRIVAL")
        assert d.writes==2804 and bytes(d.flash)==full
        invoke(d,"--restore-stock",answer="RESTORE STOCK")
        assert d.writes==3505 and bytes(d.flash)==prefix+images["stock"]+full[manage.START:]
        for offset in (0x403e,0x5100,0xff00,0x1c000,0x1ffff):
            changed=bytearray(full)
            changed[offset]^=1
            try: manage.classify(bytes(changed),full,images)
            except ValueError: pass
            else: raise AssertionError(f"unrecognized byte at {offset:#x}")
    print("PASS install, cancel, no-op, extraction, reinstall, backed-up cleanup, exact 1.0/stock restoration and protected bytes")
if __name__=="__main__":
    if not __debug__: raise RuntimeError("assertions required")
    run(Path(sys.argv[1]))
