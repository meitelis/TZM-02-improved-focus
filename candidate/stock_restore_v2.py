"""TZM-02 stock restoration and application rollback; read-only by default.

Uses the independently recovered bootloader protocol. Only pinned stock v1.3.0
can be written, never the experimental firmware. Explicit recovery permits a
different application only when the protected prefix matches. Device-side write behavior
and full restoration have not yet been validated on hardware.
"""
import argparse
import hashlib
import struct
from pathlib import Path
SHA256 = "b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e"

APP = 0x5000
END = 0xA040
PAGE = 64
MAGIC = bytes.fromhex('95276818')
VID, PID = 0x0483, 0x5710


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inputs(folder, stock_path):
    stock = stock_path.read_bytes()
    prefix = (folder / 'boot-config.bin').read_bytes()
    app = (folder / 'application.bin').read_bytes()
    cal = (folder / 'calibration.bin').read_bytes()
    combined = (folder / 'flash-prefix.bin').read_bytes()
    if len(stock) != 20500 or digest(stock) != SHA256:
        raise ValueError('not the pinned stock v1.3.0')
    if len(prefix) != APP or len(app) != END-APP or len(cal) != PAGE:
        raise ValueError('unexpected backup sizes')
    if app[:len(stock)] != stock or combined != prefix + app or cal != prefix[0x4100:0x4140]:
        raise ValueError('inconsistent backup')
    if prefix[0x4000:0x4003] != bytes((1,3,0)):
        raise ValueError('unexpected stock metadata')
    return prefix, app


def read_request(address):
    return (MAGIC + b'\x03\x03' + struct.pack('<I', address)).ljust(PAGE,b'\0')


def exchange(dev, packet):
    assert len(packet) == PAGE
    if dev.write(0x01, packet, timeout=5000) != PAGE:
        raise OSError('short USB write')
    reply = bytes(dev.read(0x81, PAGE, timeout=5000))
    if len(reply) != PAGE:
        raise OSError('short USB reply')
    return reply


def read_range(dev, start, end):
    return b''.join(exchange(dev, read_request(0x08000000 + off))
                    for off in range(start,end,PAGE))


def preflight(dev, prefix, app, allow_application_mismatch=False):
    if read_range(dev,0,APP) != prefix:
        raise ValueError('protected bootloader/metadata/configuration differs from backup; no programming allowed')
    live = read_range(dev,APP,END)
    if live != app and not allow_application_mismatch:
        raise ValueError('application differs; explicit --recover-application required')
    if live != app:
        print('Application differs from stock; SHA-256:',digest(live))
    # The bootloader copies 64 bytes from report offset six (58 supplied bytes,
    # then six adjacent SRAM bytes). The first four of the extra bytes are the
    # last read address, the final two are at 0x200005B0. Observe the latter,
    # then leave the read address at exactly zero before sending any start.
    tail = exchange(dev, read_request(0x200005B0))[:2]
    if exchange(dev, read_request(0)) != prefix[:PAGE]:
        raise ValueError('direct flash address zero does not match backup')
    if prefix[0x403A:0x4040] != b'\0'*4 + tail:
        raise ValueError('metadata overread would change existing bytes; no programming allowed')


def packets(prefix,app):
    if len(prefix)!=APP or len(app)!=END-APP:
        raise ValueError('unexpected image bounds')
    if prefix[0x403A:0x403E] != b'\0'*4:
        raise ValueError('unexpected stored metadata address')
    yield MAGIC+b'\x01\x01'+prefix[0x4000:0x403A]
    for offset in range(0,len(app),PAGE):
        yield app[offset:offset+PAGE]


def program_stock(dev,prefix,app):
    for i,packet in enumerate(packets(prefix,app)):
        # Never retry a report: after a timeout the write pointer is unknown.
        # No read requests or other packets are safe until a physical reset.
        if exchange(dev,packet) != packet:
            raise OSError(f'echo mismatch at packet {i}; reset required')
        if i%32==0 or i==len(app)//PAGE:
            print(f'Programming packet {i}/{len(app)//PAGE}',flush=True)


def enumerate_devices():
    import usb.core
    import usb.backend.libusb0
    backend=usb.backend.libusb0.get_backend()
    if backend is None:
        raise RuntimeError('libusb0 backend unavailable')
    return list(usb.core.find(find_all=True,idVendor=VID,idProduct=PID,backend=backend))


def connect():
    devices=enumerate_devices()
    if len(devices)!=1:
        raise RuntimeError('expected exactly one TZM-02')
    dev=devices[0]
    intf=dev.get_active_configuration()[(0,0)]
    endpoints={(ep.bEndpointAddress, ep.bmAttributes&3,ep.wMaxPacketSize) for ep in intf}
    if intf.bInterfaceClass!=3 or endpoints!={(0x01,3,64),(0x81,3,64)}:
        raise RuntimeError('unexpected USB descriptors')
    return dev


def cold_dock():
    input("Disconnect the adapter USB dock, then press Enter. ")
    if enumerate_devices():
        raise RuntimeError("device still enumerated; no USB reports sent")
    input("Reconnect the dock, wait for Windows enumeration, then press Enter. ")
    return connect()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('backup',type=Path)
    p.add_argument('stock',type=Path)
    p.add_argument('--write-stock',action='store_true',help='explicitly authorize stock programming')
    p.add_argument('--recover-application',action='store_true',help='allow rollback of a different application, never a different protected prefix')
    a=p.parse_args()
    prefix,app=inputs(a.backup,a.stock)
    import usb.util
    dev=cold_dock()
    try:
        preflight(dev,prefix,app,a.recover_application)
        print('PASS: protected prefix, application policy and metadata-tail preconditions')
        print('Plan: 1 metadata start packet plus',len(app)//PAGE,'application pages')
        if not a.write_stock:
            print('Read-only preflight complete; no programming reports sent.')
            return
        if input('Type RESTORE STOCK to program the backed-up stock firmware: ') != 'RESTORE STOCK':
            print('Cancelled without programming.')
            return
        # Recheck after user confirmation, leaving the read address zero.
        preflight(dev,prefix,app,a.recover_application)
        try:
            program_stock(dev,prefix,app)
        except BaseException:
            print('ABORT: unplug USB immediately. Do not send further packets or mount the adapter on a camera. Recovery required.',flush=True)
            raise
    finally:
        usb.util.dispose_resources(dev)
    print("All reports acknowledged (not verified). A physical reset is mandatory before reading.")
    dev=cold_dock()
    try:
        # Verification only. Any unexpected result fails and leaves recovery unproven.
        if read_range(dev,0,APP)!=prefix or read_range(dev,APP,END)!=app:
            raise ValueError('POST-WRITE MISMATCH: do not use on camera; investigate recovery')
        print('PASS: all backed-up bytes verified after stock programming and cold reconnect')
    finally:
        usb.util.dispose_resources(dev)

if __name__=='__main__':
    main()
