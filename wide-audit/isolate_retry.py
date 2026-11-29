"""Offline isolation of the transient encoder retry. No flashable image is produced.

Run: python wide-audit/isolate_retry.py STOCK.bin BACKUP/application.bin BACKUP/calibration.bin
The extended memory is a synthetic emulator fixture, NOT a flash backup.
"""
from pathlib import Path
import random
import struct
import sys
from hashlib import sha256

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'af-audit' / 'history'), str(root / 'protocol-fix')]
from test_v6_subset import Firmware, RAM, SAMPLE, REFERENCE, PORT, PWM
from thumb_subset import UC_HOOK_CODE
import protocol_build as protocol

def digest(data):
    return sha256(data).hexdigest()

def retry_model(stock, app):
    assert digest(stock) == 'b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e'
    assert digest(app) == protocol.gate.STOCK_APP_SHA and app[:len(stock)] == stock
    assert digest(protocol.PAYLOAD) == protocol.PAYLOAD_SHA
    off = protocol.HOOK - protocol.BASE
    assert app[off:off+4] == struct.pack('<I', 0x8931)
    ext = protocol.EXT - protocol.BASE
    image = bytearray(app.ljust(ext, b'\xff') + protocol.PAYLOAD)
    image[off:off+4] = struct.pack('<I', protocol.EXT | 1)
    assert [i for i in range(len(app)) if image[i] != app[i]] == [off, off+1]
    return bytes(image)

def state(m):
    return (bytes(m.cpu.mem_read(RAM, 0xe24)),
            bytes(m.cpu.mem_read(PORT, 0x100)),
            bytes(m.cpu.mem_read(PWM, 0x100)),
            m.motor_output(), m.samples, list(m.frames), list(m.saves))

def phase(m, p):
    m.put(RAM+0x82e, p-1, 2)
    m.call(0x5148)
    m.call(0x5cf8)
    if p % 100 == 0:
        m.call(0x5c74)

def parity(stock, retry, cal):
    a, b = [Firmware(x, initial=800, calibration=cal) for x in (stock, retry)]
    rng = random.Random(217)
    steps = 0
    def both(action, label):
        nonlocal steps
        for m in (a, b):
            action(m)
        assert state(a) == state(b), (steps, label)
        steps += 1
    # Cover all observed selector states, repeated commands, changes of direction,
    # and the actual stock report-gate callback. No claim about wire semantics.
    for selector in (2, 3, 6, 0, 2):
        both(lambda m: m.packet(0x7e01, selector=selector), ('selector', selector))
        for ref in (0, 832, 833, 1632):
            both(lambda m: m.put(RAM+0xac2, ref, 2), ('reference', ref))
            for target in (1200, 1200, 800, 400, 804, 800):
                both(lambda m: m.command(target), ('target', target))
                pos = rng.choice((128, 400, 800, 804, 1200, 6528))
                both(lambda m: m.at(pos), ('position', pos))
                for p in (5, 95, 100):
                    both(lambda m: phase(m, p), ('phase', p))
    both(lambda m: m.put(RAM+0x834, 1), 'save-needed')
    for _ in range(52):
        both(lambda m: m.packet(0x5101), 'stock parking sequence')
    assert a.get(RAM+0x82c) == 0
    both(lambda m: m.call(0x5120), 'stock gate reopen')
    assert a.get(RAM+0x82c) == 1
    print('PASS retry-only valid-read parity:', steps, 'state comparisons', flush=True)

def transient(stock, retry, cal):
    def setup(image, target, reads):
        m = Firmware(image, initial=800, calibration=cal)
        m.exact_mode()
        m.put(REFERENCE, 10000, 2)
        m.at(800)
        m.refresh()
        m.command(target)
        it = iter(reads)
        seen = []
        def feed(cpu, addr, size, data):
            raw = next(it)
            seen.append(raw)
            m.raw = raw << 2
            m.sensor_index = 15
        m.cpu.hook_add(UC_HOOK_CODE, feed, begin=0x8d18, end=0x8d18)
        m.refresh()
        assert seen == reads
        return m
    for target in (400, 1200):
        a = setup(stock, target, [8190])
        b = setup(retry, target, [8190, 10800])
        c = setup(stock, target, [10800])
        assert a.get(SAMPLE, 4) == 0 and b.get(SAMPLE, 4) == c.get(SAMPLE, 4) == 800
        assert b.send() == c.send()
        for m in (b, c):
            m.put(RAM+0x830, 1)
            m.call(0x5c74)
        assert b.motor_output() == c.motor_output()
        print('PASS retry-only transient correction:', target, 'PWM', b.motor_output(), flush=True)
    a = setup(stock, 1200, [8190])
    b = setup(retry, 1200, [8190, 8190])
    assert a.get(SAMPLE, 4) == b.get(SAMPLE, 4) == 0 and a.send() == b.send()
    print('PASS retry-only persistent invalid read preserves stock fallback', flush=True)

