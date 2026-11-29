# Codex handoff: whole-system autofocus redesign

## Objective
Improve Techart TZM-02 v1.3.0 on Nikon Z9 and Z6 II with vintage manual lenses. Prefer optical precision and reliable reacquisition over speed; preserve factory motor torque/PWM and maximum speed, normal AF-S/AF-C, focus confirmation/beep, manual focusing, lens profiles, EXIF/IBIS, calibration, shutdown/parking and rollback. Do not equate motor target arrival with optical focus. Work from evidence, consider alternative architectures and communication/feedback corrections, not just patches to the last hypothesis.

## Actual hardware evidence (Z9, 2026-11-29)
The installed diagnostic firmware was recognized as TRACE-FAILURE, based on Stock Plus V2; flash readback and integrity check passed. The previous TRACE-MARKER recorder established that application-side persistent logging works. The user reports that after reaching maximum extension they recovered autofocus by pointing at a much closer subject. Therefore electronic lockup is not established; optical capture-range and protocol state are plausible.

Normal captures (mode 16): target 3340, stopped 3337, error -3, 1433 dispatched records before snapshot; target 2164, stopped 2173, error +9, 3366 records. Both directions worked in these examples. The second session had failures later, not captured by its first-stop trigger. Fallback reference was zero throughout both.

Failure capture: target 6528, final cached encoder position 6653, mode 18, state 25. This is +125 counts beyond the target, not proof of hitting a mechanical stop or proof of a physical overshoot without checking encoder validity. RX buffer snapshot, not wire packet boundaries; timer phase modulo 2000, not milliseconds. All retained rows had fallback_reference=0. Columns below are sequence, phase, RX 12-byte prefix, before position, before target, after target, mode before/after, flags before/after. After position equals before position for all rows.

```csv
sequence,phase,rx_prefix,position,before_target,after_target,before_mode,after_mode,before_flags,after_flags
5447,1696,55020800ffa200fe00000000,2115,2020,2020,16,16,25,25
5448,1708,5515017e0308000c00000000,2115,2020,2020,16,18,25,25
5449,1709,550608100200004d15ff3f6d,2115,2020,6528,18,18,25,21
5450,113,551601760005001915ff3f6d,2300,6528,6528,18,18,21,21
5451,120,55022c00ff7e00f9000000ab,2311,6528,6528,18,18,21,21
5452,126,55020400ffa6005e00000000,2323,6528,6528,18,18,21,21
5453,313,55020800ffa200f900000000,2529,6528,6528,18,18,21,21
5454,545,551a01160001007900000000,2920,6528,6528,18,18,21,21
5455,546,550300a80001007900000000,2920,6528,6528,18,18,21,21
5456,734,551b01760005001400000000,3291,6528,6528,18,18,21,21
5457,741,55022c00ff7e00f4000000ab,3311,6528,6528,18,18,21,21
5458,748,55020400ffa6005900000000,3330,6528,6528,18,18,21,21
5459,930,55020800ffa200f400000000,3686,6528,6528,18,18,21,21
5460,1346,551f01760005001000000000,4516,6528,6528,18,18,21,21
5461,1353,55022c00ff7e00f0000000ab,4516,6528,6528,18,18,21,21
5462,1359,55020400ffa6005500000000,4535,6528,6528,18,18,21,21
5463,1532,552401160001006f00000000,4881,6528,6528,18,18,21,21
5464,1533,550300a80001006f00000000,4881,6528,6528,18,18,21,21
5465,1547,55020800ffa200ed00000000,4921,6528,6528,18,18,21,21
5466,1968,552601760005000900000000,5793,6528,6528,18,18,21,21
5467,1975,55022c00ff7e00e9000000ab,5816,6528,6528,18,18,21,21
5468,1982,55020400ffa6004e00000000,5816,6528,6528,18,18,21,21
5469,164,55020800ffa200e900000000,6315,6528,6528,18,18,21,21
```

Critical transition: 0x7e01 selector 3 (mode 16 -> 18), then real packet prefix 55 06 08 10 02 00 00 (opcode 0x1008, byte 1=6), target 2020 -> 6528. Do not substitute a synthetic 0x000c command for this capture in replay. In stock function 0x5450, exact mode 16 is distinct; non-exact path at 0x545a reads halfword 0x20000ac2 and selects an endpoint with threshold 832/833 in quarter-position units. Zero selects 6528. Why zero exists and whether it is intended is unknown. A near-subject recovery means it is possible that the body has no actionable optical error signal while severely defocused. Reversing endpoints on another request would not help if no new motion request arrives.

