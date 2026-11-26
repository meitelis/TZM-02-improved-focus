# TZM-02 v1.3 feedback integration experiment

This is an offline firmware-specific candidate layer, not a flashable image.
The uploaded v1.3.0 specimen (SHA-256 b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e) was independently disassembled.

* 0x8D18(1) obtains a 16-bit GPIO sample and shifts right by two.
* 0x893C reads the calibration reference at 0x20000750. 0x8944 compares it to 0x1fff. 0x896A adds 0x3fff on one wrap path; 0x8978 subtracts from 0x3fff on the other.
* 0x8952..0x895E compares the resulting position as unsigned against 10000 and substitutes zero on failure. The candidate retains valid zero but flags the invalid case, including a negative result, before passing it to the existing supervisor.
* 0x8A50..0x8A54 scales the stock movement command by four. The bridge validates the already-clamped target against supplied runtime limits and the feedback domain. It does not redefine the Nikon protocol.

Example: reading 99, reference 100 gives -1; stock substitutes zero. During a decreasing move to target 128, the stock crossing test can accept zero. The candidate stops for feedback and will not mark arrival based on that invalid reading. Actual sensor failure frequency remains unmeasured.

## Reproduce

From candidate/ on Windows with Zig:

```powershell
zig cc -O2 -std=c11 -Wall -Wextra -Werror -pedantic focus_move.c tzm13_feedback.c test_tzm13_feedback.c -o feedback-test.exe
.\feedback-test.exe
zig cc -std=c11 -Os -ffreestanding -target thumb-freestanding-eabi -mcpu=cortex_m0plus -c tzm13_feedback.c -o tzm13_feedback.o
```

Offline validation used Clang with -O2 -fsanitize=undefined, and all assertions passed. The test compares all 268,435,456 pairs of 14-bit readings and calibration references with a separately expressed mathematical model of the observed stock conversion; it does not emulate ARM instructions or validate real sensor signals. Synthetic movement tests cover invalid-zero rejection, valid arrival, timeout and bounds. Clang --target=arm-none-eabi -mcpu=cortex-m0plus -mthumb -Os -ffreestanding produced a relocatable Thumb object with 172 bytes of .text. Test thresholds are illustrative, not production tuning.

## Remaining integration boundaries

A real patch must preserve the drive-off and latch behavior at 0x8A94, explicitly separate incomplete from verified arrival, prevent the stock report path at 0x5D82 from overwriting the new verdict, and invoke the supervisor on actual fresh acquisitions and a measured monotonic timebase. Preserve the existing safety limit and PID/drive settings. Do not select an injection location or new SRAM region until the exact MCU, flash geometry, persistent calibration and all runtime memory ownership are verified. No stock bytes were modified, and no device was connected.
