"""Stock-based gate and transient invalid-read retry; no motor-control patch."""
from pathlib import Path
import sys,struct
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'gate-fix'))
import gate_build as gate
BASE=gate.BASE
END=gate.END
EXPECTED='34b0d223db617534b9989523138b3102f9fe8795fd6034d60c712a56a621b742'
PAYLOAD_SHA='9d56809c0a652f7a13985afaeb439cd7e4b54600d662d204a4c81efdbbff3114'
PAYLOAD=bytes.fromhex('10b5034ca0470349884200d9a04710bd3189000010270000')
HOOK=0x5db4
EXT=0xf940
sha=gate.sha

def build(app,extra):
    previous=gate.build(app,extra)
    if len(PAYLOAD)!=24 or sha(PAYLOAD)!=PAYLOAD_SHA:raise ValueError('retry payload mismatch')
    out=bytearray(previous)
    off=HOOK-BASE
    if out[off:off+4]!=struct.pack('<I',0x8931):raise ValueError('stock sample pointer mismatch')
    out[off:off+4]=struct.pack('<I',EXT|1)
    off=EXT-BASE
    if out[off:off+len(PAYLOAD)]!=b'\xff'*len(PAYLOAD):raise ValueError('retry extension not erased')
    out[off:off+len(PAYLOAD)]=PAYLOAD
    if sha(out)!=EXPECTED:raise ValueError('candidate hash mismatch')
    return bytes(out)
