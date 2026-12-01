"""Read the SAM D21 user configuration; never change any fuse or flash byte."""
import argparse
import json
from pathlib import Path
import sys
import struct
from full_flash_audit import ROOT,read,geometry,sha,CAPACITY,BASE,KNOWN_END
import dock

USER_ROW=0x00804000
EXPECTED_SHA="cc40ad065187dfe035f4b18194b7da37984bf2adf040044e49839ae0727527e7"

def decode(raw):
    if len(raw)!=64 or raw[:8] in (bytes(8),b"\xff"*8):
        raise ValueError("invalid or sentinel NVM user-row response")
    word=struct.unpack_from("<Q",raw)[0]
    boot=word&7
    eeprom=(word>>4)&7
    boot_bytes=0 if boot==7 else 512<<(6-boot)
    ee_bytes=0 if eeprom==7 else 256<<(6-eeprom)
    return {"user_config_first_8_bytes":raw[:8].hex(),
            "bootprot_code":boot,"bootprot_bytes":boot_bytes,
            "eeprom_code":eeprom,"eeprom_reserved_bytes":ee_bytes,
            "eeprom_start":hex(CAPACITY-ee_bytes),"fused_lock_bits":hex(word>>48)}

def audit(dev,dump):
    if len(dump)!=CAPACITY or sha(dump)!=EXPECTED_SHA:
        raise ValueError("unexpected full-flash backup; stop")
    g=geometry(dev)
    for off in (0,0x4100,0x5000,KNOWN_END,0x1ffc0):
        if read(dev,off)!=dump[off:off+64] or read(dev,BASE+off)!=dump[off:off+64]:
            raise ValueError(f"device differs from saved dump at {off:#x}; stop")
    packet=dock.read_request(USER_ROW)
    if packet[:6]!=bytes.fromhex("952768180303"):
        raise ValueError("unexpected opcode")
    a=dock.exchange(dev,packet)
    b=dock.exchange(dev,packet)
    if a!=b:raise ValueError("nonrepeatable fuse read")
    if geometry(dev)!=g:raise ValueError("geometry changed")
    result=decode(a)
    result["geometry"]=g
    result["dump_sha256"]=sha(dump)
    result["warning"]="Read-only evidence. Neither erased bytes nor fuse geometry proves writable ownership."
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dump",type=Path,required=True)
    a=p.parse_args()
    dump=a.dump.read_bytes()
    if len(dump)!=CAPACITY or sha(dump)!=EXPECTED_SHA:
        p.error("dump differs from the previously reported 128 KiB backup")
    import usb.util
    dev=dock.cold_dock()
    try:result=audit(dev,dump)
    finally:usb.util.dispose_resources(dev)
    print(json.dumps(result,indent=2))
    print("PASS read-only NVM config; no programming, erase or unlock commands sent.")
if __name__=="__main__":main()
