# Actual TZM-02 bootloader review

Static inspection of the user-supplied 20,480-byte region 0x0000–0x4FFF; its SHA-256 matched the user's independently repeated USB readback. The image and unit-specific configuration are not included here.

## Reset and recovery entry

- Vector table at zero: initial MSP 0x20002690, reset vector 0x12D.
- Reset entry 0x12C copies initialized data from 0x3670, zeros BSS and initializes VTOR to zero. It calls initialization then main at 0x269C.
- Setup at 0x308 configures port A bit 23 (0x00800000) as input with a pull configuration. Main 0x26B4–0x26CE selects the GPIO state (IOBUS base 0x60000000; PORT base 0x41004400) and tests bit 23.
- On the clear-bit branch, 0x26F2 calls 0x2510: load MSP from 0x5000, set VTOR to 0x5000, load the application reset vector at 0x5004 and branch to it.
- On the set-bit branch, main bypasses the application transfer, initializes USB and waits at 0x26F0. Thus there is an application-independent bootloader path. The exact electrical relationship between the dock and that GPIO has not been measured. A cold USB reconnect and repeat read verifies practical entry on the current device without modifying flash; it is not a destructive recovery test.
- No application digest or signature validation appears in the traced reset-vector launch path. This does not exclude checks elsewhere or in the updater.

## USB and flash behavior

- Actual request dispatcher 0x257C checks the four magic bytes at 0x25C0–0x25DA. The read operation at 0x25F4–0x2624 constructs the supplied address, copies 64 bytes from it using 0x3528 and returns the block. The user demonstrated a matching read at 0x08005000, then verified the entire known stock application and both prefix and calibration regions via repeated reads.
- The separate update-start path at 0x2626–0x2654 invokes flash write wrapper 0x2534 using initialized destination 0x4000, then sets the sequential application destination to 0x5000. This means a stock update may also rewrite metadata outside the application. Do not treat update-start as a harmless handshake.
- The write wrapper at 0x2534 calls flash HAL routines. The underlying read/modify/erase/program implementation at 0xE78 processes 256-byte rows as four 64-byte pages. The 0x4000 metadata row and 0x4100 calibration row are adjacent, not interchangeable.
- No bootloader or calibration bytes are needed in the repository. Preserve both rows and the full existing backup privately; application rollback with stock bytes alone is not yet a demonstrated recovery.
- Do not use any experimental write request until the metadata format, flash geometry, protected regions, full write sequence, and post-write verification have been independently established.

## Independent experimental image check

Re-read the original v1.3.0 binary from the uploaded firmware ZIP and applied the two existing patch byte templates to a copy offline. It reproduced 20,500 bytes, 79 changed bytes, SHA-256 b9901ed887e78f5444815406f407ad32ddc96baace4d83afb121b36ba2ea7fe7 (tolerance 4 fixture). This confirms reproducibility, not functional correctness. The existing patch's zero-delta criterion uses a single, potentially stale position difference, and the inactive completion/report path can re-evaluate the latch after a timeout. The full feedback-validity and multi-sample controller are not integrated. No image should be presented as a validated flash release.

Next: perform an unmodified cold dock reconnect, verify the USB identity and stock first-page read, then continue offline verification of update metadata and improved arrival semantics. No erase, write or hardware test was performed during this static review.
