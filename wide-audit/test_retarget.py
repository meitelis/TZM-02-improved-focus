"""Replay adapter instructions with modeled encoder and timer boundaries."""
import install_stock_plus_v2 as v2

from isolate_retry import Firmware, RAM, REFERENCE, SAMPLE, state
from test_v6_subset import ENABLED, LATCH, TARGET
from thumb_subset import UC_HOOK_CODE


def active(image, cal, start, target):
    m = Firmware(image, initial=start, calibration=cal)
    m.exact_mode()
    for _ in range(3):
        m.tick()
    m.motor_off()
    m.command(target)
    m.tick()
    assert m.get(ENABLED) and m.motor_output() * (target - start) > 0
    return m


def functional_state(m):
    # state() includes the count of physical encoder acquisitions in slot 4.
    snapshot = state(m)
    return snapshot[:4] + snapshot[5:]


def thresholds(known, cal):
    """Use a real command dispatcher and a 3x3 relation to the new target."""
    comparisons = 0
    for target in (512, 3200, 6000):
        for distance in (1, 4, 16):
            for before in (-distance, 0, distance):
                for now in (-distance, 0, distance):
                    start = target + before
                    initial_target = target + (120 if before <= 0 else -120)
                    base, test = [active(image, cal, start, initial_target) for image in
                                  (known[v2.NAME], known["retarget"])]
                    for m in (base, test):
                        m.at(target + now)
                    correct = now != 0 and before * now <= 0
                    if correct:
                        # Independent oracle: same V2 target setter supplied with
                        # the current measurement through the stock reader.
                        base.call(0x8930)
                    for m in (base, test):
                        m.command(target)
                    assert functional_state(base) == functional_state(test), (target, before, now)
                    assert test.get(TARGET, 2) == target
                    for m in (base, test):
                        m.tick()
                    assert functional_state(base) == functional_state(test)
                    comparisons += 1
    print(f"PASS {comparisons} cases vs V2 or contemporaneously sampled V2, including equality")


def missed_correction(known, cal):
    for sign in (-1, 1):
        for name in ("stock", v2.NAME, "retarget"):
            m = active(known[name], cal, 3200, 3200 + sign * 200)
            events = []
            for address in (0x740c, 0x8d18, 0x8a48):
                def observe(cpu, pc, size, data):
                    if pc != 0x740c or cpu.r[0] == 0:
                        events.append(pc)
                        if pc == 0x740c:
                            assert bytes(cpu.mem_read(cpu.r[1], 6)) == bytes.fromhex("55000b0000a0")
                m.cpu.hook_add(UC_HOOK_CODE, observe, begin=address, end=address)
            # Valid movement between scheduled samples. The new target is
            # behind the carriage but ahead of the last sampled position.
            target = 3200 + sign * 8
            m.at(3200 + sign * 16)
            m.command(target)
            expected = [0x740c, 0x8d18, 0x8a48] if name == "retarget" else [0x740c, 0x8a48]
            assert events == expected, (name, events)
            m.tick()
            assert m.get(SAMPLE, 4) - target == sign * 8
            if name == "retarget":
                assert m.get(ENABLED) and not m.get(LATCH) and m.motor_output() * sign < 0
                print(f"PASS RC correction at {m.get(SAMPLE,4)} toward {target}, PWM {m.motor_output()}")
                # Prescribed encoder arrival tests normal motor cutoff.
                m.at(target)
                m.tick()
            m.motor_off()
            assert m.get(LATCH)
    print("PASS both baselines stop eight counts out in either direction; RC issues correction")


def unchanged_paths(known, cal):
    for case in ("repeat", "closed", "selector-0", "selector-3", "selector-6", "invalid"):
        base, test = [active(image, cal, 3200, 3400) for image in (known[v2.NAME], known["retarget"])]
        for m in (base, test):
            if case == "closed":
                for _ in range(51):
                    m.packet(0x5101)
                assert not m.get(RAM + 0x82c)
            elif case.startswith("selector"):
                m.packet(0x7e01, selector=int(case[-1]))
            elif case == "invalid":
                m.put(REFERENCE, 10000, 2)
                m.invalid()
            old_reads = m.samples
            m.command(3400 if case == "repeat" else 3208)
            assert m.samples - old_reads == int(case == "invalid" and m is test)
        assert functional_state(base) == functional_state(test), case
    print("PASS repeats, closed gate, alternate selectors and invalid active acquisition")


def timer_frames(known, cal):
    # All 100 timer interrupts per motor interval. Move the virtual encoder
    # by 4 counts every phase so the periodic field identifies the read phase.
    for name in ("stock", v2.NAME, "retarget"):
        m = Firmware(known[name], initial=800, calibration=cal)
        m.exact_mode()
        m.refresh()
        m.put(RAM + 0x82e, 0, 2)
        for phase in range(1, 101):
            m.at(800 + 4 * phase)
            reads, frames = m.samples, len(m.frames)
            m.call(0x5148)
            m.call(0x5cf8)
            m.call(0x5c74)
            assert m.samples - reads == int(phase % 10 == 5)
            assert len(m.frames) - frames == int(phase % 10 == 0)
            if phase % 10 == 0:
                frame = m.frames[-1]
                assert len(frame) == 42 and sum(frame) % 256 == 0
                assert int.from_bytes(frame[2:4], "little") == 200 + phase - 5
        # Foreground delayed over both deadlines. Transmit precedes refresh.
        for phase in range(101, 111):
            m.at(800 + 4 * phase)
            m.call(0x5148)
        m.call(0x5cf8)
        assert int.from_bytes(m.frames[-1][2:4], "little") == 295
        assert m.get(SAMPLE, 4) == 1240
    print("PASS report position age: 5 timer phases normally, 15 with this foreground delay")


def profile_replies(known, cal):
    stock_replies = {}
    for name in ("stock", v2.NAME, "retarget", "crossing"):
        for code in range(0, 121, 8):
            m = Firmware(known[name], initial=3200, calibration=cal)
            m.exact_mode()
            replies = []
            lengths = []
            def size(cpu, pc, width, data):
                lengths.append(cpu.r[2])
            def transmit(cpu, pc, width, data):
                if cpu.r[0] == 0:
                    frame = bytes(cpu.mem_read(cpu.r[1], lengths[-1]))
                    assert sum(frame) % 256 == 0
                    replies.append(frame)
            m.cpu.hook_add(UC_HOOK_CODE, size, begin=0x5e88, end=0x5e88)
            m.cpu.hook_add(UC_HOOK_CODE, transmit, begin=0x740c, end=0x740c)
            packet = bytearray(20)
            packet[2], packet[4], packet[7] = 4, 3, code
            m.cpu.mem_write(RAM + 0x988, packet)
            m.call(0x5dc0)
            m.call(0x5cf8)
            m.packet(0x002c)
            m.packet(0x0008)
            assert list(map(len, replies)) == [8, 50, 14]
            if name == "stock":
                stock_replies[code] = replies.copy()
            else:
                assert replies == stock_replies[code]
            m.command(3208)
            assert m.get(TARGET, 2) == 3208
    for index, offsets in ((1, [21, 25, 26, 34, 38, 40, 47, 49]), (2, [10, 13])):
        frames = [items[index] for items in stock_replies.values()]
        assert [i for i, values in enumerate(zip(*frames)) if len(set(values)) > 1] == offsets
    print("PASS 16 profiles through RX and TX: seven varying data bytes in 0x002c, one in 0x0008")
