# Stock-only recovery rehearsal

The user demonstrated full repeated backup through the dock, followed by a cold reconnect and matching first-page readback. Static disassembly of the actual bootloader establishes the following update-state behavior:

- Dispatch 0x25DC–0x2654 accepts the start command, writes 64 bytes at 0x4000, resets the next write destination to 0x5000 and sets state 2.
- While in state 2, the dispatcher at 0x259A–0x25BA treats the entire next packet as raw application data. It writes and echoes it, then advances the destination by 64. No exit from this state is visible in the dispatcher. **Never send read requests while in this state; reset physically first.** An echoed USB packet is not proof of flash programming success.
- The start packet provides only 58 bytes following its header. The firmware copies 64 bytes starting there, including a four-byte last-read pointer at 0x200005AC and two bytes at 0x200005B0. The host cannot directly supply those final six bytes in the start report. The read-only preflight tests the two latter SRAM bytes, then reads raw address zero to set the pointer to zero; it refuses to program if the expected six bytes differ from the backed-up metadata. The behavior of the adjacent USB state during actual writing is still unverified.
- The pinned stock file is 20,500 bytes; the verified application backup covers 20,544 bytes (321 packets), including the exact 44-byte tail. Use the actual padded backup rather than fabricating padding.
- The write wrapper at 0x2534 and flash routines at 0xE78 cover the 256-byte rows; metadata at 0x4000 is separate from calibration at 0x4100. The tool has no host request targeting bootloader or calibration programming.

stock_restore.py is a draft stock-only rehearsal, read-only by default. It checks all four private backup files for consistency, checks exact USB descriptors, requires observed USB absence before connection (also after programming), compares the live backed-up region, and checks the metadata-tail preconditions. Programming requires a separate --write-stock flag and typed confirmation. No retries occur after a failed programming report. After cold reconnect, it verifies all backed-up bytes. If any mismatch occurs, do not mount on a camera.

Local mock tests passed for a complete stock round-trip, metadata and source mismatch rejection, no writes during preflight and immediate abort on an incorrect echo. Hardware writing has not been exercised. The mock reflects the inferred protocol, not independent evidence that this adapter will behave identically. The stock rehearsal does not support custom images and cannot repair every possible corrupted device state. Keep backups private.

Next gate: run read-only preflight on the real device; only after successful preflight and explicit approval consider a stock rewrite rehearsal.
