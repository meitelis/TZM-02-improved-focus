# AF precision feedback test (experimental, not optical-validated)

> **Release gate failed — do not treat this as an accuracy-improved release.** Independent rerun of the exact 272-byte image from the original upload and hash-matched calibration: all 3,000 conversion cases, 384 ordinary cycles, 48 target-selection comparisons, closed-gate feedback, four timeout reversal and four invalid-sample reversal traces passed. Additional tests reproduce the following blockers: 65 stagnant repeated commands keep age at 1 and PWM +1280; a request for 1200 stops at 1260 and still latches completion after drift to 1300; invalid feedback stops the motor but sets the completion latch despite measured position 800 and target 1200 (stock latch is 0 for this trace); a duplicated fallback request at 6528 again selects 6528. In 20 illustrative motor-plant cases, stock and candidate had identical terminal positions and 12/20 set the internal latch outside an illustrative ±4-count band. The band is not an optical accuracy measurement. These are instruction-model results, not camera behavior or observed green indicators. See [test_af_precision_release_gate.py](test_af_precision_release_gate.py) (expected nonzero result until corrected). No new firmware bytes were changed in this audit.


One installable candidate derived from exact stock v1.3.0, not v6.7. 272 changed bytes. SHA256 d5641c9053e9bf38a603894df9396ea3b688e475f43f8d6a71543c40f487f8ca.

- Adapted the Codex audit branch's gated sample and target start routines to Clang assembly. A fresh position sample is taken before an idle closed-gate move and in each active motor service with reporting disabled. Stock target selection preserved, including duplicate commands. No added Nikon packets, no changes to factory speed, PID coefficients, PWM driver, mechanical limits, profile data or camera protocol.
- Reworked encoder conversion at 0x8930: valid samples produce stock return and cache fields; invalid samples retain previous valid fields instead of publishing zero, stop active drive through stock shutdown and clear stale accumulated output. Age-50 timeout also clears accumulated output before stock shutdown.
- The previous draft of this change failed reversal after invalid input (six wrong-direction PWM commands). Clearing the accumulator on this fault path corrected all four modeled reversal cases. Normal drive and feedback are not intentionally slowed.
- Local tests using exact original binary and calibration from the uploaded boot-config.bin: 2070 valid conversions matched; 930 invalid conversions retained previous position; 384 ordinary movement cycles (synthetic and factory calibration) matched stock RAM motion state, PWM and reports; 48 target-selection executions preserved duplicates; gate-closed prescribed movement updated position 800 to 1600, stock remained 800 with PWM +1280, candidate PWM 0. Four timeout and four invalid-sample reversal traces passed. Interpreter is the exact historical fixture in af-audit/history (its Git blob hashes checked against the uploaded v6.7 archive); it executes actual Thumb instructions but not physical mechanics or concurrent interrupts.
- Actual builder was verified against separately assembled binary. Mock bootloader installed and restored the full 322-packet application using the uploaded prefix and stock+44 zero bytes, matching owner's application and prefix backup hashes; all four corrupt-input checks rejected writes. The real metadata tail ends 44 00; the mock was corrected to model these two SRAM bytes rather than assume zeros. Native HID transport still needs physical preflight.
- No physical writes or optical tests performed. No proof of better optical focus or of elimination of a lock-up where the camera issues no more requests. Stock arrival/timeout latch remains ambiguous and the invalid shutdown sets that latch as stock does; retained position is last valid, not necessarily fresh. Repeated incoming requests still reset the stock timeout. Do not copy unverified Nikon wire semantics. No independent timing/IRQ testing in this local interpreter. This candidate is an experimental accuracy-of-position-feedback and recovery improvement, not a finished AF solution.

Rebuild sections (Clang/LLD/llvm-objcopy) from af_precision.S:
```sh
clang --target=arm-none-eabi -mcpu=cortex-m0plus -DSERVICE -c af_precision.S -o service.o
ld.lld -Ttext=0x5c74 --defsym=driver=0x8c31 --defsym=arrival=0x8a09 --defsym=shutdown=0x8a95 --defsym=save=0x5c35 --defsym=sample=0x8931 --entry=start service.o -o service.elf
clang --target=arm-none-eabi -mcpu=cortex-m0plus -DTARGET -c af_precision.S -o target.o
ld.lld -Ttext=0x8a48 --defsym=checked=0x5cdd --entry=start target.o -o target.elf
clang --target=arm-none-eabi -mcpu=cortex-m0plus -DFEEDBACK -c af_precision.S -o feedback.o
ld.lld -Ttext=0x8930 --defsym=sensor=0x8d19 --defsym=shutdown=0x8a95 --entry=start feedback.o -o feedback.elf
for part in service target feedback; do llvm-objcopy -O binary --only-section=.text "$part.elf" "$part.bin"; done
```
Pinned section lengths 132, 76 and 96 bytes. The local run assembled separate source files with these same bodies and linked addresses. Compare extracted bytes to REGIONS in af_precision.py.

From candidate:
```powershell
py test_af_precision.py STOCK.bin BACKUP/calibration.bin
py test_install_precision.py STOCK.bin BACKUP
py install_af_precision.py BACKUP STOCK.bin
```
Read-only by default. Add --install and type INSTALL AF PRECISION TEST only to test on hardware after preflight. Use --restore and type RESTORE STOCK for exact candidate rollback. In case of unexpected flash mismatch do not mount on a camera; use the established stock recovery process with verified backup. No Nikon firmware or owner-specific calibration is included in this branch.

## Independent Nikon reference check
Re-decoded the user's Z6 II, Z9 and Z8 files locally using the published Nikon decoder tables; all 16 internal module CRCs and three package CRCs matched. Disassembled the queue initialization: eight records of 116 bytes on Z6 II, eight of 160 bytes on Z9/Z8. On Z9 a full queue skips adding the incoming record; the Z6 II queue maintenance loop removes selected leading record types 3,5,6,7,8,9,11,13 and requeues the rest. Those are internal queue records, not established on-wire opcodes. FTZ and native Z 50mm f/1.4 independently decoded, FTZ/TZM 69-byte identity match verified, and 254 bytes of FTZ/native-lens startup routine match; none proves a shared AF motor algorithm. No claim that body optical-confirmation or retry command mapping is solved.
