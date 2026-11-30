# Feedback Guard

Candidate on adaptive-af. Source compiled for Cortex-M0+, based on the verified stock image and the existing Early Arrival behavior. The first corrective experiment does not change the PWM limits, speed schedule, PID coefficients, Nikon packet format or the endpoint selection policy.

- Validate the raw/reference-derived normalized encoder position before arrival, movement request and due controller service. Legitimate calibrated zero is accepted. On invalid feedback stop active drive through the factory shutdown, clear the internal arrival latch and reset PID error/output history. Resynchronize controller history at the next valid sample. The next valid Nikon request can restart normal motion; no autonomous search.
- Preserve the factory 50-service budget for identical active requests with no measured progress. A new target or measured progress retains normal factory retargeting. This bounds a continuous stalled run but does not prevent subsequent independent retries.
- Keep parking and factory calibration handling, protected flash and rollback checks. One zero-initialized RAM flag uses the previously tested logger region.
- The previous endpoint experiment is deliberately excluded. No evidence yet establishes a repeated mode-18 search request on actual hardware. Low-light recovery may remain unchanged.

Tests execute real compiled Thumb code in the pinned emulator and verify the source-generated patch bundle. Mechanical load, actual timing, optical accuracy and the frequency of invalid feedback in real acquisitions are not established by simulation.
