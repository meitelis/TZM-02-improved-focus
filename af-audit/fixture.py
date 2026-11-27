"""Unicorn hardware model adapted from the project v6.7 archive test_precision_v6.py."""
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0
from unicorn.arm_const import UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP


BASE = 0x5000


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
        for address, size in ((0x4000, 0x7000), (RAM, 0x4000), (0x41004000, 0x1000),
                              (0x42000000, 0x4000), (0x60000000, 0x1000)):
            self.cpu.mem_map(address, size)
        self.cpu.mem_write(BASE, image)
        self.cpu.mem_write(RAM, image[0x9804 - BASE:])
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


