# Stock AF feedback scheduling fix — experimental
Supersedes the failed full-controller replacement. The only modified stock instructions are the 8-byte hook at 0x5174 (7 byte values differ). The 48-byte Thumb payload at 0xF900 branches to original paths: open gate resumes 0x517C, closed idle resumes 0x51A0, closed active resumes the feedback-only modulo phase at 0x518E. The original sensor acquisition, command handler, PID, full torque/PWM, stop, arrival, packet generation, and all profile/config data remain stock. It never schedules a new outgoing frame while the report gate is closed. No settling delay, cap, or watchdog was added. This is a targeted fix for modeled stale feedback only, not a proven solution for all optical false confirmations or endpoint hunts. A closed gate may also be intentional during some body states; physical IRQ timing, actual optical accuracy and the significance of the gate on-camera remain unverified.

Local tests against exact pinned stock and hash-matched owner's backup:
- 160 commands, 3200 timer phases, equal modeled RAM excluding stack, modeled GPIO/PWM, report payloads, sensor acquisition count and save records with gate open. Both reached PWM 1280.
- Closed-gate extension: stock cached 128 at prescribed position 6528 and PWM +954; patched stock cached 6528 and stopped. Retraction: stock cached 6528 at prescribed 128 with PWM -1280; patched stock cached 128 and stopped. At each prescribed position patched closed-gate motor state and output matched stock open-gate reference. Both suppressed outgoing frames. Closed idle did not sample.
- Mock programming from either exact stock or failed relocated controller to gate-only candidate and back to exact stock passed: 701 packets per write, full-range readback, six corruption refusals per starting image. No hardware writes or optical tests performed for this revision. No general assertion of equal physical speed or confirmation beep; those must be observed.

Build with clang/LLD:
```sh
clang --target=arm-none-eabi -mcpu=cortex-m0plus -mthumb -c gate.s -o gate.o
ld.lld -Ttext=0xf900 --entry=gate gate.o -o gate.elf
llvm-objcopy -O binary --only-section=.text gate.elf gate.bin
```
SHA256 of payload: 437cdbdde71d6cb3250d4276bdd923c9548e120581417202b7100e1ad695466d.
Full application+tail through 0x14000: 9783285ea4e60d458931c8b091f92a1bc426b05484f152c581ac02cb9ec623ef.

```sh
python test_gate.py STOCK.bin BACKUP/application.bin EXTRA.bin BACKUP/calibration.bin
python test_install_gate.py STOCK.bin BACKUP EXTRA.bin
python install_gate.py BACKUP STOCK.bin EXTRA.bin
```
Use --install only for controlled hardware testing, type INSTALL GATE FIX. Exact stock or exact failed v1 can be the source; --restore returns either or the gate patch to original stock with RESTORE STOCK. No unsupported live image accepted. The programmer replays the original factory data and clears all previous extended controller bytes. Full verification after cold reconnect mandatory. No retries. If interrupted, use established relocated installer --recover with verified original backup; no camera mount before complete readback.
