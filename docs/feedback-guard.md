# Feedback Guard

Candidate on adaptive-af. Source compiled for Cortex-M0+, based on the verified stock image and the existing Early Arrival behavior. The first corrective experiment does not change the PWM limits, speed schedule, PID coefficients, Nikon packet format or the endpoint selection policy.

- Validate the raw/reference-derived normalized encoder position before arrival, movement request and due controller service. Legitimate calibrated zero is accepted. On invalid feedback stop active drive through the factory shutdown, clear the internal arrival latch and reset PID error/output history. Resynchronize controller history at the next valid sample. The next valid Nikon request can restart normal motion; no autonomous search.
- Preserve the factory 50-service budget for identical active requests with no measured progress. A new target or measured progress retains normal factory retargeting. This bounds a continuous stalled run but does not prevent subsequent independent retries.
- Keep parking and factory calibration handling, protected flash and rollback checks. One zero-initialized RAM flag uses the previously tested logger region.
- The previous endpoint experiment is deliberately excluded. No evidence yet establishes a repeated mode-18 search request on actual hardware. Low-light recovery may remain unchanged.

Tests execute real compiled Thumb code in the pinned emulator and verify the source-generated patch bundle. Mechanical load, actual timing, optical accuracy and the frequency of invalid feedback in real acquisitions are not established by simulation.

## Installation for controlled hardware testing

The compiler-produced patch bundle is checked in under `release/`; it contains only compiled patch code, not the factory firmware or calibration. SHA-256 of the full application-range candidate: `7a2f8b16a471b6f2f76879312fff3ae9f3aa5ec7de306453831ea851caa0bb4a`. The [source qualification](https://github.com/meitelis/TZM-02-improved-focus/actions/runs/46328142974) passed. This does not establish improved optical AF or solve maximum-extension search failure.

From an existing checkout, fetch and check out the adaptive-af branch, retaining the original verified specimens. Install with `py install.py --install-guard`, confirmation `INSTALL FEEDBACK GUARD`. Revert from the same branch with `py install.py --restore-early-arrival`, confirmation `INSTALL EARLY ARRIVAL`. Follow all USB cold-reconnect prompts and require PASS full readback before using the adapter. The main branch installer will not recognize Feedback Guard, so use this branch for rollback. No compiler is needed for either operation. The original source-qualification run had a reference import failure before the corrected run passed.
