# Techart TZM-02 — autofocus improvement firmware

**Primary deliverable: a demonstrably better, installable TZM-02 autofocus firmware derived from the working official v1.3.0.** Reverse engineering, Nikon firmware comparison, emulation and documentation are tools to achieve that deliverable, not substitutes for it.

## Development priorities and release criteria

1. **Optical autofocus accuracy first.** Increase repeatable sharp-focus acquisitions and reduce false green confirmations on Nikon Z6 II and Z9, particularly with shallow-depth-of-field vintage lenses. Encoder agreement alone is not optical focus; the Nikon body makes the optical decision. Preserve genuine camera focus confirmation and the beep when enabled.
2. **Reliable low-light search recovery.** Prevent the carrier remaining at full extension after failed acquisition; ensure subsequent legitimate camera requests can resume/reverse movement without power-cycling. Do not autonomously move the lens or send unsolicited packets without verified protocol semantics. Bound failed movement and avoid prolonged endpoint loading.
3. **Smooth, precise positioning.** Use fresh, valid feedback; distinguish movement arrival from timeout or invalid feedback; investigate settling, overshoot, repeatability and stale controller state. Optimize speed only after accuracy and reliability, and preserve factory peak motor torque, PWM driver, PID coefficients and mechanical safety limits unless separately justified by measurements.
4. **No compatibility regressions.** Preserve AF-S/AF-C, focus confirmation, eye/subject detection when supported by the camera, lens profile and aperture selection, EXIF, IBIS, standby and power behavior, Nikon packet format/timing, bootloader and per-unit calibration. Avoid the v6.7 regression (green indication without actual focus or normal beep).

### Reference firmware and engineering approach

Use the original Techart TZM-02 v1.3.0 (SHA-256 `b00b8d76568493fa68aefe68cb82527e416f9b34f7608dc98ae447c777be3b7e`) as the baseline, not previous experimental images. Analyze the locally supplied Nikon Z6 II v1.70, Z9 v5.33, Z8 v3.12, FTZ v1.10 and native NIKKOR Z 50mm f/1.4 v1.01 images as protocol references. Identify body-side lens-command and drive-feedback state transitions, and compare adapter/native-lens handling of accepted, pending, completed and failed movement where evidence supports those meanings. Nikon hardware is different: do not copy motor coefficients or infer shared command semantics merely from identical product identities or service names.

Keep hypotheses independent and evaluate both intended effects and adverse effects (including repeated commands, stale samples, direction reversals, timeouts, sleep/wake, interrupt timing and invalid feedback). Compare exact machine instructions against stock with reproducible tests; document the limits of mocked peripherals and synthetic trajectories. The [AF feedback audit branch](https://github.com/meitelis/tzm02-analysis/tree/af-feedback-audit-20261127) contains an independent candidate and regression framework. Older experiments are evidence, not approved releases.

### Definition of done

An offline image, decoded firmware or passing emulator suite is not sufficient. A release must have a pinned build, reproducible source and tests, explicit guarded installer and verified rollback to stock with factory calibration preserved. Compare the candidate and stock on the same body, lens, aperture, distance, target and lighting in AF-S and AF-C. Record sharp-focus acquisition rate (from actual images), false-confirmation rate, failed-search recovery without power cycling, acquisition time and adverse behavior. Use repeated trials and report each body's results separately. Proposed release gate: improved accuracy and recovery versus stock, no observed material regression in normal focus/compatibility, and a working stock restore path. Physical validation is required before describing a candidate as proven better; do not claim tests were run without actual logs.

This project investigates false autofocus confirmation on the Nikon Z6 II and Z9 with the Techart TZM-02 adapter. It uses firmware v1.3.0 as the baseline and compares it with v1.1.0 and v1.2.0. The analyzer verifies the six local inputs, opens them only for reading and writes its results to a separate directory.

**Start with [Findings](FINDINGS.md)** for the motor, feedback, Nikon communications and version evidence. [Validation and recovery](VALIDATION.md) describes how to test the false-confirmation hypotheses on the Z6 II and Z9. [SHA256SUMS](SHA256SUMS) identifies all six original files, including the release notes.

The [candidate movement controller](candidate/README.md) implements and tests a proposed replacement for the stock arrival decision. It runs independently of the vendor image.

## Reproduce on Windows

From the directory containing this README, use a Python 3.12 environment. The run delivered here used CPython 3.12.14 and Capstone 5.0.6. Installing the disassembler once requires access to the package index. Analysis then runs offline.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$sourceDir = Join-Path $env:USERPROFILE 'Desktop\tzm02-firmware\original'
.\.venv\Scripts\python.exe analyze.py "$sourceDir" .\report-check
```

For a fresh checkout, use `.\evidence` in place of `.\report-check` to populate the links below. The last argument must be a fresh directory name with an existing parent outside the originals. Re-runs with a new name produce the same bytes. A missing file or changed input hash stops analysis before publication of the report. The manifest pins these user-supplied specimens. Vendor authentication would require a separately trusted digest or signature.

## Evidence files

| Output | How to use it |
|---|---|
| [Summary](evidence/summary.json) | Sizes, SHA-256, translated-address boundaries, initial registers, active vector slots, bounded trailer tests and original Chinese release notes. |
| [v1.3 instruction listing](evidence/1.3.0-code.csv) | Filter `entry` for a routine from the findings, or search `va` for an instruction. Every row includes its bytes. Each older build has the corresponding listing. |
| [v1.3 literal references](evidence/1.3.0-literals.csv) | Resolve PC-relative loads to their pool addresses and values. Thumb function pointers are odd. The instruction address is that pointer minus one. |
| [v1.3 unresolved transfers](evidence/1.3.0-unresolved.csv) | Indirect calls and control-flow gaps for manual follow-up. |
| [Function comparison](evidence/1.2.0-to-1.3.0-functions.csv) | Unique instruction-byte or normalized matches, two reviewed changed routines, and unpaired entries on either side. |
| [Runtime data comparison](evidence/initialized-data-diff.csv) | Changed v1.2/v1.3 bytes matched by SRAM address, with both source flash addresses. |

The analyzer is intentionally specific to the three pinned builds. It follows vector entries, direct calls, simple literal-loaded indirect callees and immediate branches. Additional seeds are aligned in-image pointers to common entry patterns and two reviewed callbacks. It bounds decoding before the reset-copied data. Some code and constant pools are interleaved. Indirect calls, tail branches, tables and shared blocks limit function recovery. The listing is a set of candidate routines, with its seed provenance on each row. Normalization masks literal displacements and direct callees, and expresses branch destinations as local instruction indexes. Check literal values and called functions before inferring equal behavior.

## Tracked files

The repository contains the analyzer, pinned dependency, specimen hashes, findings and validation protocol. The `.gitignore` uses an allowlist for these files. Firmware images, vendor utilities, generated listings, captures and device-specific data stay local.
