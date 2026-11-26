# In-place v1.3.0 binary experiment

This is an experimental image generator, not a flash release. The generated image stays local. Use only the exact v1.3.0 specimen identified by the manifest. The stock application bytes and its format are preserved outside two explicitly checked replacement regions.

## What changes

| VA range (end exclusive) | Change |
| --- | --- |
| 0x8A08–0x8A48 | While drive is active, disregard the cached completion latch. Accept a position only within the selected tolerance and with the most recently measured delta equal to zero. Preserve the inactive latched stop and inactive direction-zero behavior. |
| 0x5CA2–0x5CCE | Retain the original drive-off call at 0x8A94 on arrival or counter expiry. On the timeout path clear the completion latch immediately after that call. Stop at counter >= 50, rather than only equality. |

The old drive-control code, sensor conversion, shutdown routine, packet generation, vectors, initialized data, image size and flash addresses are unchanged. No extra code or SRAM is allocated. This version does not integrate the separate C feedback bridge or its multi-sample supervisor; that requires additional verified state and call-site integration. Zero sampled delta is not proof of settling because the value can be stale or quantized. No production tolerance is supplied. The change to inactive nonzero direction behavior and the post-timeout latch must be checked against Nikon traffic. Hardware drive remains enabled until the normal completion or timeout path, so overshoot and timeout rates could increase. The image must not be flashed yet.

## Reproduce with Python

From candidate/:

```powershell
$stock = "$env:USERPROFILE\Desktop\tzm02-firmware\original\TZM-02-VER-1-3-0.bin"
python test_offline_patch.py $stock
python offline_patch.py $stock precision-experiment.offline-image --tolerance 4
```

Tolerance 4 is a test fixture, not a recommendation. Expected output for that fixture:
* 20,500 bytes; 79 bytes differ.
* SHA-256 b9901ed887e78f5444815406f407ad32ddc96baace4d83afb121b36ba2ea7fe7.
* PASS: 20000 machine-code predicate cases, stock comparisons, timeout/arrival, bounds and image isolation.

The generator refuses unrecognized inputs, refuses to overwrite an existing output, and requires a distinct .offline-image suffix. It embeds the assembled replacement bytes so no toolchain is required to reproduce the experiment. To verify the instruction templates independently, assemble arrival.s and service.s for Cortex-M0+ and extract the .text section. arrival.s yields 64 bytes; service.s is mapped to 0x5c74 and only offsets 0x2e:0x5a are installed, exactly 44 bytes. The rest consists of placeholders and a pointer already present in stock.

Tests execute the supported subset of real stock and replacement Thumb instructions, including conditional branches, literal loads and SRAM accesses. The stock shutdown routine is a stub with observed flag side effects, not emulated motor hardware. The comparison does not model interrupts, PID dynamics, sample timing or Nikon protocol. No real adapter or camera was connected.

## Release gate

Before producing a flash release: identify the bootloader recovery entry independent of application startup, confirm that application-only updates preserve the unit-specific flash block at 0x4100, verify the image acceptance rules, measure stock and candidate movement/position traces, and validate both AF speed and optical accuracy on Z6 II and Z9. Keep an independent stock recovery path. Do not treat successful offline instruction tests as evidence of safe flashing.
