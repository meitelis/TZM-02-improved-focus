# Techart TZM-02 firmware analysis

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
