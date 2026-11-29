"""Build the exact Early Arrival image from the verified factory backup."""
import struct
import dock

STOCK_APP_SHA = "2292f30d0b03c65672862dfa464e35de6986a60eabd3e573df6a113669ecb0ca"
EXTRA_SHA = "e0a8459137d901712a65ac0a3fc091a4c87741b16cc6629fc8b1f3d106dbddbf"
V2_SHA = "fd208b8e0cba86947c7440a6e259d69a4cc243649b40b5009429a582c492eeb0"
ARRIVAL_PAYLOAD_SHA = "3d412ddee35f6a88277a25e4761b8a01a8baea782f6840780f17b8edc4afa723"

RETRY = bytes.fromhex("10b5034ca0470349884200d9a04710bd3189000010270000")
TIMEOUT = bytes.fromhex("024b00221a60024b1847c046a8070020958a0000")
IDLE = bytes.fromhex("f0b581b007460d4ce07f00280ed10c4b187800280ad0e568e6880a4b98470a49884203d9e560e68001b0f0bd384601b0f0bc08bc9e46054b1847c046480700202c08002041f9000010270000498a0000")
ARRIVAL = bytes.fromhex("10b5104b98470446012819d10e4bd87f012815d1587f012812d1d86800280fd00a4a90420cd8998a1a7f012a04d0022a06d1884204d801e0884201d3044b9847204610bd098a00004807002010270000958a0000")

def word(value):
    return struct.pack("<I", value)

def replace(image, address, expected, replacement):
    off = address - dock.APP
    if len(expected) != len(replacement) or image[off:off+len(expected)] != expected:
        raise ValueError(f"Unexpected bytes at {address:#x}; refusing to build")
    image[off:off+len(expected)] = replacement

def extension(image, address, payload):
    if not dock.END <= address < address+len(payload) <= dock.ROW_END:
        raise ValueError("Patch outside writable extension")
    replace(image, address, b"\xff"*len(payload), payload)

def images(backup, stock):
    prefix, app = dock.inputs(backup, stock)
    if dock.digest(app) != STOCK_APP_SHA:
        raise ValueError("Application backup does not match the verified specimen")
    extra = (bytes(1088)+app[0x3c0:]).ljust(0xf900-dock.END,b"\0")
    extra += b"\xff"*(dock.READ_END-0xf900)
    if len(extra) != dock.READ_END-dock.END or dock.digest(extra) != EXTRA_SHA:
        raise ValueError("Extended flash reconstruction mismatch")
    original = app+extra
    out = bytearray(original)
    replace(out, 0x5db4, word(0x8931), word(0xf941))
    extension(out, 0xf940, RETRY)
    delta = 0xf980-(0x5cc8+4)
    branch = struct.pack("<HH",0xf000|(delta>>12),0xf800|((delta>>1)&0x7ff))
    replace(out, 0x5cc8, bytes.fromhex("094b9847"), branch)
    extension(out, 0xf980, TIMEOUT)
    replace(out, 0x549e, bytes.fromhex("074b9847"), bytes.fromhex("0af08ffa"))
    extension(out, 0xf9c0, IDLE)
    v2 = bytes(out)
    if dock.digest(v2) != V2_SHA:
        raise ValueError("Stock Plus V2 image hash mismatch")
    if len(ARRIVAL)!=84 or dock.digest(ARRIVAL)!=ARRIVAL_PAYLOAD_SHA:
        raise ValueError("Early Arrival payload hash mismatch")
    replace(out, 0x5db8, word(0x8a09), word(0xfa11))
    extension(out, 0xfa10, ARRIVAL)
    return prefix, {"stock": original, "v2": v2, "early-arrival": bytes(out)}
