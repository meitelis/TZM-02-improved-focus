"""Offline AF-loop experiment. Inputs are local. No device or image output."""
import argparse
from hashlib import sha256
from math import copysign, pi, sin
from pathlib import Path

import install_stock_plus_v2 as v2
import test_retarget as paths
from isolate_retry import Firmware, RAM, SAMPLE
from test_v6_subset import ENABLED, Plant


# Existing plant settings from af-audit/history/test_v6_subset.py. The loads,
# time base and encoder-to-glass relationship are illustrative.
LOADS = ((1, .25, 0), (2, .2, 0), (3, .15, 0), (2, .2, 90), (5, .25, 120))
HEX_BASE = 0x5000


def assemble_inputs(backup, stock, retarget, crossing):
    _, _, images = v2.images(backup, stock)
    base = images[v2.NAME]
    assert v2.v1.digest(base) == "fd208b8e0cba86947c7440a6e259d69a4cc243649b40b5009429a582c492eeb0"
    code = retarget.read_bytes()
    assert sha256(code).hexdigest() == "e781e415b9bde192aefe87c697dae4a144553b92794ca67bb285a97aaddeef61"
    offset = v2.EXT - HEX_BASE
    assert base[offset:offset + len(code)] == v2.PAYLOAD.ljust(len(code), b"\xff")
    images["retarget"] = base[:offset] + code + base[offset + len(code):]
    code = crossing.read_bytes()
    assert sha256(code).hexdigest() == "1f84b0e7b9b0d44a5bc31083b0b408ff88c73a685cdd38072e937e04a43816ee"
    model = bytearray(base)
    hook = 0x5db8 - HEX_BASE
    offset = 0xfb00 - HEX_BASE
    assert model[hook:hook + 4] == (0x8a09).to_bytes(4, "little")
    assert model[offset:offset + len(code)] == b"\xff" * len(code)
    model[hook:hook + 4] = (0xfb01).to_bytes(4, "little")
    model[offset:offset + len(code)] = code
    images["crossing"] = bytes(model)
    return images


def lost_motion(glass, encoder):
    # A synthetic play operator. Only the encoder is visible to firmware.
    return max(encoder - 4, min(encoder + 4, glass))


def service(m, phase):
    # In this fixture only every fifth ISR phase sets a flag. No asynchronous
    # DMA, other tasks or real-time budgets are inferred from this shortcut.
    m.put(RAM + 0x82e, (phase - 1) % 2000, 2)
    m.call(0x5148)
    m.call(0x5cf8)
    m.call(0x5c74)


def reversal(image, cal, load, sign):
    m = paths.active(image, cal, 3200, 3200 + sign * 400)
    plant = Plant(3200, *load)
    glass = plant.position
    for cycle in range(60):
        start = plant.position
        plant.step(m.motor_output())
        for phase in range(1, 101):
            encoder = start + (plant.position - start) * phase / 100
            glass = lost_motion(glass, encoder)
            m.at(encoder)
            if cycle == 0 and phase == 14:
                # Choose the nearest representable midpoint between this
                # reading and the last sampled one. The initial motion is
                # identical across images; assert the same command below.
                target = 4 * round((encoder + m.get(SAMPLE, 4)) / 8)
                m.command(target)
            if phase % 5 == 0:
                service(m, cycle * 100 + phase)
        if cycle and not m.get(ENABLED) and abs(plant.velocity) < .5:
            return target, abs(glass - target)
    raise AssertionError("Carriage did not settle within the replay horizon")


def continuous(image, cal, load, period):
    # Continuous target supplied by the test, with intermittent commands.
    # It exercises retargeting without claiming to simulate Nikon AF-C.
    m = Firmware(image, initial=3200, calibration=cal)
    m.exact_mode()
    for _ in range(3):
        m.tick()
    gain, response, friction = load
    alpha = 1 - (1 - response) ** .01
    encoder = glass = 3200.
    velocity = pwm = 0.
    errors = []
    for phase in range(1, 6001):
        force = copysign(max(0, abs(pwm) - friction), pwm)
        velocity += alpha * (gain * force - velocity)
        encoder += .01 * velocity
        if encoder <= 128 or encoder >= 6528:
            encoder = min(6528, max(128, encoder))
            velocity = 0.
        glass = lost_motion(glass, encoder)
        m.at(encoder)
        target = 3200 + 120 * sin(phase * 2 * pi / 3000)
        if (phase - 1) % period == 0:
            m.command(4 * round(target / 4))
        if phase % 5 == 0:
            service(m, phase)
            pwm = m.motor_output()
        if phase % 50 == 0:
            errors.append(abs(glass - target))
    return sum(errors) / len(errors), max(errors)


def stress(images, cal):
    failed = set()
    reversals = tracking = 0
    for load in LOADS:
        for sign in (-1, 1):
            results = [reversal(images[name], cal, load, sign) for name in
                       ("stock", v2.NAME, "retarget")]
            assert len({target for target, _ in results}) == 1
            stock, baseline, trial = [error for _, error in results]
            print("Reversal", load, sign, "stock/V2/retarget residual",
                  *(round(v, 1) for v in (stock, baseline, trial)), flush=True)
            if trial > min(stock, baseline):
                failed.add("retarget")
            reversals += trial > baseline
        for period in (87, 233, 800):
            results = [continuous(images[name], cal, load, period) for name in
                       ("stock", v2.NAME, "crossing")]
            stock, baseline, trial = results
            print("Tracking", load, period, "stock/V2/crossing mean, peak",
                  *[tuple(round(v, 1) for v in pair) for pair in results], flush=True)
            if any(trial[i] > min(stock[i], baseline[i]) for i in (0, 1)):
                failed.add("crossing")
            tracking += trial[0] > baseline[0]
    print(f"Compared to V2: larger retarget residual in {reversals}/10,"
          f" larger crossing mean tracking error in {tracking}/15.")
    return failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("backup", "stock", "retarget_text", "crossing_text"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--qualify", action="store_true", help="exit 2 if an experiment regresses")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled")
    images = assemble_inputs(args.backup, args.stock, args.retarget_text, args.crossing_text)
    calibration = (args.backup / "calibration.bin").read_bytes()
    paths.missed_correction(images, calibration)
    paths.thresholds(images, calibration)
    paths.unchanged_paths(images, calibration)
    paths.timer_frames(images, calibration)
    paths.profile_replies(images, calibration)
    failed = stress(images, calibration)
    print("Experiments failing mechanical qualification:", ", ".join(sorted(failed)), flush=True)
    if args.qualify:
        raise SystemExit(2 if failed else 0)
    assert failed == {"retarget", "crossing"}, "reassess the recorded experimental outcome"
