# Engineering notes

## Current firmware

Four bounded changes to factory TZM-02 v1.3.0:

| Address | Purpose |
| --- | --- |
| 0x5db4 → 0xf940 | Retry transient invalid encoder samples |
| 0x5cc8 → 0xf980 | Clear retained motor output on timeout |
| 0x549e → 0xf9c0 | Refresh position before an idle exact-mode move |
| 0x5db8 → 0xfa10 | Invoke stock shutdown on valid encoder-confirmed target crossing |

Full drive power, factory movement limits, normal target selection, calibration and Nikon message formats are preserved. The image is assembled from pinned bytes and exact stock input; the Early Arrival and idle-start assembly sources are in `asm/`. No diagnostic flash writes are enabled.

## Hardware evidence

A Z9 trace at maximum extension recorded target 6528, initial inactive position 6636 and further position reports up to 6836. This is consistent with coasting after shutdown, but physical motor current was not measured. Recovery later accepted repeated precise targets while moving. Camera AF-S and AF-C are not equivalent to the adapter's internal modes 16 and 18.

On-camera testing of Early Arrival indicates substantially improved focusing, while the maximum-extension failure remains in difficult light. There is no controlled optical benchmark yet.

Next work: predictive deceleration without reducing peak drive, stable fine positioning and evidence-supported search recovery. Do not invent Nikon command semantics, forge position feedback or trigger autonomous search movements without validation.

## Validation

CI compares stock, Stock Plus V2 and Early Arrival byte for byte against the [qualified reference](https://github.com/meitelis/TZM-02-improved-focus/tree/1e6ad9766d1c6689f368e1b6e8b986bd800f10f3), runs the reference instruction-level focusing tests, checks the ARM build and tests the active installer with a modeled USB dock. This is not a substitute for on-camera optical testing.

The [hardware capture](https://github.com/meitelis/TZM-02-improved-focus/blob/bb88f1e06fed1660f66c920caeeb3af33ed0e89b/trace/V5-HARDWARE-RESULTS.md) and [protocol investigation](https://github.com/meitelis/TZM-02-improved-focus/blob/bb88f1e06fed1660f66c920caeeb3af33ed0e89b/trace/RECOVERY-INVESTIGATION.md) provide the detailed evidence. Earlier diagnostic images are not supported by the active installer; their guarded restoration tools are available in the pinned reference tree.
