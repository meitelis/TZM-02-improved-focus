"""Guarded TZM-02 USB dock protocol. Read-only until explicitly programmed."""
import hashlib
import struct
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


def preflight(dev, prefix, app):
    if read_range(dev,0,APP) != prefix:
        raise ValueError('protected bootloader/metadata/configuration differs from backup; no programming allowed')
    live = read_range(dev,APP,END)
    if live != app:
        raise ValueError('application differs from expected image; no programming allowed')
    # The bootloader copies 64 bytes from report offset six (58 supplied bytes,
    # then six adjacent SRAM bytes). The first four of the extra bytes are the
    # last read address, the final two are at 0x200005B0. Observe the latter,
    # then leave the read address at exactly zero before sending any start.
    tail = exchange(dev, read_request(0x200005B0))[:2]
    if exchange(dev, read_request(0)) != prefix[:PAGE]:
        raise ValueError('direct flash address zero does not match backup')
    if prefix[0x403A:0x4040] != b'\0'*4 + tail:
        raise ValueError('metadata overread would change existing bytes; no programming allowed')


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


ROW_END = 0xff00
READ_END = 0x14000

def full_preflight(dev,prefix,source,original):
    if len(source)!=READ_END-APP or len(original)!=len(source):raise ValueError('wrong image extent')
    tail=read_range(dev,END,READ_END)
    if tail[ROW_END-END:]!=original[ROW_END-APP:]:raise ValueError('flash outside writable range differs; no programming')
    if tail!=source[END-APP:]:raise ValueError('extended flash differs from expected image; no programming')
    # Must be last: this leaves the bootloader read address zero.
    preflight(dev,prefix,source[:END-APP])

def packets(prefix,target):
    if len(prefix)!=APP or len(target)!=READ_END-APP or prefix[0x403a:0x403e]!=bytes(4):raise ValueError('wrong image or metadata')
    yield MAGIC+b'\x01\x01'+prefix[0x4000:0x403a]
    for off in range(0,ROW_END-APP,PAGE):yield target[off:off+PAGE]

def program(dev,prefix,target):
    for n,p in enumerate(packets(prefix,target)):
        if exchange(dev,p)!=p:raise OSError(f'echo mismatch at packet {n}; physical reset required')
        if n%32==0 or n==(ROW_END-APP)//PAGE:print(f'Programming packet {n}/{(ROW_END-APP)//PAGE}',flush=True)

def verify(dev,prefix,target):
    if read_range(dev,0,APP)!=prefix or read_range(dev,APP,READ_END)!=target:raise ValueError('post-write verification failed; do not mount on camera')
