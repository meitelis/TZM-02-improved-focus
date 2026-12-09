"""Full-size mock dock: candidate install, extraction, rollback and refusal paths."""
import contextlib,io,sys,tempfile,types,struct
from pathlib import Path
from unittest.mock import patch
import manage_negotiation as manager
from mock_dock import Dock
from build_probe import PATTERN

def run(specimens,manifest):
    backup=specimens/"TZM02-backup-20261126-165713"
    stock=specimens/"TZM-02-VER-1-3-0.bin"
    baseline=manager.baseline
    prefix,images=baseline.firmware.images(backup,stock)
    full=prefix+images["early-arrival"]+b"\xff"*0xc000
    _,images=manager.load(backup,stock,full,manifest)
    original_load=manager.load
    usb=types.ModuleType("usb")
    usb.util=types.ModuleType("usb.util")
    usb.util.dispose_resources=lambda d:None
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td);dump=tmp/"original.bin";dump.write_bytes(full)
        def invoke(device,*args,answer=""):
            def reconnect():
                device.writing=False;device.pointer=0;return device
            command=["manage_negotiation.py","--dump",str(dump),"--backup",str(backup),"--stock",str(stock),*args]
            with (patch.dict(sys.modules,{"usb":usb,"usb.util":usb.util}),
                  patch.object(sys,"argv",command),patch.object(manager.dock,"cold_dock",reconnect),
                  patch.object(manager,"load",side_effect=lambda a,b,c:original_load(a,b,c,manifest)),
                  patch("builtins.input",return_value=answer) as prompt,contextlib.redirect_stdout(io.StringIO())):
                manager.main()
                if not answer:prompt.assert_not_called()
        def image(name,journal):
            return prefix+images[name]+journal+full[manager.START+manager.SIZE:]
        # Mix the physical probe marker, a valid candidate row and erased rows.
        row=bytearray(256)
        struct.pack_into("<II4H",row,0,0x31474e54,0,1,2,1,0)
        struct.pack_into("<18s14s4H",row,16,bytes.fromhex("55000110000d008d"),bytes.fromhex("55050000033001010080"),28,16<<11,2115,128)
        h=2166136261
        for i,(word,) in enumerate(struct.iter_unpack("<I",row)):
            if i!=1:h=((h^word)*16777619)&0xffffffff
        struct.pack_into("<I",row,4,h)
        journal=PATTERN+bytes(row)+b"\xff"*(manager.SIZE-512)
        assert [x["status"] for x in manager.decode(journal)]==["probe_pattern","negotiation"]
        for initial in ("early2","clean","clean-custom"):
            d=Dock(image(initial,journal))
            invoke(d,"--install",answer="cancel")
            assert d.writes==0
            invoke(d,"--install",answer="INSTALL")
            assert d.writes==701 and bytes(d.flash)==image("negotiation",journal)
            invoke(d,"--install")
            assert d.writes==701
            capture=tmp/(initial+".bin")
            invoke(d,"--extract",str(capture))
            assert capture.read_bytes()==journal
            invoke(d,"--restore-clean",answer="RESTORE CLEAN")
            assert d.writes==1402 and bytes(d.flash)==image("clean-custom",journal)
        for offset in (0x403e,0x5100,0xff00,0x1c000,0x1ffff):
            d=Dock(image("clean-custom",journal));d.flash[offset]^=1
            try:invoke(d,"--install")
            except ValueError:pass
            else:raise AssertionError(f"altered protected/image byte accepted {offset:#x}")
            assert d.writes==0
        for rows in (journal, b"\x00"*manager.SIZE):
            d=Dock(image("negotiation",rows))
            invoke(d,"--install-31",answer="cancel")
            assert d.writes==0
            invoke(d,"--install-31",answer="INSTALL 31")
            assert d.writes==701 and bytes(d.flash)==image("new-arrival-31",rows)
            invoke(d,"--install-31")
            assert d.writes==701
            invoke(d,"--restore-clean",answer="RESTORE CLEAN")
            assert d.writes==1402 and bytes(d.flash)==image("clean-custom",rows)
        d=Dock(image("new-arrival-31",journal))
        invoke(d,"--install",answer="INSTALL")
        assert d.writes==701 and bytes(d.flash)==image("negotiation",journal)
        d=Dock(image("clean-custom",b"\x00"*manager.SIZE))
        try:invoke(d,"--install")
        except ValueError:pass
        else:raise AssertionError("full journal accepted")
        assert d.writes==0
    print("PASS mock dock cancel, install, no-op, extraction, exact clean rollback, preserved mixed journal and refusal paths")

if __name__=="__main__":
    run(*(Path(x).resolve() for x in sys.argv[1:]))
