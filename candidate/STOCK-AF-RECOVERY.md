# AF recovery experiment, derived from stock v1.3.0

This is not a hardware-validated release. The camera firmware comparison establishes common Nikon AF service and queue names, not specific Nikon wire messages or motor semantics. Rechecked all 16 decoded body module CRCs locally; the Z9/Z8 provisional AF queue pointer mapping leads to apparent instruction interiors and remains unresolved. No Nikon motor parameters, body or lens code copied into TZM. No autofocus accuracy claim based solely on identification strings.

Three isolated changes to stock:
- 0x5148, 116-byte active-only refresh scheduler (same code as stock_active_gate.s in stock-13-endpoint-recovery). No unsolicited periodic transmissions and gate-closed idle unchanged.
- 0x5450, 120-byte target selector: fresh sample if report gate closed, retain original fallback target selection unless measured position is already at chosen endpoint. Exact mode retains conversion and clamp.
- 0x8a48, 72-byte target setter: clear PID errors and accumulator and seed previous position only when new target starts from idle, retain history on active retarget. Stock PID coefficients, speed curve, PWM, motor limit, feedback conversion, shutdown, completion and timeout unchanged.
277 changed bytes; SHA256 62dc1da9800c48700fe495cf805100602364dfefeaf54ea5b06e6f8b7e760537.

Executed local checks: the intermediate selective-search build passed 336 fallback cases, 5042 exact command values, 16 closed-gate immediate commands and 192 ordinary motor/report cycles. The final combined build passed four modeled timeout reversal traces (stock commanded wrong direction six times, modified correct direction six times), 64 active retarget comparisons, 192 initial ordinary cycles; additionally repeated four reversal scenarios, 192 ordinary cycles, six bidirectional gated recovery scenarios with user's actual saved calibration. Validated candidate hash, altered stock rejection, simulated 322-packet install and rollback, protected mismatch rejection and 256 HID frame round trips. Model runs stock code with simulated encoder, DMA and peripherals, not physical hardware. Some reports use synthetic position trajectories. The full instruction fixture is still in the earlier offline archive, not self-contained here.

Limitations: hardware optical accuracy and beep not validated, no autonomous movement if body stops issuing commands, report timing/interrupt preemption not physically measured; no change yet to stock invalid-encoder-to-zero and timeout/arrival latch ambiguity. Native Windows HID transport requires first physical preflight. Existing libusb transport previously worked. No writes in this development step. Do not mount after a post-write mismatch. Keep original backup and restore if behavior worsens.

Build: py stock_af_recovery.py STOCK.bin recovery.offline-image
Installer model: py test_install_stock_af_recovery.py STOCK.bin
Read-only preflight: py install_stock_af_recovery.py BACKUP STOCK.bin
Explicit installation: add --install; confirmation INSTALL AF RECOVERY TEST
Restore exact candidate: --restore; confirmation RESTORE STOCK
