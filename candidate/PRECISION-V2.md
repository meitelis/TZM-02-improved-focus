# Precision v2 — offline experiment

Supersedes the first offline arrival patch. No new flash allocation; the stock PID and shutdown remain.

- The only recovered literal pointers to 0x8A09 are at 0x5CEC and 0x5DB8. The original report path 0x5D82–0x5D8A calls the predicate and then overwrites the completion latch. V2 skips that call and store but preserves the base-pointer load at 0x5D86 and the subsequent position report at 0x5D8C.
- On inactive moves the new predicate returns the stored latch. This prevents a timeout from later becoming arrival through the report or service path. The stock initial image latch is 1, and each target setter clears it.
- Active arrival requires two consecutive service evaluations with position inside the test tolerance and zero measured delta. Motion or an out-of-band sample resets the count. The existing halfword at SRAM 0x2000076A is zeroed on every target (0x8A5E); the reviewed direct references to the containing structure show no other read of that field. Indirect accesses or persistent configuration interactions are not completely ruled out. It is not safe to treat this as guaranteed unused RAM until hardware and whole-program validation.
- The previous timeout path still invokes stock shutdown and then clears the latch. This does not establish how the camera interprets an incomplete move.

## Reproduce

From candidate/ use the pinned stock input:
```powershell
$stock = "$env:USERPROFILE\Desktop\tzm02-firmware\original\TZM-02-VER-1-3-0.bin"
py test_precision_v2.py $stock
py precision_v2.py $stock precision-v2.offline-image --tolerance 4
```

Local test result: PASS, 20,000 stateful synthetic service cycles, two-evaluation gate, reset on motion, persistent timeout and image isolation. The assembled Cortex-M0+ arrival2.s matches the byte template exactly. Fixture image is 20,500 bytes; 91 changed bytes; SHA-256 626430a1ff8f3ae6f8a92f7cad4f0fe795c6985cb9790e9773647bea6e24e9a9.

The tolerance is illustrative. Service evaluations may observe quantized or stale samples, and the full invalid-feedback bridge is not integrated. No optical testing, flash attempt, hardware restore or fresh-sample timing verification has occurred. This experiment is not a flash release.
