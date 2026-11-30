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
