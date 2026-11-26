# Pre-flash audit of Precision v2 (not approved for hardware)

Reconstructed the fixture image independently from the original v1.3.0 binary and the three committed machine-code templates, tolerance 4. SHA-256 626430a1ff8f3ae6f8a92f7cad4f0fe795c6985cb9790e9773647bea6e24e9a9; length 20,500, changed bytes 91 (54, 29, 8). Stock SHA-256 b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e.

## Feature preservation (byte-for-byte, end exclusive)

| Region | Purpose | Result |
| --- | --- | --- |
| 0x51C4–0x5450 | Profile selector, alternate profile branches, literal pool | Identical |
| 0x934C–0x9530 | 121-entry profile dispatch table, 17 distinct destinations | Identical |
| 0x54C8–0x55E4 | Camera input and profile commands; calls selector at 0x5504/0x5552; special selectors 0x80/0x88/0x8E–0x90 | Identical |
| 0x55E4–0x5C34 | Main command dispatcher | Identical |
| 0x5FD8–0x6018 | Profile value conversion lookup | Identical |
| 0x9804–0xA014 | All reset-copied data, packet templates, profile data and version fields | Identical |
| 0x8998–0x8A08 | Stock position-to-speed mapping | Identical |
| 0x8C30–0x8CB4 | Stock motor controller | Identical |

The selector takes a camera value, branches through 0x934C, converts a profile-dependent numeric constant through 0x5FD8, and fills multiple fields in the camera-facing data. The alternate profile selector uses SRAM 0x20000773. The aperture-based behavior, focal-length encoding and special selector command paths are structurally preserved. Camera metadata, IBIS and special-function behavior still require hardware regression tests; not every field's meaning is decoded.

## Release blockers

1. The motor-service predicate observes two successive service evaluations, not two proven independent fresh acquisitions. At 0x8C34–0x8C42 velocity is a difference of cached samples; refresh is separately scheduled in the communications loop. Repeated cached readings or quantization can give zero delta. Establish sample freshness and measure actual service period.
2. Drive is not disabled for a settling window; 0x8C30 runs before the predicate at 0x5C9E. Retaining drive until two quiet evaluations can cause hunting, repeated correction, increased timeout rate or latency. Use the existing independent C supervisor as a design reference, but integrate a bounded drive-off verification and corrective movement only once control and state ownership are verified.
3. Invalid encoder values still become zero at 0x895A–0x895E. The tested tzm13_feedback bridge is not called by Precision v2. Reject invalid readings before they reach the drive/arrival logic, with an explicit bounded recovery or stop path. Do not send fabricated positions to the camera.
4. The new counter at 0x2000076A is within the 44-byte persistent region 0x20000748–0x20000774. Stock startup loads it at 0x8858 and 0x5C34 saves the entire region to flash 0x4100. Although a new target clears the counter, reusing this field adds persistent-state side effects. Establish ownership or use a verified volatile-only allocation and preserve persistent format.
5. The completion latch's influence on the Nikon green indicator remains unproved. The packet at 0x200002FC reports measured position, not a decoded optical confirmation bit. Preserve packet semantics, test both AF-S/AF-C on Z6 II and Z9, and distinguish real optical improvement from reduced confirmation rate.
6. stock_restore.py requires live application bytes to equal the original backup before programming. This is a stock rehearsal, not a rollback from a custom or damaged application. A true rollback needs a separate reviewed path permitting a known candidate or mismatched application while independently validating the protected prefix and target stock backup. Actual metadata overread behavior and write/readback restoration remain unverified. Do not flash yet.

## Hardware regression acceptance

Record stock and candidate RAW results using the same stationary scene, wide aperture, central AF point and interleaved approach direction. Compare false-confirmed frames, overall successful acquisitions and median/p95 acquisition latency. Include AF-C, eye/face AF, manual focus, repeated small commands and park/retract/power cycles. Check aperture selectors for multiple real focal lengths and both alternate profile ranges; confirm EXIF focal length, camera-reported aperture behavior and IBIS settings, including camera restart. Compare native-lens control. Preserve the bootloader, metadata and calibration backups privately.

No hardware writes or modifications were made during this audit. No claim of optimal tuning is possible without hardware traces and optical tests.
