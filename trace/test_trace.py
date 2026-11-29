"""Instruction-level trace-wrapper comparison. No device I/O or image output."""
import argparse
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "wide-audit"))
import install_stock_plus_v2 as v2
from isolate_retry import Firmware, RAM, state
from test_v6_subset import SAMPLE, TARGET
from decode_trace import BASE, SIZE, decode

HOOK = 0x5da8
CODE = 0xfb00

def run(backup, stock, payload):
    _, _, known = v2.images(backup, stock)
    original = known[v2.NAME]
    assert v2.v1.digest(original) == "fd208b8e0cba86947c7440a6e259d69a4cc243649b40b5009429a582c492eeb0"
    assert 0 < len(payload) <= 0x400
    candidate = bytearray(original)
    h, c = HOOK-0x5000, CODE-0x5000
    assert candidate[h:h+4] == struct.pack("<I", 0x55e5)
    assert candidate[c:c+len(payload)] == b"\xff"*len(payload)
    candidate[h:h+4] = struct.pack("<I", CODE | 1)
    candidate[c:c+len(payload)] = payload
    cal = (backup/"calibration.bin").read_bytes()
    a, b = [Firmware(img, initial=800, calibration=cal) for img in (original, bytes(candidate))]
    expected = []
    def parity():
        assert state(a) == state(b)
    def packet(opcode, selector=0, value=0):
        before = (a.get(SAMPLE,4), a.get(TARGET,2), a.get(RAM+0x831), a.get(RAM+0x82c))
        for m in (a,b):
            m.packet(opcode, selector=selector, value=value)
        parity()
        after = (a.get(SAMPLE,4), a.get(TARGET,2), a.get(RAM+0x831), a.get(RAM+0x82c))
        expected.append((opcode, selector, value, before, after))
    for k in range(24):
        packet(0x7e01, selector=(2,3,6,0)[k%4])
        for pos in (800, 1200, 3200, 6528, 128):
            packet(0x000c,value=pos//4)
            for m in (a,b):
                m.at(pos)
                m.tick()
            parity()
    rows = decode(bytes(b.cpu.mem_read(BASE,SIZE)))
    assert len(rows)==64 and rows[-1]["sequence"]==len(expected)-1
    for row, item in zip(rows, expected[-64:]):
        op, sel, val, before, after = item
        assert int(row["opcode"],16)==op and row["selector"]==sel
        assert row["request_bytes_5_6"]==val
        for prefix, vals in (("before",before),("after",after)):
            assert tuple(row[prefix+"_"+f] for f in ("position","target","mode","gate"))==vals
    print("PASS 144 dispatcher commands, ring wrap, before/after state and stock-plus V2 parity")
    print("No persistent flash, camera, timing, stack watermark or asynchronous DMA validation.")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("backup","stock","payload"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    if not __debug__:
        p.error("assertions required")
    run(a.backup,a.stock,a.payload.read_bytes())
