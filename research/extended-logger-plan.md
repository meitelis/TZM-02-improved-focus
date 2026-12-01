# Extended logger: qualification gates

Physical read-only audit reported on 2026-12-01: 131072 bytes, dual-address readback identical, known protected prefix and geometry passed; SHA-256 cc40ad065187dfe035f4b18194b7da37984bf2adf040044e49839ae0727527e7. Six upper 8192-byte lock regions (10–15, 0x14000..0x20000) read erased and unlocked. Actual dump and map not yet received; no assertion of physical ownership, upper-flash write or execute capability. The original verified updater extent remains unchanged.

## Stage A — read and model only
- Review exact full dump/map, verify SHA and sections against known specimens, check high-address aliases and flash references. Determine EEPROM/emulation reservation and fuse layout if possible; absence of non-FF data is not proof of no use.
- Run the actual stock application NVM wrapper (0x6850) against modeled upper rows in all six regions, with lower positive control and locked-region cases. Physical erase/program primitives are intercepted, so only wrapper behavior is characterized.
- Verify primitive address handling, geometry, lock and erase behavior separately. Establish a restoration path that can erase the test row even if it is occupied after an interrupted write. No writes via existing USB updater outside 0xff00.

## Stage B — single-row hardware probe (not released)
Use one isolated row only, if ownership and recovery are established. Read-only preflight against exact full image; no changes if geometry, lock or erased bytes differ. Explicit opt-in; known test payload and expected checksum; only when motor and communication are quiescent. Read entire flash twice after the write, require all bytes outside the test row unchanged, then explicitly restore the row to all FF and verify the full original hash. Fail closed on any mismatch. No auto retry.

## Stage C — bounded journal (design target)
32 KiB data region, 8 KiB code provision only if executable upload path separately verified, 8 KiB reserve. Prefer first version executing existing lower patch, writing only data in upper flash. Fixed row-sized append-only records with sequence, version, session ID, lengths, checksum and overflow counters; no erase while focusing. RAM queues bounded by proven free space, nonblocking producers; drop with accounting rather than blocking motor/SPI. Commit only in safe idle windows, retain multiple successful and failed attempts. Stop at capacity rather than wrap until erase and timing verified. Read-only extractor and explicit maintenance clear. No background writes from ISR.

Record startup capability requests/replies, RX and staged TX lengths/bytes (not claim physical wire receipt), measured and target position, raw/reference, controller state, phase, motor output, validity interventions, endpoint and recovery. Configuration of corrective features must be separately authenticated/validated and default stock, not inferred from optical result. No speculative camera identity, power, calibration, or packet changes.

No flashable probe or extended logger is authorized by this design alone.
