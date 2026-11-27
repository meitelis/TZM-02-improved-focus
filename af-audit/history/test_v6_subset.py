"""Run stock, v5 and v6 Thumb code with modeled GPIO, DMA, and a motor plant."""

import argparse
from math import copysign
from pathlib import Path
import random
import sys

from thumb_subset import Uc, UC_ARCH_ARM, UC_MODE_MCLASS, UC_MODE_THUMB
from thumb_subset import UC_HOOK_CODE, UC_HOOK_MEM_READ
from thumb_subset import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0
from thumb_subset import UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP

import precision_v5
import precision_v6 as v6


RAM = 0x20000000
PORT = 0x41004400
PWM = 0x42002000
STACK = RAM + 0x2E28
RETURN = 0x4000
REPORT = RAM + 0x2FC
PENDING, ENABLED, AGE, LATCH = (RAM + offset for offset in (0x765, 0x767, 0x768, 0x76C))
SAMPLE, TARGET, REFERENCE = (RAM + offset for offset in (0x754, 0x75C, 0x750))


class Firmware:
    def __init__(self, image, initial=128, origin=10000, calibration=None):
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for address, size in ((0x4000, 0x10000), (RAM, 0x4000), (0x41004000, 0x1000),
                              (0x42000000, 0x4000), (0x60000000, 0x1000)):
            self.cpu.mem_map(address, size)
        self.cpu.mem_write(v6.BASE, image)
        self.cpu.mem_write(RAM, image[0x9804 - v6.BASE:0xA014 - v6.BASE])
        self.cpu.hook_add(UC_HOOK_MEM_READ, self.sensor_bit, begin=PORT + 0x20, end=PORT + 0x20)
        self.cpu.hook_add(UC_HOOK_CODE, self.peripheral_boundary, begin=0x69F8, end=0x69F8)
        for address in (0x6850, 0x68E8, 0x6970):
            self.cpu.hook_add(UC_HOOK_CODE, self.peripheral_boundary, begin=address, end=address)
        if calibration is not None:
            assert len(calibration) == 64
            self.cpu.mem_write(0x4100, calibration)
            self.call(0x8858)
            origin = self.get(REFERENCE, 2)
            assert 0 <= origin <= 16383
        else:
            # A cold boot uses 0x4100, where the device's saved idle record
            # differs from the .data seed before the stock loader runs.
            self.put(ENABLED, 0)
        self.put(REFERENCE, origin, 2)
        self.put(RAM + 0x82C, 1)
        self.at(initial)
        self.frames = []
        self.saves = []
        self.samples = 0
        self.call(0x8930)

    def get(self, address, size=1, signed=False):
        return int.from_bytes(self.cpu.mem_read(address, size), 'little', signed=signed)

    def put(self, address, value, size=1):
        self.cpu.mem_write(address, (value % (1 << (size * 8))).to_bytes(size, 'little'))

    def at(self, position):
        origin = self.get(REFERENCE, 2)
        raw = origin + round(position)
        if raw >= 16384:
            raw -= 16383
        assert 0 <= raw <= 16383
        self.raw = raw << 2
        self.sensor_index = 15

    def invalid(self):
        self.raw = 8190 << 2  # Invalid with the synthetic reference of 10000.
        self.sensor_index = 15

    def sensor_bit(self, cpu, _access, address, _size, _value, _data):
        bit = (self.raw >> self.sensor_index) & 1
        self.put(address, bit << 11, 4)
        self.sensor_index -= 1
        if self.sensor_index < 0:
            self.samples += 1
            self.sensor_index = 15

    def peripheral_boundary(self, cpu, address, _size, _data):
        if address == 0x69F8:  # Asynchronous SPI write, after firmware checksum.
            ptr = cpu.reg_read(UC_ARM_REG_R1)
            length = cpu.reg_read(UC_ARM_REG_R2)
            self.frames.append(bytes(cpu.mem_read(ptr, length)))
        elif address == 0x6850:  # Calibration write HAL call.
            ptr = cpu.reg_read(UC_ARM_REG_R2)
            self.saves.append((cpu.reg_read(UC_ARM_REG_R1), bytes(cpu.mem_read(ptr, 44))))
        cpu.reg_write(UC_ARM_REG_R0, 0)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def call(self, entry, *arguments):
        for register, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), arguments):
            self.cpu.reg_write(register, value & 0xFFFFFFFF)
        self.cpu.reg_write(UC_ARM_REG_SP, STACK)
        self.cpu.reg_write(UC_ARM_REG_LR, RETURN | 1)
        self.cpu.emu_start(entry | 1, RETURN, count=12000)
        assert self.cpu.reg_read(UC_ARM_REG_PC) == RETURN, hex(entry)
        assert self.cpu.reg_read(UC_ARM_REG_SP) == STACK, hex(entry)
        return self.cpu.reg_read(UC_ARM_REG_R0)

    def packet(self, opcode, selector=0, value=0):
        data = bytearray(20)
        data[2:4] = opcode.to_bytes(2, 'little')
        data[4] = selector
        data[5:7] = (value & 0xFFFF).to_bytes(2, 'little')
        self.cpu.mem_write(RAM + 0x988, bytes(data))
        self.call(0x5DC0)  # DMA receive callback.
        self.call(0x5CF8)

    def command(self, position):
        assert position % 4 == 0
        self.packet(0x000C, value=position // 4)

    def exact_mode(self):
        self.packet(0x7E01, selector=2)
        assert self.get(RAM + 0x831) == 16
        assert self.get(RAM + 0xCB2, 2) == 16

    def tick(self):
        # Execute the real ISR branches for the final feedback and send
        # phases in a motor interval. Earlier report-only phases are elided.
        count = self.get(RAM + 0x82E, 2)
        for advance in (95, 100):
            self.put(RAM + 0x82E, (count + advance - 1) % 2000, 2)
            self.call(0x5148)
            self.call(0x5CF8)
        self.call(0x5C74)

    def refresh(self):
        self.put(RAM + 0x879, 1)
        self.call(0x5CF8)

    def send(self):
        self.put(RAM + 0x87A, 1)
        self.call(0x5CF8)
        assert len(self.frames[-1]) == 42 and sum(self.frames[-1]) % 256 == 0
        return self.frames[-1]

    def motor_output(self):
        powered = tuple(self.get(PORT + pin) & 1 for pin in (0x48, 0x49, 0x52, 0x53))
        assert all(x == powered[0] for x in powered), powered
        if not powered[0]:
            return 0
        a, b, c, d = (self.get(PWM + offset, 4) for offset in (0x44, 0x48, 0x4C, 0x50))
        assert a == d and b == c and min(a, b) == 0 and max(a, b) <= 1280, (a, b, c, d)
        # Compare channels in the positive and negative stock output helpers.
        return b - a

    def motor_off(self):
        assert not self.get(ENABLED) and not any(self.get(PORT + pin) & 1 for pin in (0x48, 0x49, 0x52, 0x53))


def binary_checks(stock, candidate):
    assert len(candidate) == len(stock) == v6.IMAGE_SIZE
    ranges = [(start, start + len(bytes.fromhex(code))) for start, _, code in v6.SECTIONS.values()]
    ranges.append((v6.REPORT_ADDRESS, v6.REPORT_ADDRESS + len(v6.REPORT)))
    ordered = sorted(ranges)
    assert all(left[1] <= right[0] for left, right in zip(ordered, ordered[1:]))
    actual = {i + v6.BASE for i, (a, b) in enumerate(zip(stock, candidate)) if a != b}
    assert all(any(start <= address < end for start, end in ranges) for address in actual)
    assert all(candidate[a - v6.BASE:b - v6.BASE] == stock[a - v6.BASE:b - v6.BASE]
               for a, b in ((0x5000, 0x5C74), (0x5CF8, 0x5D82), (0x5D8C, 0x8858),
                            (0x8884, 0x8930), (0x8A94, 0xA014)))


def commands(stock, prior, candidate):
    for image in (stock, prior, candidate):
        m = Firmware(image)
        for opcode in (0x000C, 0x0608, 0x0609):
            # Byte 1 selects the move path for opcodes 8 and 9; supply it
            # below before consuming the actual DMA callback.
            m.exact_mode()
            m.command(800)
            assert m.get(TARGET, 2) == 800
            if opcode != 0x000C:
                m.cpu.mem_write(RAM + 0x988, bytes((0, 6, opcode & 255, 0, 0, 0x2C, 1)))
                m.call(0x5DC0)
                m.call(0x5CF8)
                assert m.get(TARGET, 2) == 1200
        for target, expected in ((-131072, 128), (131068, 6528)):
            m.command(target)
            assert m.get(TARGET, 2) == expected
        for selector, state in ((6, 14), (3, 18), (1, 4)):
            m.packet(0x7E01, selector=selector)
            assert m.get(RAM + 0x831) == state
            for reference, expected in ((0, 6528), (832, 6528), (833, 128), (1632, 128)):
                m.put(RAM + 0xAC2, reference, 2)
                m.command(800)
                assert m.get(TARGET, 2) == expected


def adversarial(stock, prior, candidate, settle_services=2, capture_band=4, reset_age_on_progress=True):
    for image in (stock, prior, candidate):
        m = Firmware(image)
        m.exact_mode()
        m.command(800)
        for _ in range(51):
            m.tick()
        m.motor_off()
        assert m.get(LATCH) == int(image is stock)
    m = Firmware(prior, initial=800)
    m.exact_mode()
    for _ in range(5):
        m.command(800)
        m.tick()
    assert m.get(PENDING) and not m.get(LATCH)
    m = Firmware(candidate, initial=800)
    m.exact_mode()
    m.command(800)
    m.tick()
    assert m.get(PENDING) and not m.get(LATCH)
    m.motor_off()
    m.command(800)
    m.tick()
    for _ in range(settle_services - 2):
        assert m.get(PENDING) and not m.get(LATCH)
        m.tick()
    assert not m.get(PENDING) and m.get(LATCH)
    m.command(1200)
    m.tick()
    positive = m.motor_output()
    assert positive > 0
    m.command(400)
    m.tick()
    assert m.motor_output() < 0
    remaining = 50 - m.get(AGE, 2)
    for i in range(remaining + 1):
        m.command(400)
        m.tick()
        if i < remaining:
            assert m.get(PENDING)
    m.motor_off()
    assert not m.get(PENDING) and not m.get(LATCH)
    assert all(m.get(RAM + 0x774 + offset, 4) == 0 for offset in (12, 16, 20, 52))
    m.command(1200)
    m.tick()
    assert m.motor_output() == positive
    m.invalid()
    m.refresh()
    m.motor_off()
    assert not m.get(PENDING) and not m.get(LATCH)
    assert int.from_bytes(m.send()[2:4], 'little') == 200
    m.at(735)
    m.refresh()
    assert int.from_bytes(m.send()[2:4], 'little') == 183
    m.command(736)
    m.tick()
    m.invalid()
    m.tick()
    m.motor_off()
    assert not m.get(PENDING) and not m.get(LATCH)
    m.at(736)
    m.command(736)
    m.tick()
    m.at(736 + capture_band)
    m.tick()  # Drift in tolerance requires a new identical sample.
    assert m.get(PENDING) and not m.get(LATCH)
    m.tick()
    for _ in range(settle_services - 2):
        assert m.get(PENDING) and not m.get(LATCH)
        m.tick()
    assert not m.get(PENDING) and m.get(LATCH)
    m.put(RAM + 0x938, 1)
    m.call(0x5C74)
    assert len(m.saves) == 1 and m.saves[0][0] == 0x4100 and not m.get(RAM + 0x938)

    # Distinct targets must still be accepted during the same stalled move.
    # Retargets cannot renew the budget when the position has not moved.
    m = Firmware(candidate, initial=800)
    m.exact_mode()
    for i in range(51):
        target = 1200 if i % 2 else 400
        m.command(target)
        assert m.get(TARGET, 2) == target
        m.tick()
    m.motor_off()
    assert not m.get(PENDING) and not m.get(LATCH)
    m.command(1200)
    m.tick()
    m.at(840)
    m.tick()
    assert m.get(AGE, 2) == 2
    m.command(1240)
    assert m.get(AGE, 2) == (0 if reset_age_on_progress else 2) and m.get(ENABLED)


def scheduling(candidate, calibration):
    m = Firmware(candidate)
    m.exact_mode()
    m.command(1200)
    for _ in range(200):
        m.call(0x5148)
    assert m.get(RAM + 0x830) == 1 and m.get(AGE, 2) == 0
    m.call(0x5C74)
    assert m.get(AGE, 2) == 1  # Two ISR deadlines collapse into one service flag.
    m.put(RAM + 0x849, 50)
    m.packet(0x5101)
    assert not m.get(RAM + 0x82C)  # Actual stock reporting gate, independent of motor enable.
    assert m.get(ENABLED) and m.get(PENDING)
    for _ in range(50):
        m.tick()
    m.motor_off()
    m.call(0x5120)  # Stock timer callback reenables report scheduling.
    m.command(400)
    m.tick()
    assert m.get(ENABLED)
    power_restored = Firmware(candidate, calibration=calibration)
    power_restored.motor_off()
    assert not power_restored.get(PENDING)

    if calibration is None:
        calibration = candidate[0x4804 + 0x748:0x4804 + 0x774].ljust(64, b'\0')
    interrupted = bytearray(calibration)
    interrupted[29] = interrupted[31] = 1
    power_restored.cpu.mem_write(0x4100, bytes(interrupted))
    power_restored.call(0x8858)
    restored = bytearray(power_restored.cpu.mem_read(RAM + 0x748, 44))
    assert not restored[29] and not restored[31]
    interrupted[29] = interrupted[31] = 0
    assert restored == interrupted[:44]
    power_restored.tick()
    power_restored.motor_off()


def speed_map(stock, candidate):
    baseline = Firmware(stock)
    m = Firmware(candidate)
    previous = 0
    for error in range(10001):
        m.put(RAM + 0x764, 1)
        baseline.put(RAM + 0x764, 1)
        forward = m.call(0x8998, error)
        assert previous <= forward <= baseline.call(0x8998, error) <= 200
        m.put(RAM + 0x764, 2)
        assert m.call(0x8998, -error) == ((-forward) & 0xFFFFFFFF)
        previous = forward
    for direction in (0, 3, 255):
        m.put(RAM + 0x764, direction)
        assert m.call(0x8998, 6400) == 0


class Plant:
    def __init__(self, position, gain, response, breakaway=0):
        self.position = position
        self.velocity = 0.0
        self.gain = gain
        self.response = response
        self.breakaway = breakaway

    def step(self, pwm):
        effective = copysign(max(0, abs(pwm) - self.breakaway), pwm)
        self.velocity += self.response * (effective * self.gain - self.velocity)
        self.position += self.velocity
        if self.position <= 128 or self.position >= 6528:
            self.position = min(6528, max(128, self.position))
            self.velocity = 0


def closed_loop(image, start, target, gain, response, breakaway=0):
    m = Firmware(image, initial=start)
    m.exact_mode()
    m.tick()  # Let the parked service initialize motor position history.
    m.command(target)
    plant = Plant(start, gain, response, breakaway)
    for cycle in range(1, 52):
        m.at(plant.position)
        m.tick()
        plant.step(m.motor_output())
        if not m.get(PENDING):
            m.motor_off()
            return cycle, round(plant.position), bool(m.get(LATCH))
    raise AssertionError('single move exceeded the service cap')


def randomized(candidate):
    rng = random.Random(602)
    m = Firmware(candidate, initial=2000)
    m.exact_mode()
    for _ in range(3000):
        if rng.randrange(4) == 0:
            m.command(4 * rng.randrange(32, 1633))
        if rng.randrange(40) == 0:
            m.invalid()
        else:
            m.at(rng.randrange(128, 6529))
        m.tick()
        m.motor_output()
        assert m.get(AGE, 2) <= 50
        if not m.get(PENDING):
            m.motor_off()


def tests(stock, calibration=None, report_only=False):
    candidate = v6.patch(stock)
    prior = precision_v5.patch(stock)
    binary_checks(stock, candidate)
    commands(stock, prior, candidate)
    adversarial(stock, prior, candidate)
    scheduling(candidate, calibration)
    speed_map(stock, candidate)
    randomized(candidate)
    print('PASS: mapped binary changes, DMA command dispatch, endpoint/clamp, repeated commands, reversal,')
    print('timeout, invalid feedback, output shutdown, report checksum, PID restart, timer gate,')
    print('20,002 speed inputs compared in both directions and 3,000 mixed command/service cycles')
    outcomes = {'full stroke': [], 'fine/intermediate': []}
    for gain, response, friction in ((1, .25, 0), (2, .2, 0), (3, .15, 0), (2, .2, 90), (5, .25, 120)):
        for start, target in ((128, 6528), (6528, 128), (3200, 3240), (3200, 3000)):
            trip = (start, target, gain, response, friction)
            result = closed_loop(candidate, *trip)
            assert not result[2] or abs(result[1] - target) <= 4
            outcomes['full stroke' if abs(target - start) == 6400 else 'fine/intermediate'].append(result[2])
            print(f'{trip}: stock {closed_loop(stock, *trip)}, v5 {closed_loop(prior, *trip)}, v6 {result}')
    for label, results in outcomes.items():
        print(f'V6 modeled {label} settled: {sum(results)}/{len(results)}')
    if not all(all(results) for results in outcomes.values()):
        print('FAIL: modeled settling gate. Image is for offline review.', file=sys.stderr)
        return report_only
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stock', type=Path)
    parser.add_argument('--calibration', type=Path, help='optional private device backup record')
    parser.add_argument('--report-only', action='store_true', help='collect results without enforcing the modeled settling gate')
    args = parser.parse_args()
    sys.exit(not tests(args.stock.read_bytes(), args.calibration.read_bytes() if args.calibration else None,
                       args.report_only))
