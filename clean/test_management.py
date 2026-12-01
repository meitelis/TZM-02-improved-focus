"""Exercise clean upgrades, profile switching and return to logging with full journal preservation."""
import contextlib,io,sys,tempfile,types
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"early2"))
import manage
from mock_dock import Dock
from build_probe import PATTERN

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
        tmp=Path(td);dump=tmp/"original.bin";dump.write_bytes(full)
        def invoke(device,*args,answer=""):
            def reconnect():
                device.writing=False;device.pointer=0;return device
            command=["manage.py","--dump",str(dump),"--backup",str(backup),"--stock",str(stock),*args]
            with (patch.dict(sys.modules,{"usb":usb,"usb.util":usb.util}),
                  patch.object(sys,"argv",command),patch.object(manage.dock,"cold_dock",reconnect),
                  patch("builtins.input",return_value=answer) as prompt,contextlib.redirect_stdout(io.StringIO())):
                manage.main()
                if not answer:prompt.assert_not_called()
        def image(name,journal):
            return prefix+images[name]+journal+full[manage.START+manage.SIZE:]
        journal=PATTERN+bytes((x%256 for x in range(512)))+b"\xff"*(manage.SIZE-768)
        for initial in ("early2","clean","clean-custom"):
            d=Dock(image(initial,journal))
            invoke(d,"--install-clean",answer="INSTALL CLEAN")
            assert bytes(d.flash)==image("clean-custom",journal)
            assert d.writes==(0 if initial=="clean-custom" else 701)
            invoke(d,"--install-clean-stock-profiles",answer="INSTALL CLEAN STOCK PROFILES")
            assert bytes(d.flash)==image("clean",journal)
            invoke(d,"--reinstall",answer="REINSTALL")
            assert bytes(d.flash)==image("clean",journal)
            capture=tmp/(initial+".bin")
            invoke(d,"--extract",str(capture))
            assert capture.read_bytes()==journal
            invoke(d,"--install",answer="INSTALL")
            assert bytes(d.flash)==image("early2",journal)
            invoke(d,"--install-clean",answer="INSTALL CLEAN")
            archive=tmp/(initial+"-archive.bin")
            invoke(d,"--stage-clear",str(archive),answer="CLEAR")
            assert archive.read_bytes()==journal and bytes(d.flash)==image("clear",journal)
            d.flash[manage.START:manage.START+manage.SIZE]=b"\xff"*manage.SIZE
            invoke(d,"--restore-early-arrival",answer="RESTORE EARLY ARRIVAL")
            assert bytes(d.flash)==full
        for initial in ("stock","early-arrival","clear","probe-clear","probe-write"):
            rows=(PATTERN+b"\xff"*(manage.SIZE-256)) if initial=="probe-write" else b"\xff"*manage.SIZE
            d=Dock(image(initial,rows))
            invoke(d,"--install-clean",answer="INSTALL CLEAN")
            assert bytes(d.flash)==image("clean-custom",rows)
        for offset in (0x403e,0x5100,0xff00,0x1c000,0x1ffff):
            d=Dock(image("early2",journal));d.flash[offset]^=1
            try:invoke(d,"--install-clean")
            except ValueError:pass
            else:raise AssertionError("altered byte accepted")
            assert d.writes==0
        d=Dock(image("clean-custom",journal))
        try:invoke(d,"--restore-stock")
        except ValueError:pass
        else:raise AssertionError("restore accepted occupied journal")
        assert d.writes==0
        d=Dock(image("early2",journal))
        invoke(d,"--install-clean",answer="cancel")
        assert d.writes==0
    print("PASS clean/custom installs, profile switching, reinstall, extraction, preserved journal, logging restore, cleanup and refusal paths")
if __name__=="__main__":run(Path(sys.argv[1]))
