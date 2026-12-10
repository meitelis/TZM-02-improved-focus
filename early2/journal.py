"""Decode complete Early Arrival 2.0 journal rows and identify interrupted writes."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

START = 0x14000
SIZE = 32768
ROW = 256
ERASED = b"\xff"*ROW
HEADER = struct.Struct("<II4H")
EVENT = struct.Struct("<BB5H8sH8s")
KINDS = ("", "request", "reversal", "invalid_feedback", "crossing", "stable_sample", "timeout")

def decode(data):
    if len(data) != SIZE:
        raise ValueError("expected a 32768-byte journal")
    rows = []
    for offset in range(0, SIZE, ROW):
        row = data[offset:offset+ROW]
        if row == ERASED:
            continue
        index = offset//ROW
        if index == 0 and hashlib.sha256(row).hexdigest() == "c25abc9ea72be25f56adcfe40b2e6e469943bd7b85f340beb051bc79a3d9e76b":
            rows.append({"row": 0, "status": "probe_pattern"})
            continue
        magic, digest, seq, session, count, omitted = HEADER.unpack_from(row)
        h = 2166136261
        for i, (word,) in enumerate(struct.iter_unpack("<I", row)):
            if i != 1:
                h = ((h ^ word) * 16777619) & 0xffffffff
        if (magic != 0x324a4145 or h != digest or seq != index or
                not 1 <= session <= seq+1 or not 1 <= count <= 8):
            rows.append({"row": index, "status": "incomplete_or_unknown"})
            continue
        events = []
        for i in range(count):
            kind, mode, phase, raw, ref, pos, target, rx, n, tx = EVENT.unpack_from(row, HEADER.size+i*EVENT.size)
            if not 1 <= kind < len(KINDS):
                raise ValueError(f"unknown event kind {kind} in row {index}")
            events.append(dict(kind=KINDS[kind], mode=mode, phase=phase, raw=raw, reference=ref,
                               measured=pos, target=target, rx_buffer_prefix=rx.hex(),
                               staged_length=n, staged_prefix=tx[:n].hex()))
        rows.append(dict(row=index, session=session, status="valid", omitted=omitted, events=events))
    return rows

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", type=Path)
    print(json.dumps(decode(parser.parse_args().journal.read_bytes()), indent=2))
