# Precision v3 — offline candidate

Supersedes v1/v2 for further testing. Not approved for flashing. The original user-supplied v1.3.0 SHA-256 is pinned. Generated image: 20,500 bytes; 256 changed bytes; SHA-256 012ea97aabc2dac24f874b54beae3201cf708990f91531c1c37e5c3369360291.

## What changes

- The stock sensor conversion at 0x8930 is replaced by a compatible conversion that rejects out-of-range values before storing the converted position. Valid values and the raw-sensor field retain stock semantics. A bad sample retains the last valid cached position, and, if a move is active, invokes stock shutdown and clears the completion latch.
- The motor service at 0x5C74 acquires fresh feedback when active, before making its decision. Out-of-band movement sets the stock direction field from the sign of target error and calls the existing motor controller (with its original speed limits, PID state and outputs). In band (±4 raw encoder counts, a fixture rather than a tuned value), it disables drive using stock shutdown. It retains the pending request for a further service evaluation; if the next fresh reading equals the last service reading, it completes. Drift outside tolerance resumes movement with the original controller. Both correction and settling are bounded by the stock counter limit of 50. No extra SRAM or persistent counter is allocated. The stock save-flag service remains present.
- The original arrival routine is replaced by a shutdown/continuation helper and service tail. The old report-side call and latch store at 0x5D82–0x5D8C are removed; the original report position load, packet format and send logic remain.
- The inactive service retains the stock controller call, which updates its prior-position fields while drive is disabled. A timeout or invalid sample cannot then become successful through the report routine.

## Reproduce

From candidate/:

```powershell
$stock = "$env:USERPROFILE\Desktop\tzm02-firmware\original\TZM-02-VER-1-3-0.bin"
py test_precision_v3.py $stock
py test_stock_restore_v2.py
py precision_v3.py $stock precision-v3.offline-image
```

Source: precision_v3.s and precision_v3.ld. Built locally using Clang targeting Cortex-M0+, linked with LLD, and sections extracted with llvm-objcopy. Section lengths: 132, 100, 52 bytes, respectively; report replacement 10 bytes. Existing regions only; no image expansion. The generator embeds machine-code templates, requires the pinned stock file, asserts identical preserved regions, refuses overwrite and permits only the .offline-image suffix.

Local Thumb instruction interpreter executed actual replacement bytes; 20,000 deterministic randomized encoder/reference conversions passed, plus active fresh read, first-sample gate, drive-off verification, both movement directions, correction, timeout, invalid feedback in both service and report contexts, new move and save dispatch. Stack balance and callee-saved registers checked; external sensor, stock drive, shutdown and save are mocked. These tests do not model hardware, interrupts or Nikon traffic.

## Preserved

Verified byte equality of the profile selector 0x51C4–0x5450, profile command handling 0x54C8–0x55E4, 121-entry lookup at 0x934C–0x9530, dispatcher 0x55E4–0x5C34, initialized profile/packet/identity data 0x9804–0xA014, existing PID and motor driver, and untouched image regions. Firmware version identity remains v1.3.0. EXIF, IBIS, aperture shortcuts and camera compatibility need actual camera regression testing.

## Rollback

stock_restore_v2.py replaces the original rehearsal utility. Default remains read-only. Explicit --recover-application permits a different application while requiring exact matching protected prefix, verified stock inputs and the existing metadata-tail preconditions. Separate --write-stock and typed confirmation are still required to write. Mock test restores a completely corrupted application and refuses writes if bootloader, metadata or calibration differs. No hardware writes or actual restoration tested. The tool cannot repair a changed protected prefix and its metadata-tail procedure still needs live read-only preflight.

## Unresolved

This is not a hardware-validated release. Two equal fresh service readings establish only encoder agreement, not optical focus, and the timing of the service period has not been measured. Extra sensor calls may affect communication timing; PA0 is toggled by the original report path but not by the new service call. The stock controller's residual integral during drive-off/restart needs hardware validation. Stop-and-restart changes GPIO drive behavior, and active/arrival flags are not mapped fully to camera behavior. The report may still transmit a last-known position during invalid feedback because no wire-level validity encoding is established. Correction count is bounded by the original deadline, not a separately tuned reversal budget. No production tolerance is justified yet. Do not mount or flash an unverified image. First demonstrate stock preflight and restoration, then validate real motor behavior and optical false-confirmation rates/latency on both bodies using the pre-flash audit checklist. 
