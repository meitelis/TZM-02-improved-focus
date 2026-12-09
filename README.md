# New Arrival 3.1 RC1 for the Techart TZM-02

This experimental build targets intermittent loss of autofocus on the GitHub New Arrival 3.0 diagnostic firmware. It keeps the 58 mm profile and motor drive settings and removes diagnostic recording from the camera's receive, transmit and motor service paths. The injected ARM payload shrinks from 1,504 to 652 bytes. The dock preserves existing journal entries.

## What the tests reproduced

* **Service stall.** After a recorded request and a quiet period, 3.0 calls the stock flash writer synchronously from motor service. In the instruction replay the controller was ready at entry, then its READY bit was deliberately held low after the row erase command. The service polled READY 3,899 times in a 20,000-instruction budget and was still in the wait loop at `0x75be`. Both 3.1 and Clean 2.0 returned and accepted the next move in the same scenario. This is one mechanism consistent with recovery only after a power cycle. No trace from the reported freeze identifies the physical trigger.
* **Encoder settling.** In 3.0, alternating between two adjacent counts after shutdown kept the internal arrival latch clear through 64 refreshes. A new target still worked. In 3.1, three readings within one count of a fixed anchor qualify as settled. Continued one-count drift moves outside the anchor window and restarts the count. Tests cover both directions, retargeting and invalid feedback. Optical focus and lock frequency still require camera testing.

## Windows dock procedure

Extract the complete package. Run these commands in its top-level directory with Python 3 and the existing working PyUSB/libusb0 setup. The paths below use the original owner's factory backup and full dump.

```powershell
$spec = "$env:USERPROFILE\Desktop\TZM02-Flash-Audit\specimens"
$tzmFiles = @(
    '--backup', "$spec\TZM02-backup-20261126-165713",
    '--stock', "$spec\TZM-02-VER-1-3-0.bin",
    '--dump', "$env:USERPROFILE\Desktop\TZM02-FullFlash\flash-128k.bin"
)
py negotiation/manage_negotiation.py @tzmFiles --check-image
```

With the adapter off the camera, use the USB dock for read-only identification. The GitHub New Arrival 3.0 release appears as `negotiation`. An unknown installed image needs separate identification. To retain any existing evidence, extract the journal to a new filename before testing.

```powershell
py negotiation/manage_negotiation.py @tzmFiles
py negotiation/manage_negotiation.py @tzmFiles --extract before-31.bin
py negotiation/manage_negotiation.py @tzmFiles --install-31
```

Confirm with `INSTALL 31`, follow the cold reconnect prompts and wait for `PASS full physical readback: new-arrival-31` before mounting. If verification fails or programming is interrupted, disconnect the dock and keep the output for diagnosis. Expected 3.1 application SHA-256 is `c98f6e7a6af78c95b9329ca5aae27d7e8a4e5bd094ec0f1b676cb03e5bbed562`.

For the closest comparison with 3.0, use `--restore-clean` (confirmation `RESTORE CLEAN`). Clean 2.0 custom uses the same motor logic and 58 mm profile as 3.0 with the recorder removed. To return to the exact logging-enabled 3.0 image with journal space available, use `--install` (confirmation `INSTALL`). All three operations preserve the journal.

## Reproduce the offline verification

Use the repository's pinned LLVM-MinGW 20261020 toolchain, factory specimens and reference checkout at `1e6ad9766d1c6689f368e1b6e8b986bd800f10f3`.

```text
python clean/build_clean.py --new-arrival-31 SPECIMENS new-manifest.json
python negotiation/test_stall.py SPECIMENS REFERENCE
python negotiation/test_management.py SPECIMENS release/negotiation.json
```

The [3.0 diagnostic notes](negotiation/README.md) describe the original recorder. The [research record](research/README.md) contains the earlier protocol investigation.
