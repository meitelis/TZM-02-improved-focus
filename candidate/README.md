# Candidate autofocus movement controller

`focus_move.c` implements the movement decision above the existing motor drive. Its input is one target and a stream of timestamped encoder positions. It asks for drive in either direction, drive off while checking position, verified arrival, or an incomplete stop. A target crossing alone cannot complete the move. If the mechanism comes to rest outside tolerance after crossing, the controller can request a bounded corrective move toward the same target. The original deadline spans all corrections.

## Reproduce the tests

From this directory, with Zig 0.14.1 on the path, run:

```powershell
zig cc -std=c11 -Wall -Wextra -Werror -pedantic focus_move.c test_focus_move.c -o focus_move_test.exe
.\focus_move_test.exe
zig cc -std=c11 -Os -ffreestanding -target thumb-freestanding-eabi -mcpu=cortex_m0plus -c focus_move.c -o focus_move.o
```

The host program exits successfully when every assertion passes. It replays overshoot and correction in both directions, a stalled drive, repeated or missing feedback, arrival after fresh stable readings, an invalid sample during a new target, exhausted corrections, and oscillation at the tolerance boundary. These are synthetic position traces with illustrative thresholds. The final command checks the C source against the candidate CPU and produces a relocatable object.

## Integration requirements

Supply fresh encoder measurements with a validity flag from the acquisition layer, including any indication of an invalid sample before it is converted to zero. Keep timestamps monotonic and relative to the current move. Discard samples from prior commands. Call the supervisor even when no new measurement arrives so the deadline still takes effect. An unflagged sensor error that looks like a valid position cannot be detected reliably by this algorithm.

A future adapter integration needs to honor the existing travel, current and drive limits, remove motor power on verification or terminal actions, and pass the measured position through to the camera. The mapping of an incomplete move to a Nikon message is unresolved. Select tolerance, quiet-window span, dwell, correction budget and deadline from measured hardware behavior. The source provides no production defaults. Optical accuracy, time to focus, and compatibility on both bodies remain unmeasured. Verified recovery and explicit authorization are prerequisites for changing the adapter image.
