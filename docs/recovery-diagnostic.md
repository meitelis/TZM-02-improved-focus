# Recovery diagnostic — TZM6

**Diagnostic only, not a corrective AF release.** Builds from the exact verified stock v1.3.0 image. It temporarily replaces any Early Arrival / Feedback Guard motion changes to reproduce the original behavior. It makes no deliberate changes to motor law, PWM, endpoints, optical coefficients, profile data, calibration or the bytes staged for Nikon. Instrumentation may affect timing; physical timing and optical AF are not validated.

## What this records

- Recognizes checksum-valid class-1 027e/037e/067e movement headers (16/18/14-byte next data stages). Arms at the first 037e header. The next RX dispatch is associated only when stock stages the expected receive length. These are command-buffer observations, not independent wire captures or proof of the actual received byte count.
- Two pre-stop slots (first and latest) and six post-stop slots (first three and latest three). Retains the expected full 14/16/18-byte RX data extent, first staged reply (up to 8 bytes plus actual length), encoder position, target, reference, phase and flags. Staging multiplicity is 0, 1, or 2 meaning two or more. Reports count **all** associated post-stop data candidates, including omitted records, and count separately candidates with/without a staged reply. A missing stage does not prove a missing reply on the physical bus; a staged reply does not prove reception.
- Counts all foreground RX dispatches while armed, recognized post-stop movement headers and orphaned associations. Unrecognized commands are not given invented meanings. Includes first and last complete 42-byte periodic TX buffers and count of periodic calls after the endpoint marker. Phase is modulo 2000, not milliseconds. This is not a continuous full-wire recorder.
- After the motor is idle near the actual calibrated upper endpoint in context 18, persist on a subsequent idle foreground service when: 200 consecutive due idle service ticks have accumulated, 400 total post-marker due ticks have elapsed, or a precise candidate with a different target is followed by at least three idle due ticks. The last condition is not optical focus confirmation. Defers when RX is pending. No wall-clock duration is asserted.
- One 512-byte capture at 0xfd00..0xff00, code at 0xf900..0xfd00. Only six stock call-target literals and the previously proven RAM initialization-boundary literal change; stock code and protected flash extent unchanged. All capture writes require idle state, NVM descriptor/geometry/unlock, erased log, and checksum. Uses the existing verified updater extent, not extra flash. The physical flash timing of this particular diagnostic is untested.

## Qualification

[Successful source qualification](https://github.com/meitelis/TZM-02-improved-focus/actions/runs/46432657440) on d2ee244:
- 1002-byte compiled code within 1024-byte allocation, full application SHA-256 `fb52fa83d016a472cdffef0c2a70b31cc736a16a9f2737c292bb149bc5c3a695`.
- Actual instruction replay agrees byte-for-byte with original command replies, periodic reports and modeled motor/stock RAM state, including repeated endpoint and precise recovery. Synthetic missing-reply event was intentionally placed in the omitted middle window: 10 post-stop data candidates, 9 with staged reply, 1 without, 4 omitted movement records, all counted correctly.
- No-recovery capture saves with zero subsequent movement candidates; absolute deadline cannot be renewed by continued motion; no save while active. Validates checksum/corruption rejection, protected NVM conditions, exact recognized image detection, 701-packet install and 701-packet rollback with full readback in mock dock, refusal of protected mismatches. NVM physical operations are modeled, not hardware tested.
- Initial builds correctly failed closed for absent linker and oversized code. Final compiled and replayed payload is the release manifest. Compiler versions can generate different bytes; only the checked-in qualified payload is installed. No proprietary firmware or calibration is in the manifest.

## Install / test / extract

Use the original verified backup and factory updater. From this branch checkout, run on Windows PowerShell (adjust paths only if your originals are elsewhere):

```powershell
py diagnostic\install_trace.py --backup "$env:USERPROFILE\Desktop\TZM02-backup-20261126-165713" --stock "$env:USERPROFILE\Desktop\tzm02-firmware\original\TZM-02-VER-1-3-0.bin" --install
```

Type `INSTALL RECOVERY DIAGNOSTIC` when prompted. Follow USB cold reconnects, and require PASS full readback. A recognized previous trace with data is automatically preserved locally before overwriting. Unknown images fail closed. No compiler needed.

On Z9 first, reproduce the low-light full-extension problem, try the same target again a few times while the camera remains awake, then point to the nearer subject that previously restored focusing. Keep the camera awake and idle after the last attempt to allow the bounded foreground capture to save. The save thresholds are service ticks, not calibrated wall-clock time; don't power-cycle during writing. If it saves before recovery, the no-recovery record is still useful. Once saved, this recorder does not overwrite that capture. If the capture is erased, the marker/deadline was not reached or a guard prevented writing; don't invent a result.

Extract read-only, with a new filename (existing file is never overwritten):

```powershell
py diagnostic\install_trace.py --backup "$env:USERPROFILE\Desktop\TZM02-backup-20261126-165713" --stock "$env:USERPROFILE\Desktop\tzm02-firmware\original\TZM-02-VER-1-3-0.bin" --extract "$env:USERPROFILE\Desktop\TZM6-$(Get-Date -Format yyyyMMdd-HHmmss).bin"
```

Keep the binary and send it for analysis. `--rearm` preserves and clears an existing capture; `--restore-early-arrival`, `--restore-stock`, `--restore-v2` and `--restore-feedback-guard` restore exact known images. Each requires explicit confirmation, cold reconnect and full readback. Do not use the older installer for TZM6 rollback. No physical autofocus improvement is claimed.

[Release verification](https://github.com/meitelis/TZM-02-improved-focus/actions/runs/46433065677) passed the byte-exact source rebuild, installer offline hash check and a second execution of the full released-payload regression and mock-dock rollback. The manifest's historical hashes also match the independently regenerated values.
