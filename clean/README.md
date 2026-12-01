# Early Arrival 2.0 Clean

One consolidated 640-byte control unit built directly from the pinned stock 1.3.0 application. The original verified stock retry, timeout and idle request behavior is retained alongside 2.0's validation, reversal reset, stall budget and arrival-settling logic. Removes recorder, reply staging hooks, flash writing and journal RAM. Four additional live state bytes instead of the earlier large recording structure; factory calibration, torque, speed schedule, protocol and unchanged focal profiles preserved. This is a conservative optimization, not a new optically proven improvement.

Two images share the same control code. The optional custom profile replaces the 75 mm setting (selector 24) with 58 mm. 57 and 58 mm map to the same original encoder value. 50, 55, 85 and 135 mm retained; all other profile bytes and parking behavior left unchanged. Actual camera EXIF and IBIS reporting require physical validation. No speculative optical coefficient changes.

[Source regression](https://github.com/meitelis/TZM-02-improved-focus/actions/runs/46753448065): 890 modeled control-state and response comparisons; 512 profile cases. Added control payload 1380 -> 640 bytes. Model instruction totals 997247 -> 913156 (not measured real-time latency). Existing upper journal is preserved byte-for-byte, never modified by Clean. The logged 2.0 build remains available. Installer qualification must pass before flashing.

## PowerShell

From the same checkout with pinned specimens already restored:

```powershell
git fetch origin early-arrival-2-clean; if ($LASTEXITCODE -eq 0) { git switch --detach FETCH_HEAD }; if ($LASTEXITCODE -eq 0) { py early2\manage.py --dump "$env:USERPROFILE\Desktop\TZM02-FullFlash\flash-128k.bin" --install-clean }
```

Type INSTALL CLEAN. Require PASS full physical readback: clean-custom. No compiler required. Alternate --install-clean-stock-profiles preserves all factory profiles (confirm INSTALL CLEAN STOCK PROFILES). --reinstall reinstalls whichever 2.0 variant is currently installed; --install returns to logging-enabled 2.0 (confirm INSTALL). Read-only --extract and existing backed-up --stage-clear remain available. No upper-row erasure needed to switch between these builds. Restoration to stock or 1.0 still requires an erased journal. Existing backup and full verification requirements remain unchanged.
