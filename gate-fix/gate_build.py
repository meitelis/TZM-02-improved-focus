"""One stock ISR hook, no replacement of the motor or protocol routines."""
from hashlib import sha256
import struct
BASE=0x5000
EXT=0xf900
END=0x14000
STOCK_APP_SHA='2292f30d0b03c65672862dfa464e35de6986a60eabd3e573df6a113669ecb0ca'
EXTRA_SHA='e0a8459137d901712a65ac0a3fc091a4c87741b16cc6629fc8b1f3d106dbddbf'
EXPECTED='9783285ea4e60d458931c8b091f92a1bc426b05484f152c581ac02cb9ec623ef'
PAYLOAD_SHA='437cdbdde71d6cb3250d4276bdd923c9548e120581417202b7100e1ad695466d'
PAYLOAD=bytes.fromhex('1b78002b06d1064b5a7fdb7f1a4304d0044800470a210448004704480047c046480700208f5100007d510000a1510000')
def sha(b):return sha256(b).hexdigest()
def build(app,extra):
    if len(app)!=0xa040-BASE or sha(app)!=STOCK_APP_SHA:raise ValueError('original application mismatch')
    if len(extra)!=END-0xa040 or sha(extra)!=EXTRA_SHA:raise ValueError('original extra flash mismatch')
    if len(PAYLOAD)!=48 or sha(PAYLOAD)!=PAYLOAD_SHA:raise ValueError('payload mismatch')
    old=app+extra;out=bytearray(old);off=0x5174-BASE
    if old[off:off+8]!=bytes.fromhex('1b78002b12d00a21'):raise ValueError('stock hook mismatch')
    out[off:off+8]=struct.pack('<HHI',0x4800,0x4700,EXT|1)
    off=EXT-BASE
    if old[off:off+len(PAYLOAD)]!=b'\xff'*len(PAYLOAD):raise ValueError('extension not erased')
    out[off:off+len(PAYLOAD)]=PAYLOAD
    if sha(out)!=EXPECTED:raise ValueError('complete image mismatch')
    return bytes(out)
