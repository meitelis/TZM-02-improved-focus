"""Run the qualified real-instruction tests with the compiler-produced image."""
import sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import build
import dock
import firmware

def run(backup,stock,reference):
    prefix,image=build.source_image(backup,stock)
    stable_prefix,known=firmware.images(backup,stock)
    assert prefix==stable_prefix
    assert len(image)==len(known["early-arrival"])
    print("Source image SHA-256:",dock.digest(image))
    print("Same binary as installed baseline:",image==known["early-arrival"])
    # The reference suite checks actual instructions, direction, real recovery
    # packets, stale/invalid sample guards, stock replies and USB rollback.
    # The historical reference contains its own unrelated module named build.
    sys.modules.pop("build", None)
    sys.path.insert(0,str(reference/"trace"))
    import test_early_arrival as suite
    assert suite.p.build(known["v2"])==known["early-arrival"]
    def candidate(base):
        assert base==known["v2"]
        return image
    suite.p.build=candidate
    suite.run(backup,stock)
    print("PASS compiled source image autofocus and rollback regression")

if __name__=="__main__":
    run(*(Path(p).resolve() for p in sys.argv[1:]))
