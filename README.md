# Nikon Z protocol research

This branch is primarily for offline investigation. The separately qualified [TZM6 recovery diagnostic](docs/recovery-diagnostic.md) is available for controlled physical testing, not as an autofocus correction. The main and adaptive-af branches are unchanged.

Start with [the research record](research/README.md). The [progress ledger](research/PROGRESS.md) distinguishes verified results, hypotheses and next tests. The original source archives are private, pinned inputs. Do not publish firmware images, keys or calibration.

The workflow runs the recorded packet replay, validates Nikon package CRCs, compares structural command dictionaries, and inspects selected body-side routines. The protocol workflow does not access devices or modify firmware. The diagnostic workflow separately compiles and tests the bounded recorder against pinned stock bytes.
