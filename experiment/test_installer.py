"""Exercise released installer recognition, capture preservation and actual mock dock rollback."""
import contextlib,io,json,sys,tempfile,types
from pathlib import Path
from unittest.mock import patch
from build_trace import ROOT,LOG,END,SIZE,sha
import dock
import install_experiment as inst

backup,stock,reference=(Path(p).resolve() for p in sys.argv[1:])
prefix,known,image,legacy=inst.load(backup,stock)
sys.path.insert(0,str(reference.resolve()/"trace"))
# Same pinned reference import chain as test_trace.py; it establishes
# the historic helper module paths before the dock fixture is loaded.
import test_marker
from test_relocated_install import Dock
from persistent import build as old_build
import persistent_endpoint,persistent_marker,persistent_failure,persistent_recovery
# Reconstruct the previously qualified diagnostic by its own builder.
import importlib.util
spec=importlib.util.spec_from_file_location("baseline_build",ROOT/"diagnostic"/"build_trace.py")
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
baseline=mod.apply(known["stock"],json.loads((ROOT/"release"/"recovery-diagnostic.json").read_text()))
assert sha(baseline)==inst.BASELINE_SHA
for name,im in known.items():assert inst.detect_image(im,known,image,legacy)==name
assert inst.detect_image(baseline,known,image,legacy)=="diagnostic"
captured=bytearray(image);captured[LOG-dock.APP]=0x54;captured=bytes(captured)
assert inst.detect_image(captured,known,image,legacy)=="experiment"
legacy_images={"legacy-trace":old_build(known["v2"])}
for name,module in (("endpoint",persistent_endpoint),("marker",persistent_marker),("failure",persistent_failure),("recovery",persistent_recovery)):
    legacy_images["legacy-"+name]=module.build(known["v2"])
for name,im in legacy_images.items():assert inst.detect_image(im,known,image,legacy)==name
bad=bytearray(image);bad[0x5da8-dock.APP]^=1
try:inst.detect_image(bytes(bad),known,image,legacy)
except ValueError:pass
else:raise AssertionError("unknown image accepted")
usb=types.ModuleType("usb");usb.util=types.ModuleType("usb.util");usb.util.dispose_resources=lambda d:None
args=["install_experiment.py","--backup",str(backup),"--stock",str(stock)]
with tempfile.TemporaryDirectory() as td:
    import os
    previous=os.getcwd()
    os.chdir(td)
    try:
        for initial,flags,answer,target,writes in (
            (known["stock"],[],"",known["stock"],0),
            (known["stock"],["--install"],"NO",known["stock"],0),
            (baseline,["--install"],"INSTALL LOGGED SERVICE GUARD",image,701),
            (image,["--install"],"",image,0),
            (captured,["--rearm"],"INSTALL LOGGED SERVICE GUARD",image,701),
            (captured,["--restore-stock"],"RESTORE STOCK",known["stock"],701),
            (captured,["--restore-feedback-guard"],"RESTORE FEEDBACK GUARD",known["feedback-guard"],701)):
            d=Dock(prefix,initial)
            def reconnect():
                d.writing=False;d.pointer=0;return d
            with patch.dict(sys.modules,{"usb":usb,"usb.util":usb.util}),patch.object(dock,"cold_dock",reconnect),patch.object(sys,"argv",args+flags),patch("builtins.input",return_value=answer) as prompt,contextlib.redirect_stdout(io.StringIO()):
                inst.main()
                assert bytes(d.flash)==prefix+target and d.writes==writes
                if not answer:prompt.assert_not_called()
        raw=captured[LOG-dock.APP:END-dock.APP]
        assert any(p.read_bytes()==raw for p in Path(".").glob("preserved-experiment-*.bin"))
    finally:os.chdir(previous)
with patch.object(dock,"cold_dock",side_effect=AssertionError("unexpected USB access")),patch.object(sys,"argv",args+["--check-image"]),contextlib.redirect_stdout(io.StringIO()):
    inst.main()
print("EXPERIMENT_RELEASE_INSTALLER_PASS",flush=True)