def direction_diagnostics(stock, retry, cal):
    """Diagnose sign of stock PWM, not physical torque or optical motion."""
    def trace(image, target, warm, previous=None, clear=False):
        m = Firmware(image, initial=800, calibration=cal)
        m.exact_mode()
        for _ in range(warm):
            m.tick()
        if previous is not None:
            m.command(previous)
            for _ in range(51):
                m.tick()
            m.motor_off()
            for _ in range(3):
                m.tick()
        before = m.get(RAM+0x7a8, 4, signed=True)
        if clear:
            m.put(RAM+0x7a8, 0, 4)
        m.command(target)
        direction = m.get(RAM+0x764)
        assert m.get(RAM+0x75c, 2) == target
        outputs = []
        for _ in range(6):
            m.tick()
            outputs.append(m.motor_output())
        return before, direction, outputs

    for warm in (0, 3):
        for target in (400, 1200):
            a, b = [trace(image, target, warm) for image in (stock, retry)]
            assert a == b
            print('DIAG first command', 'warm cycles', warm, 'target', target,
                  'accumulator/direction/PWM', a, flush=True)
    for previous, target in ((400, 1200), (1200, 400), (128, 6528), (6528, 128)):
        a, b = [trace(image, target, 3, previous) for image in (stock, retry)]
        c = trace(stock, target, 3, previous, clear=True)
        assert a == b
        assert all(p*(target-800) < 0 for p in a[2]), a
        assert all(p*(target-800) > 0 for p in c[2]), c
        print('PASS stock timeout reversal reproduced', previous, '->', target,
              'stock', a, 'accumulator zeroed in RAM only', c, flush=True)

def timeout_model(app):
    """Emulator-only hook at the timeout stop call, not the arrival stop call."""
    assert digest(app) == protocol.gate.STOCK_APP_SHA
    hook, ext = 0x5cc8, 0xf980
    off = hook - protocol.BASE
    assert app[off:off+4] == bytes.fromhex('094b9847')
    assert app[0x5cc2-protocol.BASE:0x5cc6-protocol.BASE] == bytes.fromhex('0b4b9847')
    # BL to a stub that clears the retained output accumulator then tail
    # branches to the original shutdown routine, keeping the return address.
    displacement = ext - (hook + 4)
    assert 0 <= displacement < (1 << 22) and displacement % 2 == 0
    branch = struct.pack('<HH', 0xf000 | (displacement >> 12),
                         0xf800 | ((displacement >> 1) & 0x7ff))
    stub = bytes.fromhex('024b00221a60024b1847c046a8070020958a0000')
    image = bytearray(app.ljust(ext-protocol.BASE, b'\xff') + stub)
    image[off:off+4] = branch
    return bytes(image)

def timeout_isolation(stock, app, cal, model=None):
    if model is None:
        model = timeout_model(app)
    # First check exact equivalence for arrivals, repeated requests and
    # normal direction reversals that do not reach the timeout.
    a, b = [Firmware(im, initial=800, calibration=cal) for im in (stock, model)]
    for m in (a, b):
        m.exact_mode()
    for target, positions in ((1200, (800, 900, 1100, 1200)),
                              (400, (1200, 1000, 600, 400)),
                              (804, (400, 600, 800, 804)),
                              (800, (804, 800))):
        for m in (a, b):
            m.command(target)
        assert state(a) == state(b)
        for pos in positions:
            for m in (a, b):
                m.at(pos)
                m.tick()
            assert state(a) == state(b), (target, pos)
    print('PASS timeout-only hook leaves normal arrivals and reversals unchanged', flush=True)
    for old, new in ((400, 1200), (1200, 400), (128, 6528), (6528, 128)):
        a, b = [Firmware(im, initial=800, calibration=cal) for im in (stock, model)]
        for m in (a, b):
            m.exact_mode()
            for _ in range(3):
                m.tick()
            m.command(old)
        for i in range(50):
            for m in (a, b):
                m.tick()
            assert state(a) == state(b), ('before deadline', i)
        for m in (a, b):
            m.tick()
            m.motor_off()
        original = a.get(RAM+0x7a8, 4, signed=True)
        assert original and b.get(RAM+0x7a8, 4) == 0
        # Match the exact manually cleared stock state; nothing else changes.
        a.put(RAM+0x7a8, 0, 4)
        assert state(a) == state(b)
        for m in (a, b):
            for _ in range(3):
                m.tick()
            m.command(new)
        for _ in range(6):
            for m in (a, b):
                m.tick()
            assert state(a) == state(b)
            assert b.motor_output()*(new-800) > 0
        print('PASS timeout-only recovery', old, '->', new,
              'old accumulator', original, 'PWM', b.motor_output(), flush=True)

if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 4:
        raise SystemExit(__doc__)
    stock, app, cal = [Path(p).read_bytes() for p in sys.argv[1:]]
    assert len(cal) == 64
    image = retry_model(stock, app)
    transient(stock, image, cal)
    parity(stock, image, cal)
    direction_diagnostics(stock, image, cal)
    timeout_isolation(stock, app, cal)
