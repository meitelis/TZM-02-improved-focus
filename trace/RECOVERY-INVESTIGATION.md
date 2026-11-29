# Z9 autofocus: recovery investigation, V5 (2026-11-29)

Evidence and reproducible testing, not a claim of corrected optical autofocus.

## Hardware observations and exact replay

See CODEX-HANDOFF.md for the two successful captures, real endpoint capture, and recovery after pointing at a closer subject. The critical real RX prefixes are 5515017e0308000c00000000 (mode 16 -> 18) and 550608100200004d15ff3f6d (target -> 6528). V4 snapshot: encoder 6653, target 6528, mode 18, motor stopped. These are command-buffer snapshots, not complete wire transactions.

Commit fdaa2f740b047424e5f930b9471f541407fe2622: CI run 46308094746 completed successfully, including previous persistent trace tests, captured-packet replay, recovery logger, modeled actual stock NVM HAL/row-loop, direct upgrade/rollback, and independent source compilation. Clang 17 local payload is pinned with SHA-256 per section in persistent_recovery.py; runner compiler output is checked for bounds, not asserted byte-identical across compiler versions.

The exact captured search packet produces these results in both original v1.3.0 and V2 in the instruction model:

| Reference | Motor target | Staged command reply |
|---:|---:|---|
| 0 | 6528 | 55000d00009e |
| 832 | 6528 | 55000d00009e |
| 833 | 128 | 55000d00009e |
| 1632 | 128 | 55000d00009e |

The measured 6653 position corresponds to 1663 units in the modeled 42-byte periodic report. The nominal endpoint target 6528 corresponds to 1632 units. This is a possible range/settling/validity issue, not proof of an advertised protocol limit or of Nikon rejecting the report. The six-byte response above is for the actual 0x1008 command; earlier synthetic 0x000c replies must not be conflated with it.

Static aligned literal scan found direct reference 0x20000ac2 at 0x54b0, read at 0x545a; another nearby literal 0x20000ac4 at 0x88f0 is used at 0x88b2. The reference is 314 bytes after RX base 0x20000988 and within the startup zeroed BSS interval. This does not establish ownership, validity, or absence of indirect/DMA writes.

## Alternatives and decision criteria

* Communication: actual response staging, periodic position/validity, transaction association, missing/late feedback or out-of-range reports. Compare RX mode transitions, report contents, command response and motor state before touching the payload.
* Search direction: substituting encoder position / 4 for the static reference preserves the initial direction from 2115, but at 6653 would select the opposite endpoint on a subsequent eligible search request. This is an A/B hypothesis, not a complete correction, because Nikon may not send another request.
* Recovery state machine: consider bounded bidirectional/adaptive search only if command semantics and body response support it. An adapter has no independent optical focus measurement; autonomous motion or fabricated confirmation may conflict with body AF-S/AF-C, so do not simply start a new move without a verified handshake.
* Motion precision: endpoint discrepancy +125 versus ordinary stops -3/+9 warrants comparing braking, position validity and report freshness at both endpoints, with factory current/PWM and speed retained. Do not equate reported encoder counts with optical focus or physical mechanical travel without verification.
* Optical/integration: test same manual lens wide open, different target distances, AF-S/AF-C, camera body, lighting and profile; focus acceptance based on image sharpness as well as indicators. Compare with native/FTZ behaviour where possible. Maintain calibration, parking, manual mode, EXIF/IBIS.

## V5 diagnostic (no motor policy change)

V5 arms after mode 18, target 6528, motor idle, measured position >=6400. It records relevant RX prefixes (mode or move-related, selected 0x1601) after stock dispatch and selected idle 42-byte periodic TX buffers at stock staging call 0x69f8 via literal at 0x5f8c. It counts all foreground RX dispatches and all periodic staging calls while armed. It keeps first 16 and latest 16 events, not continuous wire history. TX records are eight-byte buffer prefixes sampled when idle reported position changes; they are not proof that the body received the packet. Command response staging is captured in instruction replay, not yet in hardware V5. Internal phase is modulo 2000, not milliseconds. The final periodic report may occur after the snapshot is written.

It saves once after idle mode 16 with a target different from 6528. Recovery without a new target or no recovery leaves the capture erased; it may save at an unsuccessful precise move as well. This is a deliberately bounded diagnostic trigger, not a proof of successful optical focus. On hardware, attempt distant reacquisition after the extension stop, then recover on a nearby subject and if needed request another distance before switching off. Do not power off during a write. No change to motor controller or transmitted payload. Actual timing and persistence of these new hooks remain to be tested on camera.

Four independently bounded, verified-erased code spans are used within the already programmed 0xf900..0xff00 interval; V2 retry, timeout and fresh-position stubs are untouched. Original bootloader, metadata, calibration, other application/secondary flash are checked/preserved. Upgrade/rollback require recognized exact images, explicit confirmation, cold reconnect and full readback. Logger flash writes use the physically established HAL path, with descriptor/geometry/unlocked/erased guards and motor idle check.

Use the tested commit fdaa2f740b047424e5f930b9471f541407fe2622 for V5, install_persistent.py --upgrade-recovery; --extract new file for read-only extraction; --restore-v2 for exact V2 rollback. Do not discard earlier V4 capture. See test_recovery.py for actual packet replay and modeled recovery (synthetic recovery request, not yet real recovery evidence).
