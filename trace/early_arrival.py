"""Experimental early stock shutdown after a valid encoder-confirmed arrival.

No motor-law, direction-selection, packet, or calibration change. Never starts
a new movement. The stock arrival predicate and return value are preserved.
"""
import struct
import persistent as old
HOOK=0x5db8
EXT=0xfa10
PAYLOAD=bytes.fromhex("10b5104b98470446012819d10e4bd87f012815d1587f012812d1d86800280fd00a4a90420cd8998a1a7f012a04d0022a06d1884204d801e0884201d3044b9847204610bd098a00004807002010270000958a0000")
SHA="3d412ddee35f6a88277a25e4761b8a01a8baea782f6840780f17b8edc4afa723"
def build(base):
    if old.digest(base)!=old.V2_SHA or old.digest(PAYLOAD)!=SHA or len(PAYLOAD)!=84:
        raise ValueError("unrecognized base or payload")
    if EXT+len(PAYLOAD)>old.LOG:
        raise ValueError("extension bounds")
    out=bytearray(base)
    off=EXT-old.APP
    if base[off:off+len(PAYLOAD)]!=b"\xff"*len(PAYLOAD):
        raise ValueError("extension occupied")
    if struct.unpack_from("<I",base,HOOK-old.APP)[0]!=0x8a09:
        raise ValueError("arrival pointer mismatch")
    out[off:off+len(PAYLOAD)]=PAYLOAD
    struct.pack_into("<I",out,HOOK-old.APP,EXT|1)
    return bytes(out)
