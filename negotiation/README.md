# New Arrival 3.0 — capability and movement diagnostic candidate

This branch is separate from the current clean image. The motor-control source is unchanged from Early Arrival 2.0 Clean; the custom 58 mm focal profile is retained. The candidate does not change identification bytes, lens classification, motor torque, stock schedule, calibration, or Nikon reply contents. It is not a demonstrated new optical improvement.

## Findings motivating the experiment

Actual [classifier replay](https://github.com/meitelis/TZM-02-improved-focus/actions/runs/46711736592) passed 512 cases per body (Z9 C5.33 and Z8 C3.12). The primary table index 0 is command 0010 (28 bytes). Its completion/dispatch wrapper conditionally calls the classifier when index is zero: Z9 0x41087544 -> 0x410a32e8 -> 0x410a3838; Z8 0x41081af0 -> 0x4109d868 -> 0x4109ddb8. The provider returns a fixed shared RX buffer, and the classifier computes kind = 2 - (byte9 >> 7). The ordinary parser-dispatch disassembly indexes a 48-byte table record using the index and reads the parser pointer at offset 0x20. Actual body RX transport and complete startup are not modeled here.

The stock TZM staged 0010 reply has byte9 = 0x80. Independent [Z6 III emulator research](https://github.com/WonderLantern/z63-qemu/blob/main/patches/0057-Z-6III-a-synthetic-lens-on-the-mount-the-EXPEED-s-le.patch) uses the same flag in a synthetic Z-lens initialization. Thus the literal FTZ name is not proof of F-mount classification. The Z6 III research reports startup fields in 0074 (58/59/62), 0076 (333/334), and 0015 on its kind-2 route. The stock TZM 0076 staged reply has byte4=0x40, consistent with the synthetic startup flag; stock 0074 differs from the synthetic response, so do not import its values blindly. The real Z9 and Z6 II startup captures remain necessary. None of the synthetic frames are genuine native-lens wire evidence.

## Instrumentation

Five selected startup queries (0010, 0074, 0076, 0020, 0015) are captured at most once per boot. Also record candidate movement headers 027e/037e/067e and candidate data snapshots when the prior adapter context is 14/16/18. Keep the first five and most recent per quiet period. Each record captures up to 18 RX bytes, first staged length and up to 14 TX bytes, prior mode, phase, measured position and target after dispatch. Fourteen TX bytes include the 0010 capability bits. No claim that staged bytes actually reached Nikon, nor that all RX snapshots are complete wire frames. Repeated polls, unselected messages, other stages and overflow events may be missed. The omission counter covers overwritten selected events only.

Rows use a new magic, a checksum and the existing 32 KiB journal at 0x14000..0x1bfff. No overwrite of occupied rows; preserve previous logs. Save only after an observed open gate, motor idle, quiet service, and verified NVM geometry/lock/readiness. Uncommitted records are lost on power-off. A quiet window is not guaranteed. Physical timing/optical behavior and safe flash writes require owner validation.

## Release gate

Do not install unless the exact release manifest is checked in and the candidate's source and mock-installer workflow passes. The installer uses the pinned original full backup and recognized 2.0 images; verifies all 128 KiB before/after, including protected flash and the journal. Return to clean-custom using the same installer without erasing the journal. No Nikon body firmware is modified.

## Qualification history — 2026-12-07

[Initial run 47788257905](https://github.com/meitelis/TZM-02-improved-focus/actions/runs/47788257905) verified the pinned specimens and built the candidate (application SHA-256 `3cd5588c89034a04a3ce0fcdc989687fa3451490735b0adfcc51d99d3e14d86c`). The five startup snapshots, exact stock staged replies and first journal row passed. The second motion row did not appear in the model. The fixture had explicitly closed the communication gate for the first flush and did not explicitly reopen it before the second session. The next test reopens the gate and adds pending-row and post-flush diagnostics; this is a hypothesis, not a proven explanation of the failure. Mock-dock qualification now runs against the freshly built manifest rather than waiting for a release file. No flashable bundle is published until both tests pass. No physical or optical validation has occurred.

## New Arrival 3.0

The second run on the predecessor branch wrote a valid first row but left cursor zero and the failed latch set despite an idle gate. The revised test models the NVM STATUS write-one-to-clear semantics, as in the earlier register-level qualification, and checks that the first successful write advances the cursor and clears the failure latch. This is a fixture correction under test; the firmware code itself has not changed. Installation remains blocked until source and installer qualification pass and a pinned release manifest is committed.

## Qualified hardware-test release — 2026-12-07

[Qualification 47789496534](https://github.com/meitelis/TZM-02-improved-focus/actions/runs/47789496534) passed startup staging, persistent row advance, low-light endpoint and selected-target parity, bidirectional crossing/coast/stable-sample and retarget parity, NVM guards, and full-size mock-dock installation/extraction/rollback. The status W1C model correction resolves the earlier repeated-write test failure. The firmware payload is unchanged from the first build. Application SHA-256: `3cd5588c89034a04a3ce0fcdc989687fa3451490735b0adfcc51d99d3e14d86c`. This is a logging-enabled hardware-test candidate, not an optically validated improvement over Clean.

From the existing PowerShell checkout:

```powershell
cd "$env:USERPROFILE\Desktop\TZM02-Flash-Audit"; git fetch origin new-arrival-3.0; if($LASTEXITCODE -ne 0){throw 'Fetch failed'}; git switch --detach FETCH_HEAD; if($LASTEXITCODE -ne 0){throw 'Checkout failed'}; py negotiation\manage_negotiation.py --dump "$env:USERPROFILE\Desktop\TZM02-FullFlash\flash-128k.bin" --install
```

Type INSTALL and require PASS full physical readback: negotiation before mounting. For log extraction use --extract with a new filename; return to Clean using --restore-clean. Leave the powered camera idle between test series so the pending row can save. Do not mount if full readback fails.
