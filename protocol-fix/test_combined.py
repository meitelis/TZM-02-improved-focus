"""Run the previously published stock parity test against the combined image."""
from pathlib import Path
import sys
from unittest.mock import patch
from protocol_build import build
root=Path(__file__).resolve().parents[1]
# Use the same gate test, not a separate set of synthetic motor trajectories.
path=root/'gate-fix'/'test_gate.py'
sys.path.insert(0,str(root/'gate-fix'))
import gate_build
# Save the real gate builder to avoid recursion: protocol_build uses it.
real_build=gate_build.build
stock,app,extra,cal=map(lambda p:Path(p).read_bytes(),sys.argv[1:])
combined=build(app,extra)
assert real_build(app,extra)!=combined
# gate test imports its builder by name and calls it at module scope.
with patch.object(gate_build,'build',lambda a,e:combined):
    import runpy
    runpy.run_path(str(path),run_name='__main__')
