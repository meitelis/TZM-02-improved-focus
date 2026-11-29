"""Decode an offline TZM command trace; never write to the adapter.

The capture is a 4160-byte RAM snapshot, not a wire capture. The 20-byte
packet prefix is from the command buffer, including possibly stale bytes
beyond the actual received length. Timer phase is modulo 2000, not ms.
"""
import argparse
import csv
import json
import struct
from pathlib import Path

BASE = 0x20001000
SIZE = 64 * 65
CAPACITY = 64

def decode(blob):
    if len(blob) != SIZE:
        raise ValueError(f"expected exactly {SIZE} bytes")
    magic, count, version = struct.unpack_from("<4sII", blob)
    if magic != b"TZM1" or version != 1:
        raise ValueError("unrecognized trace header")
    rows = []
    for seq in range(max(0, count - CAPACITY), count):
        start = 64 * (1 + seq % CAPACITY)
        r = blob[start:start+64]
        number, phase, mode, gate, pos, target, ref = struct.unpack_from("<IHBBIHH", r)
        if number != seq:
            raise ValueError(f"incomplete or overwritten record {seq}, found {number}")
        raw = r[24:44]
        post_pos, post_target = struct.unpack_from("<IH", r, 44)
        rows.append({
            "sequence": seq, "timer_phase": phase,
            "opcode": f"0x{int.from_bytes(raw[2:4], 'little'):04x}",
            "selector": raw[4],
            "request_bytes_5_6": int.from_bytes(raw[5:7], "little", signed=True),
            "rx_buffer_prefix_hex": raw.hex(),
            "before_mode": mode, "after_mode": r[56],
            "before_gate": gate, "after_gate": r[57],
            "before_position": pos, "after_position": post_pos,
            "before_target": target, "after_target": post_target,
            "fallback_reference": ref,
            "before_direction": r[16], "after_direction": r[52],
            "before_pending": r[17], "after_pending": r[53],
            "before_enabled": r[19], "after_enabled": r[55],
            "before_latch": r[20], "after_latch": r[50],
        })
    return rows

def self_test():
    buf = bytearray(SIZE)
    struct.pack_into("<4sII", buf, 0, b"TZM1", 0, 1)
    assert decode(buf) == []
    for seq in range(100):
        offset = 64 * (1 + seq % CAPACITY)
        struct.pack_into("<IHBBIHH", buf, offset, seq, seq % 2000, 16, 1, 3200, 3400, 832)
        buf[offset+24:offset+44] = bytes.fromhex("00000c0000200300" + "00"*12)
        struct.pack_into("<IH", buf, offset+44, 3200, 3200)
        buf[offset+56] = 16
        buf[offset+57] = 1
        struct.pack_into("<I", buf, 4, seq+1)
    records = decode(buf)
    assert len(records) == 64
    assert [r["sequence"] for r in records] == list(range(36, 100))
    assert records[-1]["opcode"] == "0x000c"
    assert records[-1]["before_target"] == 3400
    assert records[-1]["after_target"] == 3200
    buf[64*(1 + 36%64)] ^= 1
    try:
        decode(buf)
    except ValueError:
        pass
    else:
        raise AssertionError("corrupt sequence accepted")
    print("PASS empty capture, 100 commands / 64-record wrap, decoding, corrupt sequence rejection")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot", type=Path, nargs="?")
    p.add_argument("--csv", type=Path)
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args()
    if args.self_test:
        self_test()
        return
    if args.snapshot is None:
        p.error("provide a snapshot")
    rows = decode(args.snapshot.read_bytes())
    if args.csv:
        if not rows:
            raise ValueError("empty trace")
        with args.csv.open("x", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    else:
        print(json.dumps(rows, indent=2))

if __name__ == "__main__":
    main()