## Resources
- Verified original stock and complete unit backup archived at commit f772d3812546a2c393fb59fd37dacc0cc0597fa9, paths specimens/TZM-02-VER-1-3-0.bin and specimens/TZM02-backup-20261126-165713/. Validate SHA256SUMS. Keep private; do not redistribute proprietary images or calibration.
- Stock Plus V2 baseline commit 0534ae50a1b235df8cb5e0cdcfaf74a0743fdbbd; exact application image SHA fd208b8e0cba86947c7440a6e259d69a4cc243649b40b5009429a582c492eeb0.
- Current diagnostic branch nikon-command-trace, installed V4 commit eb3aa6ee752e62ddb95d845cf3e43f5f4e2a101c. trace/persistent_failure.{c,py}, trace/test_failure.py, trace/install_persistent.py; earlier trace/persistent_marker files contain physically proven flash-save pattern. Read wide-audit/README.md, protocol-fix/README.md, af-audit/history/test_v6_subset.py and existing instruction emulator/tests. Older trace/README.md is stale.
- RX foreground hook literal 0x5da8 -> stock dispatcher 0x55e5. TX command reply staging 0x740c (pointer and length setup) after 0x5e88 checksum; periodic report path 0x5f34 -> 0x69f8. Inspect both, including DMA coherence and timing. Existing tests suggest periodic position is scaled /4; do not assume entire reply layout is decoded.
- Flash 128 KiB, 64-byte pages, 256-byte rows; real dock NVM PARAM=0x30800 LOCK=0xffff. Proven updater limit 0xff00, reserved logger code 0xfa10..0xfc00 and log 0xfc00..0xff00. Do not expand range without independent validation. RAM logger at 0x20001000..0x20001300. Preserve boot/config/calibration/other flash and exact live-image verification.

## Next steps
1. Independently audit the entire firmware and Nikon references, including all reads/writes (direct and indirect) of the fallback reference, exact real packet replay and reply/status behavior. Determine whether reference comes from stale data, packet state, initialization or intentional semantics. Audit endpoint limits, units, invalid encoder states, report cadence, movement completion, AF-S/AF-C and optical search behavior. Review other possible architectures and document tradeoffs, including bounded adaptive bidirectional scan/recovery only when protocol evidence supports it. Do not infer native Nikon semantics solely from numeric opcode collisions or patents.
2. Build a robust recovery trace: freeze a pre-endpoint snapshot in RAM, keep event-focused post-endpoint RX and actual outgoing response/report observations, capture failed reattempt(s) and near-subject recovery before saving. Consider distinct bounded pre/post windows and compact event records, preserve exact firmware timing and safe foreground-only bounded flash writes; avoid flash writing during motion and premature freezes. If trigger cannot observe recovery, offer explicit safe capture alternative. Existing successful flash logger is evidence, not proof of arbitrary writes or timing.
3. Build executable regression tests using exact captured packet prefixes and verified dispatch paths, including ordinary movement parity, mode transitions, valid/invalid encoder reads, repeat search, shutdown/parking, profile/calibration, reply byte parity for unaffected paths, failure recovery, flash boundaries and byte-exact rollback. Check source-to-payload reproducibility, run CI before install. Avoid overclaiming emulator results as hardware tests.
4. Only then implement a minimal isolated corrective candidate or a better architecture justified by the evidence. Keep stock motor law unless separate measurements establish a motor fault. Do not force all modes to 16, fake Nikon focus confirmation, or move without verified command semantics. If alternatives are plausible, compare them and expose a reversible experiment instead of claiming a fix.
5. Produce concise install/extract/restore PowerShell one-liners that start with cd "$env:USERPROFILE\Desktop\TZM02-Trace" -ErrorAction Stop, use archived specimens relative paths, exact commit and explicit confirmation. No flashing without verified live image and rollback. User values actual working code, not repeated speculative firmware versions.

No corrective firmware was produced by this handoff. The critical unresolved question is what Nikon sends and what the adapter reports after stopping, including recovery. 
