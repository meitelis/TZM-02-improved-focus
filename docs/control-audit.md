# Motor-control and search audit

The purpose is to establish actual behavior before choosing a controller architecture. The installed Early Arrival firmware on main remains the fallback.

## Direct instruction findings (factory 1.3.0)

- 0x5148 schedules encoder sampling every ten timer phases (phase 5 modulo 10), periodic report every ten (phase 0), and motor control every hundred. The report/sample gate at RAM 0x2000082c is independent of the control deadline. Flags can coalesce. Timer phases are not physical milliseconds until the timer clock configuration is resolved.
- 0x8930 normalizes raw encoder data and stores a full position at 0x20000754 and quarter-position at 0x2000074e. Values above 10000 become zero. Zero may also represent a real calibrated zero; do not use zero alone as definitive hardware-failure evidence.
- 0x8c30 calculates signed velocity as current position minus previous control-service position (0x2000096c) and stores it at 0x20000758. It subtracts this velocity from the requested velocity before the PID call.
- 0x8998 is already a bidirectional distance-based velocity schedule: magnitude 200 above error 600, 100 above 400, 50 above 100, otherwise error divided by two. These are velocity units, not directly duty-cycle percentages. A new braking law cannot simply be superimposed.
- 0x8d60 implements incremental PID: accumulator += Kp*(e-e1)+Ki*e+Kd*(e-2*e1+e2). The output is scaled and limited after accumulator update; the state at 0x200007a8 is not clamped there. 0x8a48 updates the requested target, sets pending/enabled and resets age/latch even on repeated requests; 0x8a94 disables the four motor-output GPIO configurations, clears output pins and pending/enabled, and sets latch. The physical motor-driver decay mode is not established by this alone.
- 0x5c74 invokes velocity control before testing arrival; it stops after the 50-service age threshold. Early Arrival addresses the delayed shutdown in the foreground sampling path, not motor physics.
- 0x5450 reads mode and selects exact target or endpoint. The non-exact branch reads 0x20000ac2, compares distances from the calibrated limits at 0x20000742 and 0x20000740, and selects the farther endpoint. Real captured mode-18 0x1008 selected extension with reference zero. The origin and intended wire semantics of this halfword remain unresolved.

## Executable audit

`tests/test_control_audit.py` runs the pinned application in the historical Thumb interpreter. It measures the speed map, checks the incremental PID recurrence, exercises the actual timer dispatch, captures PWM/state under reversals and persistent-invalid reads, and compares stalled movement with and without repeated commands. The peripheral model does not measure optical focus, current, mechanical braking or wall-clock timing.

The isolated `asm/search_reference.s` experiment changes only the reference used by the stock endpoint decision for a subsequent captured-format request: mode 18, report gate open, opcode 0x1008 and byte 1 == 6, reference zero, both motor flags idle, previous target at calibrated maximum and cached position at/beyond that maximum and <=10000. It runs only in the audit model, not the normal firmware build or installer. All other requests retain the stock reference and reply. This is a counterfactual, not a confirmed Nikon protocol correction. A new request may not arrive, the camera may expect the original endpoint, and the cache may be stale. Do not flash this experiment.

The predictive C model remains a math experiment; it does not establish a need for a separate braking controller. Compare alternatives against the actual incremental controller, using physically measured feedback/drive timing and controlled optical testing. Priority: verified failure handling and Nikon search semantics, then targeted motor control changes. Preserve factory motor power, maximum speed, accurate reporting, AF-S/AF-C, parking, profiles, calibration and rollback.

## Qualification results — 29 November 2026

[CI run 46325870185](https://github.com/meitelis/TZM-02-improved-focus/actions/runs/46325870185) passed at ae674a0f5b4b8ca9218996b279258453727d789c. An earlier audit run failed because of a malformed Python test tuple; that was corrected before the successful run.

| Test | Actual instruction-model outcome |
| --- | --- |
| Velocity schedule | Symmetric, including discontinuities at 401 and 601 counts |
| Incremental PID | Gains 300/150/400, output divisor 200, minimum nonzero magnitude 100, maximum 1280; stored accumulator is not limited by this output clamp |
| Ordinary active reversal (3 stalled services, then opposite target) | Both directions reversed output correctly on the first following service; no general reversal defect demonstrated |
| Persistent invalid sample, extension | Position 800 became 0; velocity estimate -800; PWM 212 → 1280; motor remained enabled |
| Persistent invalid sample, retraction | Position 800 became 0; arrival latch set despite invalid fixture; following service stopped with accumulator 862500 and latch 1 |
| Stalled single request after 55 services | Pending 0, PWM 0, age 50 |
| Stalled identical repeated requests after 55 services | Pending 1, PWM 1280, age 1, accumulator 427500 |
| Mode-18 repeat at reported position 6653 | Baseline target 6528; guarded alternative target 128; both staged reply 55000d00009e |

The endpoint alternative passed nine exclusion cases, parking parity and idle-without-command checks. It is not a hardware-verified Nikon fix. In particular the baseline does select retraction toward 6528 when starting at 6653; the difference is the selected endpoint, not the initial motor direction. The trace did not establish whether the camera actually repeats this request after reaching the endpoint.

Prioritize the demonstrated invalid-sample/timeout defects for isolated corrective experiments rather than assuming predictive braking is required. Invalid raw feedback must not drive the velocity controller or be treated as target crossing. Any revised timeout policy must still allow legitimate AF-C retargeting and bounded movement; the fixed-position fixture does not establish a physical stall threshold. Do not equate modeled PWM with electrical current or prove a physical root cause from these results. The installed Early Arrival image is unchanged.
