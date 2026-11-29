"""Byte-identical image and dock regression tests against the qualified reference."""
import contextlib
import io
from pathlib import Path
import sys
import types
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import dock
import firmware
import install

def reject(action):
    try:
        action()
    except ValueError:
        return
    raise AssertionError("Unexpected acceptance")

def run(backup,stock,reference):
    prefix,images=firmware.images(backup,stock)
    sys.path.insert(0,str(reference/"trace"))
    import persistent
    import early_arrival
    from test_relocated_install import Dock
    old_prefix,_,known=persistent.v2.images(backup,stock)
    assert prefix==old_prefix
    assert images["stock"]==known["stock"]
    assert images["v2"]==known[persistent.v2.NAME]
    assert images["early-arrival"]==early_arrival.build(known[persistent.v2.NAME])
    print("PASS byte-identical images; Early Arrival SHA-256:",dock.digest(images["early-arrival"]))
    original=images["stock"]
    for source_name,source in images.items():
        for target_name,target in images.items():
            dev=Dock(prefix,source)
            with contextlib.redirect_stdout(io.StringIO()):
                assert install.detect(dev,images)==(source_name,source)
                dock.full_preflight(dev,prefix,source,original)
                assert dev.writes==0
                if source!=target:
                    assert list(dock.packets(prefix,target))==list(persistent.v2.v1.transport.packets(prefix,target))
                    dock.program(dev,prefix,target)
                    assert dev.writes==701
                    dev.writing=False
                    dev.pointer=0
                dock.verify(dev,prefix,target)
                assert bytes(dev.flash)==prefix+target
    for address in (0x403f,0x4100,0x5000,0xa040,0xf900,0xfeff,0xff00,0x13fff):
        dev=Dock(prefix,images["early-arrival"])
        dev.flash[address]^=1
        reject(lambda: dock.full_preflight(dev,prefix,images["early-arrival"],original))
        assert not dev.writes
    dev=Dock(prefix,images["early-arrival"])
    dev.flash[0xfa10]^=1
    reject(lambda:install.detect(dev,images))
    assert not dev.writes
    print("PASS all supported install and restore pairs, byte-exact USB packets, protected-flash and unknown-image refusals")
    # Exercise the actual CLI with a modeled USB device, confirmation, reset and readback.
    usb=types.ModuleType("usb")
    usb.util=types.ModuleType("usb.util")
    usb.util.dispose_resources=lambda d:None
    args=["install.py","--backup",str(backup),"--stock",str(stock)]
    for start,flags,answer,end,writes in (
        ("stock",[],"","stock",0),
        ("stock",["--install"],"NO","stock",0),
        ("stock",["--install"],"INSTALL EARLY ARRIVAL","early-arrival",701),
        ("early-arrival",["--install"],"","early-arrival",0),
        ("early-arrival",["--restore-stock"],"RESTORE STOCK","stock",701),
        ("early-arrival",["--restore-v2"],"RESTORE STOCK PLUS V2","v2",701),
    ):
        dev=Dock(prefix,images[start])
        def reconnect():
            dev.writing=False
            dev.pointer=0
            return dev
        with patch.dict(sys.modules,{"usb":usb,"usb.util":usb.util}), patch.object(dock,"cold_dock",reconnect), patch.object(sys,"argv",args+flags), patch("builtins.input",return_value=answer) as prompt, contextlib.redirect_stdout(io.StringIO()):
            install.main()
            assert bytes(dev.flash)==prefix+images[end] and dev.writes==writes
            if not flags or start==end and answer=="":
                prompt.assert_not_called()
    with patch.object(dock,"cold_dock",side_effect=AssertionError("unexpected USB access")),patch.object(sys,"argv",args+["--check-image"]),contextlib.redirect_stdout(io.StringIO()):
        install.main()
    print("PASS CLI read-only, confirmation, cancellation, no-op, installation and restoration")

if __name__=="__main__":
    assert __debug__
    run(*(Path(p).resolve() for p in sys.argv[1:]))
