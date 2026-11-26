"""Experimental TZM-02 USB HID reader. Enumeration is the default.

The read opcode is recovered from the 2020 Techart updater, not yet verified
on a TZM-02. Never uses that updater's automatic read-then-write callback.
No erase/program protocol is implemented. Test on a disconnected USB dock only.
"""
import argparse
import hashlib
import struct
from pathlib import Path
from offline_patch import SHA256

VID, PID = 0x0483, 0x5710
VIRTUAL_BASE = 0x08000000
APP = 0x5000
STOCK_LEN = 20500
BLOCK = 64
END = (APP + STOCK_LEN + BLOCK - 1) & ~(BLOCK - 1)
READ_HEADER = bytes.fromhex('952768180303')


def read_request(offset):
    if offset % BLOCK or not 0 <= offset < END:
        raise ValueError('unsupported read address')
    return b'\0' + READ_HEADER + struct.pack('<I', VIRTUAL_BASE + offset) + bytes(54)


def read_block(device, offset):
    request = read_request(offset)
    if device.write(request) != len(request):
        raise OSError('short HID request; abort')
    reply = bytes(device.read(65, 2000))
    if len(reply) == 65 and reply[0] == 0:
        reply = reply[1:]
    if len(reply) != BLOCK:
        raise OSError(f'expected 64 bytes of response, got {len(reply)}; abort')
    return reply


def validate_stock(stock):
    if len(stock) != STOCK_LEN or hashlib.sha256(stock).hexdigest() != SHA256:
        raise ValueError('expected exact pinned v1.3.0 binary')


def probe(device, stock):
    validate_stock(stock)
    offsets = (APP, APP+BLOCK, 0x6100)
    for _ in range(2):
        for offset in offsets:
            got = read_block(device, offset)
            if got != stock[offset-APP:offset-APP+BLOCK]:
                raise ValueError(f'firmware mismatch at {offset:#x}; abort without backup')


def backup(device, stock):
    probe(device, stock)
    data = b''.join(read_block(device, x) for x in range(0, END, BLOCK))
    if data[APP:APP+len(stock)] != stock:
        raise ValueError('application mismatch during backup; abort')
    for offset in range(0, END, BLOCK):
        if read_block(device, offset) != data[offset:offset+BLOCK]:
            raise ValueError(f'non-repeatable read at {offset:#x}; abort')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--probe', action='store_true', help='explicitly send experimental read requests')
    parser.add_argument('--backup', type=Path, help='save two matching reads after successful probe')
    parser.add_argument('--stock', type=Path)
    parser.add_argument('--accept-unverified-read', action='store_true', help='acknowledge TZM-02 opcode is not hardware verified')
    args = parser.parse_args()
    import hid
    devices = [d for d in hid.enumerate(VID, PID) if d['vendor_id']==VID and d['product_id']==PID]
    for d in devices:
        print({k:d.get(k) for k in ('vendor_id','product_id','manufacturer_string','product_string','interface_number','usage_page','usage','path')})
    if not (args.probe or args.backup):
        print(f'{len(devices)} matching HID interface(s); no reports sent')
        return
    if not args.accept_unverified_read or not args.stock:
        parser.error('read requires explicit --accept-unverified-read and --stock')
    if len(devices)!=1:
        parser.error('expected exactly one matching interface; no reports sent')
    if args.backup and args.backup.exists():
        parser.error('backup output already exists; no reports sent')
    stock=args.stock.read_bytes()
    validate_stock(stock)
    device=hid.device()
    device.open_path(devices[0]['path'])
    try:
        if args.backup:
            data=backup(device, stock)
            with args.backup.open('xb') as f: f.write(data)
            print(f'Backup {len(data)} bytes, SHA-256 {hashlib.sha256(data).hexdigest()}')
        else:
            probe(device, stock)
            print('PASS: repeated reads match known v1.3.0 blocks; bootloader recovery is not yet demonstrated')
    finally:
        device.close()

if __name__=='__main__':
    main()
