"""Exhaustive decode test for all boot-protect and EEPROM fuse codes."""
import struct
from read_nvm_config import decode,CAPACITY
for boot in range(8):
    for ee in range(8):
        raw=struct.pack("<Q",0xffff0000d5e0c088|boot|(ee<<4))+bytes(56)
        # Clear bits 2:0 and 6:4 in the constant before relying on them.
        r=decode(raw)
        assert r["bootprot_code"]==boot and r["eeprom_code"]==ee
        assert r["bootprot_bytes"]==[32768,16384,8192,4096,2048,1024,512,0][boot]
        assert r["eeprom_reserved_bytes"]==[16384,8192,4096,2048,1024,512,256,0][ee]
        assert int(r["eeprom_start"],16)==CAPACITY-r["eeprom_reserved_bytes"]
for raw in (bytes(64),b"\xff"*64,bytes(7)):
    try:decode(raw)
    except ValueError:pass
    else:raise AssertionError("invalid response accepted")
print("PASS all 64 fuse-code combinations and invalid responses")
