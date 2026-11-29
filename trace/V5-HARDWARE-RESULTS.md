# Physical V5 recovery capture and early-arrival experiment

The user tested on the Z9 with both AF-S and AF-C. No per-event camera AF setting was recorded, so neither the mode 16/18 interpretation nor the individual trace events can be assigned to AF-S or AF-C. The adapter's internal mode is not the camera AF mode.

## Physical findings
V5 installed and verified by full readback (125cc911882be54db2fb6144ba704e98ac16ec7d33c3f6c2a9be3d2ba719d387). The validated recovery trace recorded endpoint position 6636, target 6528; later precise movement stopped at 3379, target 3416. There were 1569 RX dispatches, 3630 periodic TX calls, 374 retained-event candidates and 342 omitted middle events. Last recorded idle report units 1634. Thus it does not establish whether repeated mode-18 search requests were received during the omitted interval.

All first 16 events are idle periodic transmit staging: target 6528, reference 0, mode 18, active 0. Phase is timer count modulo 2000, not time in milliseconds. These were staged buffers, not independently observed wire reception. Position/report pairs:

```csv
phase,position,reported_position_units
1710,6653,1663
1720,6668,1667
1730,6683,1670
1740,6699,1674
1750,6714,1678
1760,6729,1682
1770,6744,1686
1780,6757,1689
1790,6771,1692
1800,6782,1695
1810,6793,1698
1820,6804,1701
1830,6814,1703
1840,6821,1705
1850,6829,1707
1860,6836,1709
```

The measured position advanced at least 200 counts after the idle marker and 308 beyond target. It is consistent with decelerating coasting after shutdown but physical motor current/torque was not captured; encoder error is not excluded. Reported units follow actual cached encoder position /4; do not clamp or fabricate them without a verified protocol limit.

The latest retained events show active precise mode 16 and actual RX prefixes, after switching to a closer subject:
```csv
sequence,phase,position,target,prefix
358,738,3848,3548,550608ff3f770300
359,900,3752,3548,55ed017e02070036
360,903,3752,3504,550608ff3f6c0300
361,1066,3664,3504,55ef017e02070034
362,1067,3664,3360,550608ff3f480300
363,1123,3642,3360,55f30116000100a0
364,1229,3605,3360,55f5017e0207002e
365,1230,3605,3464,550608ff3f620300
366,1394,3570,3464,55f7017e0207002c
367,1394,3570,3464,550608ff3f620300
368,1558,3533,3464,55fc017e02070027
369,1559,3533,3352,550608ff3f460300
370,1722,3485,3352,55fe017e02070025
371,1723,3485,3416,550608ff3f560300
372,1888,3421,3416,5503017e02070020
373,1889,3421,3416,550608ff3f560300
```

## Isolated corrective experiment
The foreground sample path at 0x5d7e calls the encoder acquisition, then at 0x5d82 calls the stock arrival predicate via literal 0x5db8 (0x8a09), storing its result in the arrival latch. Stock motor service separately invokes the controller and arrival predicate, then stock shutdown 0x8a95 on arrival. This separates confirmed arrival from output shutoff and can allow additional travel.

The early-arrival experiment redirects only the sample-path arrival call. It calls the original predicate, preserves its return, and invokes the original shutdown immediately if active/pending, valid nonzero encoder sample <=10000, recognized direction, and measured position has crossed the actual target in that direction. Never starts an autonomous move, changes packet contents, endpoint limits, or PWM law. This change may reduce service latency, but cannot eliminate mechanical coast by itself. Actual on-camera AF accuracy, continuous retargeting and timing need validation. The exact recovery prefixes are replayed in the test with modeled state/position; missing frames and first mode context are synthesized rather than claimed as an entire real wire trace.

Payload assembled from early_arrival.s with clang/LLD, 84 bytes, SHA-256 3d412ddee35f6a88277a25e4761b8a01a8baea782f6840780f17b8edc4afa723. CI commit 66eaf2c70e451af53e07c1b3113120ffbc390e9f verifies the exact recompiled bytes and instruction-level tests. Check its actual result before installing. Candidate is based on V2, not V5; it does not retain the recorder or write diagnostic flash. Existing installer retains exact detection of V5 and earlier images, explicit confirmation and rollback. Preserve V5 data locally before upgrade. No proof of better physical autofocus yet.

Next architectural decisions: quantify coast and update rate; use a model with un-clipped travel (earlier plant clipped at nominal targets, concealing overshoot); consider velocity-dependent braking/fine settling with full original drive available; separately test search-direction changes only for verified movement semantics; retain truthful reports and avoid synthetic focus confirmation. This is not a complete remedy for low-light reacquisition.
