# Progress ledger — 2026-11-30

## Established
- Z9 hardware captures, 15 valid headers, precise 027e data target replay and 037e endpoint selection verified against stock TZM instructions.
- Z9/Z8/Z6 II packages decoded with pinned legacy table: 16 module CRCs and three package CRCs verified. FTZ and native Z50 decoded RX images match pinned SHA-256 values.
- Z9/Z8 contain all 14 consecutive Z6 III command records with 48-byte stride. The six selected builder/parser instruction sequences agree after normalizing relocated branch targets. See [handler run](https://github.com/meitelis/TZM-02-improved-focus/actions/runs/46332492364).
- [Parameter sweeps](https://github.com/meitelis/TZM-02-improved-focus/actions/runs/46332722968): four 16-bit fields independently varied over eight values; every case with reference zero selected 6528 and returned 55000d00009e. Five measured positions also selected 6528. Reference 832 selects 6528, 833 selects 128. This demonstrates dependence on the separate reference, not proof Nikon expects a particular policy.
- 037e request's first u16 (528) matches measured position/4 in one retained event. Meaning not yet established.
- No exact body-table layout matched Z6 II or decoded RX lens images; absence is inconclusive.

## Current investigation
- Trace the object-9 reply buffer getter and candidate readers; locate command-table access and indirect dispatch. Direct branch and page matches require control-flow confirmation.
- Distinguish the four request fields' origin, units and flags; trace body consumers of four response bytes.
- Establish exact DMA transaction lengths and ownership, investigate the 42-byte feedback channel and the separate reference field.
- Redesign recorder for complete request/reply pairs and explicit overflow. Missing events cannot be reconstructed as real captures.
- Cross-reference FTZ and native lens independently; Viltrox application remains encrypted (both update archives inspected, no key).

## Scope
No corrected autofocus firmware is qualified by this research. The current hardware improvement remains Early Arrival; no changes to main or adaptive-af. Actual optical focus and motor settling require camera tests.

## Follow-up — verified body-side state and executed replay

- [Runtime mapping and dispatch](https://github.com/meitelis/TZM-02-improved-focus/actions/runs/46334055668): Z9 command dictionary at RAM 0xa02a2c268; generic lookup 0x410a353c; request constructor 0x410a2ea8; builder dispatch 0x410a3694; parser dispatch 0x410a3734. The table is selected by internal command index, not direct calls to each handler. Index 39 is 027e and 40 is 037e. Constructor direct caller 0x41090b70 is the next upstream tracing point (Z8 0x4108b0f0).
- Z9 write getter 0x410a272c, read getter 0x410a2ac8, object 9 write leaf 0x410a2a88. Object 9 address is 0xa04858740 + 0x406b + bank*0x104; write selects opposite bank, read selects current. Z8 equivalents verified. Special parser at 0x410a3794 updates both banks but its caller branches on index 0x1b (extended 0x70 group), not established as the periodic 42-byte channel.
- [Field mapping](https://github.com/meitelis/TZM-02-improved-focus/actions/runs/46334224450): Z9 field dictionary at RAM 0xa02a2e128, 40-byte records, getter 0x410a3c18. Z8 has the same 21 object-9 descriptor layouts. For Z lens kind, 77 reads object+6, 78 reads +7, 79 reads LE16 +8, and 150 reads +10. Field 77 is constrained to 0..6 by a downstream routine (out-of-range becomes 2); field 78 is saved when field 77 is zero. Field 79 is passed as a length to a bounded checksum routine in one extended-data context. Do not equate any of these with optical AF confirmation.
- [Executed ARM64 replay](https://github.com/meitelis/TZM-02-improved-focus/actions/runs/46334500987): actual Z9 and Z8 builders produce the expected bytes for synthetic source fields including nonzero flags. Actual 027e/037e parsers store the four payload bytes into the inactive bank and leave the active bank intact. With a modeled bank-selector flip, actual field getter decodes Techart's observed/staged reply 55 00 0d 00 00 9e as 77=0, 78=13, 79=0. Both bank choices pass on both camera versions. Synthetic 067e input with bytes 3..4=12 34 and byte 5=ab decodes 79=0x3412, 150=0xab. These establish serialization and field access, not actual AF or timing.
- A separate fixed-stride scan for the seven 7e-family command values in both decoded RX lens images found no matching sequence (4 or more of 7 at stride 2..64). They require a different dispatch-recovery approach; the lack of a table match is not evidence of a protocol difference.

## Remaining completion gates

The meaning and origin of all four 037e parameters remain unresolved; the camera request caller is now identified. The actual periodic feedback consumer and optical search state are not decoded. V5 capture gaps and unknown full data suffix cannot be recovered from existing logs. Before a corrective release, require complete phase-aware physical capture, validated field semantics or a deliberately bounded experimental change, encoder/torque/timing regression, and user hardware A/B testing. No physical firmware update has been performed here.

## Upstream movement producers and dictionary completeness

- [Full dictionary run](https://github.com/meitelis/TZM-02-improved-focus/actions/runs/46335964672): 90 primary and 74 extended command records with in-range builder/parser addresses on both EXPEED 7 bodies. Neither table has a fixed 42-byte TX or RX record. This narrows the search for the adapter's periodic 42-byte frame but does not establish a separate physical link; variable-length and non-dictionary transfers remain possible.
- [Wrapper tracing](https://github.com/meitelis/TZM-02-improved-focus/actions/runs/46336215515): Z9 wrapper 0x41090ae8, Z8 0x4108b068, each has 259 direct branch references. The bounded register slice leaves 80 unknown at first pass. Do not equate constant presence in a nearby window with an argument.
- [Producer verification](https://github.com/meitelis/TZM-02-improved-focus/actions/runs/46336491108): Z9 ordinary 027e producer 0x41092b74, direct caller 0x410715e8; ordinary 037e producer 0x41092de0, direct caller 0x4107166c. Z8 equivalents 0x4108d0f4 / 0x4106bcd4 and 0x4108d360 / 0x4106bd58. Their ordinary paths explicitly load internal command index 39 or 40 and converge at a shared dispatch. Both select the ordinary path when the queried classification is 3 and source u32 at +0x2c equals 2; classification 1 instead chooses primary indices 72/73 (E2/E4), and another branch uses extended indices 23/25 (B070/B270). Classification and branch meanings are not yet established.
- Ordinary 037e copies the first eight input-structure bytes unchanged into the builder input, which serializes them at wire bytes 3..10. Ordinary 027e copies its first four input bytes into the builder input, which serializes them at wire bytes 5..8, and copies input halfword +4 to wire bytes 3..4. Therefore the captured 037e first halfword and the 027e measured precise target occupy equivalent source offsets; the prior single-event correlation with current position is suggestive but does not establish that it is always a measured-position reference. Both producers retrieve another six parameter bytes through a common service call and copy them into the final block.
- Next upstream step: locate the producers of the event payload referenced by [x19+0x20] in the callers above; analyze paired completion callbacks 0x41074dd0 / 0x41074e28 and compare the ordinary/alternate command semantics. Investigate separate transport and DMA for the 42-byte report. No modified adapter or camera image has been generated.

The new research scripts execute alongside the existing replay tests. All five investigation workflows above passed their relevant steps; a pass means the offline analysis completed, not that the camera's optical autofocus is solved.
