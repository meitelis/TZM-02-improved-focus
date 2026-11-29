# Adaptive AF development

The installed Early Arrival firmware remains on main. This branch builds a new source-driven experimental image from Cortex-M0+ assembly and compiled C, with fixed flash allocations and no new RAM allocations. The four active hooks retain the factory motion limits and communication. The C arrival routine implements encoder-confirmed shutdown; exact binary equivalence is not a requirement. The regression gate is actual instruction behaviour, preserved command replies, protection checks and rollback.

## Build (offline)

Install clang, LLD and LLVM tools. From the repository directory:

```powershell
py build.py --backup specimens/TZM02-backup-20261126-165713 --stock specimens/TZM-02-VER-1-3-0.bin --output adaptive-af.bin
```

This produces an application-range image for testing, not a vendor updater file. The normal installer continues to install/restore the known-good version only. Do not flash the development image until its installer and physical qualification are ready.

`src/predictive.c` implements a bounded, direction-aware stopping-distance recommendation using consecutive valid samples and configurable deceleration. It never asserts target crossing before crossing, ignores retargeted or invalid samples and has no access to hardware. It is intentionally not linked into the active firmware until sample cadence, coasting behaviour and the correct integration point are verified. Test parameters are illustrative, not calibrated for the adapter.

Next: measure sample timing and coast characteristics, integrate predictive cutoff with real motor state and timeout/retarget handling, then compare actual AF-S/AF-C optical performance and low-light recovery. Never falsify reported position or synthesize camera focus confirmation.
