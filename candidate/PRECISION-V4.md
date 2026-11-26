# Precision v4 — explicit drive-off verification

Based on Precision v3. This is an offline experimental image, not an approved flash release.

## Correction

The v3 arrival test checks whether the current reading equals the controller's previous position. That field can contain a sample from powered travel. A reproduced regression had v3 latch arrival immediately on a powered sample coinciding with that field.

V4 separates the existing pending flag at 0x20000765 from drive-enable at 0x20000767. Both are set by the stock target setter. During verification the stock shutdown routine clears drive; only pending is restored. The arrival comparison is permitted only when drive is disabled. Correction reenables drive before the existing stock motor routine and subsequent verification again requires shutdown. Invalid feedback while a move is pending, including during settling, aborts the move. Timeout remains bounded by the existing counter. No new persistent fields or RAM allocations.

The fresh readings must be equal and within four raw encoder counts; this is a fixture, not a hardware-validated tolerance or measured optical settling interval. No PID coefficients or profile tables were modified. A disabled software drive flag is not an independent hardware power measurement.

## Reproduce

From candidate/:

```powershell
$stock = "$env:USERPROFILE\Desktop\tzm02-firmware\original\TZM-02-VER-1-3-0.bin"
py test_precision_v3.py $stock
py test_precision_v4.py $stock
py precision_v4.py $stock precision-v4.offline-image
```

Assembled locally using Clang for Cortex-M0+, linked with the existing precision_v3.ld. Section sizes: service 132, feedback 100, stopmode 58 bytes; report replacement 10 bytes. Stock v1.3.0 source SHA-256 is pinned. V4: 20,500 bytes, 264 changed bytes from stock, SHA-256 db7255e75cfbb95639eaded0ae3f1903a90375c9dab1f06e4567c1be1a1586d8.

The machine-code interpreter passed 20,000 deterministic randomized feedback conversions and 32,000 modeled service cycles, including adversarial previous-position collisions, command resets, both drive directions, drift, invalid feedback during service and reporting, timeout, and save dispatch. The v3 stale-position regression reproduced before the fix. Stock hardware functions are mocked; this does not establish physical motor behavior, optical performance or camera timing.

## Release gate

Verify stock restoration on the actual device before installing a modified image. No hardware writes or restoration occurred. Existing v3 limitations remain: service period, extra acquisition and camera timing, residual PID state on restart, exact optical tolerance, response to incomplete moves, AF-S/AF-C, eye AF, IBIS and lens-profile regression must be measured. Preserve the bootloader, calibration and all original backups.
