# Early Arrival 2.0 with a 32 KiB autofocus journal

Hardware-test candidate for the TZM-02 with the project's pinned v1.3.0 specimens. The motor shuts off at the sampled crossing as in Early Arrival 1.0. On that feedback path the adapter holds its internal arrival latch clear until a later valid encoder sample equals the previous one. Residual movement starts the comparison again. A new accepted request takes precedence. An unchanged encoder reading can occur away from the requested position. Camera-side focus confirmation, absolute timing, backlash and optical accuracy require camera tests.

The integrated code validates raw encoder feedback at arrival, request and due service. It stops on inconsistent readings, accepts a genuine calibrated zero, resynchronizes history and retains the factory stall budget across repeated identical requests with no progress. On an active retarget across the measured position it clears old PID error/output history. Factory motor limits, speed schedule, gains, profile fields and transmitted position calculations come from the original firmware. Recording adds execution time. Stock service, parking and command handling retain their own paths.

## Device and checkout

The owner's full backup has SHA-256 `cc40ad065187dfe035f4b18194b7da37984bf2adf040044e49839ae0727527e7`. Use `--install` directly from the verified `write pattern` state. The installer checks the complete physical readback against SHA-256 `388b4e7c215d85495feb82152773b578afc18aff1c5d5ea2d356328bdb6cc268`, preserves row zero, and verifies all 128 KiB after programming. The logger skips the marker, leaving 127 rows for autofocus data. Extraction labels row zero `probe_pattern`. You can also install directly after staging the clear probe. The installer accepts its complete verified readback with the marker still present (SHA-256 `ae42bc2972357d844ff1240846bf0ca834ddf200052d7a030d1e0bc150e2fa5d`) or with its journal fully erased. The erased state has all 128 rows available. The upper-row erase and full rollback on this physical unit remain unverified until performed.

From the existing PowerShell checkout containing the restored specimens:

```powershell
Set-Location "$env:USERPROFILE\Desktop\TZM02-Flash-Audit"
git fetch origin early-arrival-2-extended-logging
git switch --detach FETCH_HEAD
$dump = "$env:USERPROFILE\Desktop\TZM02-FullFlash\flash-128k.bin"
py early2\manage.py --dump "$dump" --check-image
```

All dock operations prompt for cold reconnect. Installation, forced reinstallation, maintenance and restoration require typed confirmation. Wait for the final dual-read verification after programming before mounting the adapter.

| Operation | PowerShell command |
| --- | --- |
| Read status | `py early2\manage.py --dump "$dump"` |
| Install 2.0 | `py early2\manage.py --dump "$dump" --install` |
| Reinstall the same build and preserve the journal | `py early2\manage.py --dump "$dump" --reinstall` |
| Save the raw 32 KiB and print decoded rows | `py early2\manage.py --dump "$dump" --extract "$env:USERPROFILE\Desktop\EA2-$(Get-Date -Format yyyyMMdd-HHmmss).bin"` |
| Decode a saved capture again | `py early2\journal.py "C:\path\to\saved-capture.bin"` |
| Back up the journal and install its maintenance image | `py early2\manage.py --dump "$dump" --stage-clear "$env:USERPROFILE\Desktop\EA2-before-clear-$(Get-Date -Format yyyyMMdd-HHmmss).bin"` |
| Restore verified Early Arrival 1.0 | `py early2\manage.py --dump "$dump" --restore-early-arrival` |
| Restore the pinned stock application | `py early2\manage.py --dump "$dump" --restore-stock` |

If rows are occupied, use the backup-and-clear command before either restoration. After the maintenance image passes full readback, mount the adapter, activate AF briefly, release and allow powered standby. Reconnect to the dock and run status. When it shows `clear, 0/128 rows occupied`, choose restore or install. Maintenance progresses only during quiet foreground service. A full 1.0 restore must match the original full SHA-256 above. The dock writes only the historical lower updater range. Readback compares the complete 128 KiB against expected bytes, including the whole journal and protected areas.

## Capture and interpretation

Use a stationary, angled focus scale beside a high-contrast target. Keep the same lens, aperture, light, distance, AF point and AF mode. Keep 1.0 reference photos and repeat the same near-to-far and far-to-near starts with 2.0. Record frame numbers, starting direction and any hunt or lockup. Let the powered camera go idle between short series so the pending row can save. Extract before rearming. A missing row can mean the quiet gate never opened.

The journal occupies 128 rows of 256 bytes at 0x14000 through 0x1bfff. Producers record requests, active reversals, invalid feedback, sampled crossings, stable samples and timeouts in RAM. The first seven events and the most recent event survive a long busy period. Each committed row includes a saturated omission count. If a quiet window is unavailable, the rest of that period can be lost. In particular, a 32 KiB journal does not imply a continuous trace. Valid rows carry an index, session identifier and checksum. The writer skips occupied rows across boots, stops at capacity, and checks geometry, the destination's lock bit, quiet state and readback. A torn row is identified by the extractor. Uncommitted RAM is lost on power-off.

For a request, `rx_buffer_prefix` is the first eight bytes at dispatch, `target` is the adapter-selected target and `staged_prefix` is up to eight bytes of the first observed staged transfer in the same dispatch. Other events include the current RX buffer snapshot, which can still contain an older command. `measured`, `raw`, `reference` and `phase` are adapter observations. Phase wraps modulo 2000 and is not a wall clock or photo number. A crossing followed by a changing measured position shows motion after shutdown. Compare the stable sample with the selected target and the corresponding optical result. The trace cannot identify Nikon's optical intent or prove a staged reply reached the camera.
