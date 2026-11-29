# Nikon command trace — offline prototype

Purpose: capture what the Z6 II/Z9 actually request when low-light focus hunts, selects maximum extension, stops, and later recovers on a close bright subject. Based on Stock Plus V2 commit 0534ae50. No search policy or motor tuning changes.

## Implemented offline

* The literal at 0x5da8 points to foreground dispatcher 0x55e5. The prototype redirects that single literal to a wrapper assembled at 0xfb00; it calls the original dispatcher once. No changes to the DMA interrupt, PWM or packet construction.
* The wrapper captures a 20-byte RX-buffer prefix and pre/post command motion state in a 64-record circular RAM buffer. This is a snapshot of the application's buffer, not a complete wire recording: actual transfer length, packet boundaries, asynchronous DMA coherency, and bytes beyond the prefix remain to be verified. No outgoing response payload yet.
* Provisional RAM interval 0x20001000..0x20002040 (4160 bytes), outside known application static data ending 0x20000e24. This is **not** a proven free region; maximum stack depth, interrupt nesting, DMA buffer usage and clean session initialization must be checked before installation. The existing lazy header is only suitable for the offline fixture.
* The decoder emits JSON or CSV, preserves unknown packet bytes and checks the sequence of records. Timer phase is modulo 2000, not elapsed milliseconds. The ring overwrites the oldest records; ordinary polling may fill it quickly.
* CI assembles the actual Thumb instructions and compares 144 dispatched commands against unmodified V2 in the existing instruction emulator. That is not timing validation on the actual device.

## Persistence and extraction are blocking installation

The verified bootloader USB read operation accepts an address and returns 64 bytes. See candidate/BOOTLOADER-REVIEW.md and candidate/stock_restore_v2.py. Removing the adapter can remove power; a subsequent cold dock connection cannot be assumed to preserve RAM. The USB readback mechanism is established, but no persistent trace has been written or retrieved.

The previous full flash backup established an erased tail beyond 0xff00 through 0x14000 on this unit. Erased bytes alone do NOT prove usable application flash, absence of other consumers or write/erase safety. The existing programmer deliberately stops at 0xff00. Do not extend its programming range on that basis.

Before building a flashable logger:
1. Prove a safe application-side reserved flash range, actual flash geometry and the behavior of the application flash HAL, including bounds, erase granularity, latency and interrupted writes. Keep bootloader, metadata, secondary firmware and calibration untouched.
2. Prove RAM allocation and reset/initialization and measure hook time. Add TX capture at the verified reply staging path, with actual lengths and capture of the periodic position messages. Keep capture bounded; use a trigger and pre/post window so housekeeping traffic cannot erase the relevant episode.
3. Save a frozen snapshot only during an explicitly requested idle diagnostic state, never from a DMA ISR or during autofocus, not on an unverified assumption that shutdown leaves enough time. Include a version, length, sequence and integrity checksum. A torn or partial write must not decode as valid.
4. Use only the existing read-only dock operation to extract that snapshot into a new local file; verify checksum and decode offline. Confirm ordinary autofocus, camera replies, EXIF/IBIS, standby and stock rollback are unchanged.

Do not install this branch as firmware. No installer is present. The next physical capture should compare the same body/lens/profile in bright light, low light, failure at full extension, a further half-press on a distant contrasty subject, and recovery on a close bright target. Capture both successful and failed sequences; do not assume endpoint mode is a new-search command until observed.
