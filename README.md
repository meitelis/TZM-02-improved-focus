# Techart TZM-02 — Early Arrival

**Current baseline: Stock Plus — Early Arrival (2026-11-29).**

The owner tested this firmware on camera and reported more stable focus and possibly less hunting. This is a subjective hardware observation, not a measured improvement in acquisition rate. The instruction-level tests, ARM rebuild and USB rollback model passed at [the original qualified commit](https://github.com/meitelis/tzm02-analysis/commit/66eaf2c70e451af53e07c1b3113120ffbc390e9f) ([CI](https://github.com/meitelis/tzm02-analysis/actions/runs/46313308665)).

The firmware is derived from factory 1.3.0 with the V2 fixes and an isolated early-arrival correction: when valid position feedback confirms that the target has been crossed, it invokes the factory motor shutdown without waiting for the next controller service. Factory drive power, maximum speed, target-selection and transmitted packet contents are unchanged. Mechanical coasting and low-light recovery remain open problems.

## Install / restore

Use the existing Windows checkout at Desktop\TZM02-Trace with Python and the already configured USB backend. The user's original stock binary and verified per-unit backup must exist at the paths below. Keep the backup private and never replace it with a different unit's calibration.

To reinstall the current baseline from the cleaned main branch:

```powershell
cd "$env:USERPROFILE\Desktop\TZM02-Trace" -ErrorAction Stop; git fetch origin main; if($LASTEXITCODE -eq 0){git checkout --detach origin/main; if($LASTEXITCODE -eq 0){py trace\install_persistent.py specimens\TZM02-backup-20261126-165713 specimens\TZM-02-VER-1-3-0.bin --upgrade-arrival}}
```

Confirmation: `INSTALL EXPERIMENTAL ARRIVAL`. If already installed, no programming is necessary.

To revert to the verified Stock Plus V2 baseline:

```powershell
cd "$env:USERPROFILE\Desktop\TZM02-Trace" -ErrorAction Stop; py trace\install_persistent.py specimens\TZM02-backup-20261126-165713 specimens\TZM-02-VER-1-3-0.bin --restore-v2
```

Confirmation: `RESTORE STOCK PLUS V2`. V2 is not unmodified factory firmware. Both operations require exact preflight and full cold-reconnect verification. Do not retry failed programming packets.

The original official firmware and factory backup remain in the private [specimen archive](https://github.com/meitelis/tzm02-analysis/tree/f772d3812546a2c393fb59fd37dacc0cc0597fa9/specimens). If missing from the working directory, restore only the necessary files from that pinned commit, not all Nikon research inputs.

## Development

- [Current ARM patch](trace/early_arrival.s) and [pinned image builder](trace/early_arrival.py).
- [Hardware evidence and corrective rationale](trace/V5-HARDWARE-RESULTS.md), [recovery investigation](trace/RECOVERY-INVESTIGATION.md), [protocol audit](wide-audit/README.md).
- [Regression tests](trace/test_early_arrival.py) and [qualification workflow](.github/workflows/persistent-trace.yml).
- Internal compatibility builders, historic-image recognition and diagnostic test fixtures are retained only because the current verified installer/test suite uses them. They are not recommended alternative firmware versions.

The old standalone experimental installers and superseded research workflows are removed from the active tree, not erased from Git history.

Next priorities: velocity-aware deceleration and settling with factory maximum drive preserved, accurate Nikon position feedback, safe handling of continuous retargets, and evidence-supported bidirectional recovery in low light. Preserve AF-S, AF-C, focus confirmation, EXIF/IBIS, profiles, factory calibration and rollback. Validate real optical sharpness, not just encoder agreement or the green indicator.
