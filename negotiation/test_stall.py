"""Replay a stalled diagnostic erase and one-count encoder chatter offline."""
import json
import sys
from pathlib import Path

from build_negotiation import ROOT, apply, clean, firmware
from test_negotiation import header


def run(specimens, reference):
    backup = specimens / "TZM02-backup-20261126-165713"
    _, images = firmware.images(backup, specimens / "TZM-02-VER-1-3-0.bin")
    calibration = (backup / "calibration.bin").read_bytes()
    sys.path.insert(0, str(reference / "trace"))
    from test_marker import Model, STACK, RETURN, UC_ARM_REG_SP, UC_ARM_REG_LR
    from test_recovery import raw, tap, MODE18, EXTEND
    from test_v6_subset import RAM, ENABLED, PENDING, LATCH, REFERENCE, TARGET

    def manifest(name):
        return json.loads((ROOT / "release" / name).read_text())

    release = apply(images["stock"], manifest("negotiation.json"))
    control = clean.apply(images["stock"], manifest("early2-clean.json"), True)
    candidate = clean.apply(images["stock"], manifest("new-arrival-31.json"), True)

    class Device(Model):
        def __init__(self, image):
            super().__init__(image, initial=800, calibration=calibration)
            self.cpu.mem_map(0x14000, 0xc000)
            self.cpu.mem_write(0x14000, b"\xff" * 0xc000)
            # Execute the real wrapper and primitive; only model NVM status.
            for pc in (0x6850, 0x757c, 0x759c):
                del self.cpu.codehooks[pc]
            self.commands = []
            self.busy_polls = 0
            write = self.cpu._wr

            def controller_write(address, width, value):
                if address == 0x41004018:
                    value = self.get(address, width) & ~value
                if address == 0x41004000:
                    self.commands.append(value & 255)
                    if value & 255 == 2:
                        self.put(0x41004014, 0)
                return write(address, width, value)

            def ready_read(cpu, access, address, width, value, data):
                if self.commands and self.commands[-1] == 2:
                    self.busy_polls += 1

            self.cpu._wr = controller_write
            from thumb_subset import UC_HOOK_MEM_READ
            self.cpu.hook_add(UC_HOOK_MEM_READ, ready_read, begin=0x41004014, end=0x41004014)
            self.exact_mode()

        def service(self):
            self.cpu.reg_write(UC_ARM_REG_SP, STACK)
            self.cpu.reg_write(UC_ARM_REG_LR, RETURN | 1)
            self.cpu.emu_start(self.get(0x8904, 4), RETURN, count=20000)

    for image in (release, control, candidate):
        m = Device(image)
        raw(m, header(0x10, 28))
        m.call(0x8a94)
        for offset in (0x82c, 0x878, 0x879, 0x87a):
            m.put(RAM + offset, 0)
        try:
            for _ in range(12):
                m.service()
        except AssertionError as error:
            assert image is release and "instruction limit" in str(error), error
            assert m.commands == [2] and m.busy_polls > 1000, (m.commands, m.busy_polls)
            print("3.0 still inside diagnostic erase:", error, "READY reads", m.busy_polls)
        else:
            assert image is not release and not m.commands
            m.put(RAM + 0x82c, 1)
            m.command(1200)
            assert m.get(ENABLED) and m.get(PENDING)
            print("Recorder-free service returned and accepted the next move")

    for start, cross, sign in ((800, 1204, 1), (1600, 1196, -1)):
        m = Model(release, initial=start, calibration=calibration)
        m.exact_mode()
        m.command(1200)
        m.at(cross)
        m.refresh()
        m.motor_off()
        for i in range(64):
            m.at(cross + sign * ((i + 1) % 2))
            m.refresh()
            assert m.get(LATCH) == 0
        m.command(start)
        assert m.get(ENABLED) and m.get(PENDING)
    print("3.0: 64 alternating encoder readings suppress settling in both directions; retarget works")

    for start, cross, sign in ((800, 1204, 1), (1600, 1196, -1)):
        m = Model(candidate, initial=start, calibration=calibration)
        m.exact_mode()
        m.command(1200)
        for step in range(12):
            # A continuous one-count coast must not qualify as settled.
            m.at(cross + step * sign)
            m.refresh()
            m.motor_off()
            assert not m.get(LATCH)
        # Step 10 established the current anchor. Step 11 was within one.
        m.at(cross + 10 * sign)
        m.refresh()
        assert m.get(LATCH)
        assert int.from_bytes(m.send()[2:4], "little") == (cross + 10 * sign) // 4
        m.command(start)
        assert m.get(ENABLED) and m.get(PENDING)
    print("3.1: continuous coast rejected, one-count chatter settles, retarget accepted")

    devices = [Device(image) for image in (release, candidate)]
    replies = [tap(m) for m in devices]
    for frame in (header(0x10, 28), header(0x74, 8), header(0x76, 12), MODE18, EXTEND):
        for m in devices:
            raw(m, frame)
        assert replies[0] == replies[1]
    for m in devices:
        assert m.get(TARGET, 2) == 6528
        m.exact_mode()
        m.command(1200)
        m.put(REFERENCE, 10000, 2)
        m.invalid()
        m.refresh()
        m.motor_off()
        assert not m.get(PENDING) and not m.get(LATCH)
        m.at(804)
        m.refresh()
        m.command(400)
        assert m.get(ENABLED) and m.get(TARGET, 2) == 400
    print("PASS staged replies, endpoint selection, invalid feedback shutdown and fresh retarget")


if __name__ == "__main__":
    run(*(Path(x).resolve() for x in sys.argv[1:]))
