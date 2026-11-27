"""Dependency-free reproduction of the pinned v6.1 and v6.2 applications.
The embedded v6.1 bytes were assembled with Clang/LLD and verified against
its original Keystone-produced whole-image SHA-256. Two alignment NOPs
were normalized to the exact original bytes; no semantic substitutions.
"""
from pathlib import Path
import hashlib, ast
import precision_v6 as v6
V61_SHA='d80b373e5cd83e39e2f5e2723e4ada03b9a84caa05a718ab1d8237892b4ecdc7'
REGIONS={
'speed':(0x8998,0x89e0,'0e4a1278013a012a16d80146002800da40420b4a904206d9c832904201d9c82202e0642200e032228008904200d91046002900da40427047002070476407002090010000'),
'velocity':(0x8d60,0x8dc8,'70b5846ae500426b5218aa4200dd2a466d42aa4200da2a464263c900521800230361002a01da52420123d208a24200d92246802a09d2642555434035ed0904d0044e3688c660056180221046002b00d0404270bd2e080020'),
'motor':(0x8c30,0x8c8c,'70b5144d144ea98ab48d0c1b24b22c83b1852722aa5c002a1ad0a88b401a00b2fff7a2fe011b2846343000f081f83063002806dd0446fff743ff2046fff790ff06e040420446fff763ff2046fff7b0ff70bd00bf4007002040090020'),
'poll':(0x8c8c,0x8cb4,'06480269002a08d005490988c368c91a02d57d231b01c9189ce67047740700202e080020'),
'cutoff':(0x89e0,0x89f4,'914203d30022026110b520e27047'),
'rest':(0x8a78,0x8a94,'00f008f9044b1878002803d000201870fdf7d4f870bd00bf38090020'),
'service':(0x5c74,0x5cf8,'70b54b4d2879002836d0002028711b4ca189ea8b8a1a2282e983607f002829d002f04cfe002827d0208c322811d2144ee168a28a521a0332062a12d8227f032a0ad3b38d994207d101322277062a0dd3012002f09ffe0fe0b185022002f09afe04e0d20f0132227702f08afe208c0130208401e002f0a2ff02f0c4fe4807002040090020'),
}
def digest(data):return hashlib.sha256(data).hexdigest()
def apply(data,regions):
 out=bytearray(data)
 for name,(start,end,blob) in regions.items():
  if isinstance(blob,str):blob=bytes.fromhex(blob)
  if not 0x5000<=start<start+len(blob)<=end<=0x9804:raise ValueError(name+' outside allocated bounds')
  out[start-0x5000:start-0x5000+len(blob)]=blob
 assert len(out)==len(data)
 return bytes(out)
def v61(stock):
 data=apply(v6.patch(stock),REGIONS)
 if digest(data)!=V61_SHA:raise ValueError('v6.1 does not match the pinned original')
 return data
def v62(stock):
 # Read literal replacements directly; original builder imports Keystone.
 from test_v62_leaf import load_regions
 base=v61(stock);a,b,pi=REGIONS['velocity'];assert a+len(bytes.fromhex(pi))<=0x8db8
 result=apply(base,load_regions())
 if digest(result)!='c393634b4342256cd54940f7a2ef57db55f5a11b41fef092dc4290795dd8112b':raise ValueError('unexpected v6.2 output')
 return result
if __name__=='__main__':
 import sys
 stock=Path(sys.argv[1]).read_bytes()
 print('v6.1',digest(v61(stock)))
 print('v6.2',digest(v62(stock)))
