# TZM-02 firmware findings

## False autofocus confirmation

The strongest lead is the treatment of a stopped move. In v1.3.0, a directional target crossing and a software counter limit both reach the same output-disable routine, which sets the same completion-like latch. The crossing test reads position and direction. It does not test measured velocity or require multiple samples within a tolerance. A camera-facing transfer also carries a scaled position sample. Establishing which information the Z6 II and Z9 actually use for their green focus indication requires synchronized optical and communications observations.

All addresses below are v1.3.0 processor addresses unless labeled as file offsets. Subtract `0x5000` to locate bytes in a binary. The mnemonic listings and resolved literal loads are in [the evidence directory](evidence/). Routine names in this report describe observed behavior.

### Trace from command to motion

| Stage | Instruction evidence | Interpretation |
|---|---|---|
| Command | `0x55E4` dispatches on byte 2 of the buffer at `0x20000988`. In one mode, `0x5476–0x54A0` assembles bytes 5 and 6 as a signed little-endian value, clamps it, and calls `0x8A48`. | A command path can supply a bounded movement target. The physical units and complete command dictionary are open. |
| Target | `0x8A50–0x8A8C` scales the argument by four, stores a 16-bit target at `0x2000075C`, enables drive, clears the latch at `0x2000076C`, and selects increasing, decreasing or equal direction relative to `0x20000754`. | Identifies target, position and direction independently of the EA9. |
| Position feedback | `0x8930` calls `0x8D18(1)`. Its helper `0x8CB4` clocks 16 GPIO samples. The caller shifts the result right by two. `0x893C–0x8966` uses a reference and wrap logic, stores position at `0x20000754`, then stores position divided by four at `0x2000074E`. | Strong evidence for serial position sensing over GPIO. Sensor model, precision, sample age and the relation to physical lens travel need measurement. |
| Drive | `0x8C30` computes a signed sample delta. When enabled, it passes target minus position to `0x8998`, subtracts the measured delta and calls `0x8D60`. This uses present and previous errors and an accumulator. The sign of its result selects one of two pairs of output helpers. | Cascaded position/speed control with an incremental PID-like inner calculation. `0x8DC8` and `0x8DF0` update the four TCC0 compare channels at offsets `0x44–0x50`. The mapping from channels to physical motors is open. |
| Completion | `0x8A08` returns the prior nonzero latch, or evaluates current ≥ target for increasing travel and current ≤ target for decreasing travel. It returns 1 for other direction values, including equal. `0x5C9E–0x5CCA` stores the result, calls `0x8A94` on success, and also calls it on the active-move path when the counter equals 50. | Both paths can disable drive, clear active flags and set the latch to 1 at `0x8AE2`. The count is in serviced iterations. Its duration in milliseconds is unmeasured. |
| Position report | `0x5D7E–0x5D92` refreshes feedback, caches the completion result and copies the scaled position to bytes 2–3 of the buffer at `0x200002FC`. A separately flagged path at `0x5D5E–0x5D6C` submits that buffer with length 42 to `0x5F34`. | A concrete candidate for passive capture. The latch and position occupy different addresses. A wire field carrying the latch and the body's decision rule remain unverified. |

**Three discriminating observations.** A correct position followed by continued carrier motion would support a settling problem. A repeatable stop short of target after a consistent number of service cycles would support the counter-limit path. A reported excursion to zero while the carrier stays away from its origin would support a feedback discontinuity. In particular, `0x8952–0x895E` substitutes zero when an unsigned position exceeds 10,000. In the decreasing direction, a zero could satisfy the crossing test for a nonnegative target. The binaries establish the conditions, while the occurrence and frequency of each event are unknown.

The timer callback registered at `0x6064` maintains a modulo-2000 count. In `0x5148`, the code schedules motor service every 100 counts. When the communications flag permits, it schedules position refresh and message submission on different phases of a ten-count cycle. These are flags polled in the main loop, so event spacing alone cannot establish when the body received a fresh sample.

### Which position does a movement command select?

The same movement routine has two distinct behaviors. The choice depends on a stored byte at `0x20000831`. On the dispatch path comparing against `0x7E01` at `0x5912`, byte 4 of the incoming buffer selects the stored value and the next transfer length. Selector 2 stores 16, selector 6 stores 14, selector 3 stores 18, and the remaining case stores 4 (`0x5A58–0x5AAC`). These are internal protocol states. Their relationship to Nikon AF-S, AF-C or face detection is unknown.

| State when the movement routine runs | Target selection |
|---|---|
| 16 | Reads incoming bytes 5–6 as a signed position, constrains it to the configured range, then calls the target setter at `0x54A0`. |
| Other | Reads a separate 16-bit value at `0x20000AC2`, compares its distances from the two limits, and selects the farther limit. A tie selects the upper limit (`0x545A–0x5472`, `0x54A4–0x54A8`). This branch does not read bytes 5–6 as a target. |

The initialized limits are 32 and 1,632 in command units, from flash `0x9F46` and `0x9F44` respectively. With those values, a reference of 832 selects 1,632 on the second path, while 833 selects 32. This is an arithmetic example using the file defaults. Selecting an endpoint could be an intentional focus search. The binary establishes neither the runtime reference value nor that either body uses this path during a false confirmation.

The return path is distinguishable from the target setter. The 42-byte candidate message carries the feedback-derived position divided by four, not a copy of the target. A passive trace of a naturally failing acquisition could distinguish an endpoint search, a correctly commanded move that stopped short, and a position report inconsistent with actual travel. A face-box indication or final image alone cannot identify the protocol branch.

### Can the Nikon distinguish arrival from an early stop?

**The internal stop flag loses that distinction.** The crossing check returns 1 on arrival. On a move still short of its target, it can return 0 at `0x5CA0`; the counter comparison at `0x5CB6` can nevertheless lead to the same output-disable routine. In both cases `0x8AE2` stores 1 at `0x2000076C`. At the next check, `0x8A0C–0x8A10` reads that byte and returns it immediately when nonzero. Subsequent checks can therefore report completion even if the sampled position is still short. A new target clears the byte at `0x8A64`.

**The traced 42-byte position report carries a different value.** The completion-result store at `0x5D8A` goes to `0x20000748 + 0x24 = 0x2000076C`, the same internal flag. The following store at `0x5D92` copies the scaled feedback position to `0x200002FE`, bytes 2–3 of the outgoing buffer. Its on-disk template at file offset `0x4B00` starts with 0x55, has forty zero bytes and ends with 0xA9. The reviewed send routine updates byte 1 and the final checksum. If the mechanism stops short and the sensor accurately reports that position, the position field can still show the shortfall after the internal flag becomes 1.

A fixed-address scan of the recovered instructions found no direct copy of the internal flag or stop counter into this report. Indirect accesses, other replies and relative message timing remain open. The firmware proves that it can latch a short move as complete internally. It does not establish that the camera receives an “in focus” bit or turns its indicator green because of that latch.

## Image format and memory

The files are raw little-endian Arm Thumb application images. At file offset zero the exception table begins with an SRAM stack pointer followed by odd handler pointers. Clearing bit zero gives Thumb instruction addresses. The repeated v1.3 handler at `0x6106` branches to itself. The reset routine at `0x6108` copies initialized data, zeros BSS and writes `0x5000` to VTOR at `0xE000ED08`. The startup literals and loops independently establish the base and image boundary. The vendor bootloader is outside all three supplied ranges.

| Quantity | v1.1.0 and v1.2.0 | v1.3.0 |
|---|---:|---:|
| File size | 20,376 bytes | 20,500 bytes |
| Application range, end exclusive | 0x5000–0x9F98 | 0x5000–0xA014 |
| Reset instruction | 0x60DC | 0x6108 |
| Initialized data source, through end of image | 0x9788 | 0x9804 |
| Initialized SRAM, end exclusive | 0x20000000–0x20000810 | 0x20000000–0x20000810 |
| Zero-initialized SRAM, end exclusive | 0x20000810–0x20000E04 | 0x20000810–0x20000E24 |
| Initial stack pointer | 0x20002E08 | 0x20002E28 |

**CPU identification.** The core and peripheral map are strongly consistent with a Microchip/Atmel SAM D21-class Cortex-M0+. Independent matches include DMAC at `0x41004800`, PORT at `0x41004400`, SERCOM0/1 at `0x42000800/0x42000C00`, and TCC0 at `0x42002000`. Seven non-default device vectors coincide with the expected NVMCTRL, DMAC, SERCOM1, TCC0, TCC1, TC4 and TC5 slots. The image also contains Atmel-style HAL/HPL source paths. These narrow the family, but do not resolve package, flash capacity, exact part suffix or clock rate. [Microchip SAM D21/DA1 data sheet, register maps and IRQ assignments](https://ww1.microchip.com/downloads/aemDocuments/documents/MCU32/ProductDocuments/DataSheets/SAM-D21DA1-Family-Data-Sheet-DS40001882G.pdf)

## Nikon communications and message integrity

The images themselves distinguish two serial paths and a separate GPIO feedback path.

- **SERCOM0** is initialized by `0x6390` with descriptor `0x20000C64`. The callee at `0x6FB0` references the embedded source path `hal_spi_s_sync.c`, indicating SPI slave mode. `0x5DE4` and `0x5E24` bind DMA channels 1 and 0 to the peripheral's data register at offset `0x28`. Channel 1's callback `0x5DC0` sets the flag at `0x20000878`; `0x5CF8` consumes it before invoking the command dispatcher. `0x5E88` prepares the reply buffer and configures both DMA descriptors.
- **SERCOM1** is initialized by `0x6494` with descriptor `0x20000C18`. The driver at `0x6CFC` references `hal_spi_m_async.c`, indicating asynchronous SPI master operation. Its IRQ at `0x796C` calls `0x7924`, which masks interrupt flags against enabled events and dispatches callbacks. The 42-byte send at `0x5F34` uses I/O descriptor `0x20000C3C`. These driver calls support a second communications channel. Pin roles, on-wire timing and the meaning of body messages need passive verification.
- **Message checksum.** At `0x5E9E–0x5EB8`, the routine zeros the final byte and subtracts each preceding byte into it modulo 256. Every buffer produced by this loop sums to zero modulo 256. `0x5F38–0x5F58` first increments byte 1 and applies the same checksum before the other send. This gives a check for candidate frame boundaries in a future recording. It applies to these transmitted buffers.
- **Image integrity.** SHA-256 identifies the exact local inputs. All three final words are zero within 82 trailing zero bytes of initialized data. Neither the IEEE CRC-32 nor the sum of bytes modulo 2³² over the preceding bytes equals the final word. These results rule out those two simple trailer layouts. Device-side or updater-side validation, signatures, external metadata, and any other coverage rules remain undetermined. [Per-image values and SHA-256](evidence/summary.json)

The initialized data contains the strings `Mount Adapter FTZ` at `0x9A69` and `NIKON` at `0x9AA9`. These and the movement command/reply flow support the identification of the camera-facing interface. They do not reveal what model identity a body accepts or which packet causes its green indicator.

## Version history at instruction and data level

**v1.1.0 → v1.2.0.** Exactly two bytes changed, at file offsets `0x49BD` and `0x49D9`, both from `0x10` to `0x20`. Both are in reset-copied data, at SRAM addresses `0x20000235` and `0x20000251`. The entire image preceding initialized data is identical byte for byte, including the code and literal pools. The release note says a bug was corrected and stability improved, without naming a subsystem. A fix can operate through data alone.

**v1.2.0 → v1.3.0.** The file grew by 124 bytes before the initialized-data block. The same two SRAM fields now contain `0x30` at file offsets `0x4A39` and `0x4A55`. They are byte 5 in two reply buffers starting at `0x20000230` and `0x2000024C`. The dispatcher supplies those addresses with lengths 28 and 24 near `0x5AC6` and `0x5AB8`. The progression is consistent with an advertised version field. The Nikon interpretation is unknown.

| v1.2 entry | v1.3 entry | Comparison |
|---:|---:|---|
| 0x55E4 | 0x55E4 | Changed command dispatcher. On the 0x1301 comparison path, v1.2 calls the transfer helper with length 4. v1.3 checks input byte 5 against 6 at 0x5864. Equality selects a 14-byte reply from 0x200001FC at 0x5A34. Other values retain the 4-byte path. |
| 0x8794 | 0x8804 | Initialization now calls 0x6794 with argument 8 immediately before the GPIO write. The new call chain includes a decrement loop at 0x72B8. Its elapsed time and compatibility effect are open. |
| 0x88B4 / 0x898C | 0x8930 / 0x8A08 | Same decoded instruction bytes in the position conversion and directional crossing routines, respectively. |
| 0x5C48 / 0x8A18 | 0x5C74 / 0x8A94 | Same decoded instruction bytes in the service/limit path and output-disable routine. |
| 0x8BB4 / 0x8CE4 | 0x8C30 / 0x8D60 | Same decoded instruction bytes in the drive-control and incremental-controller routines. |
| 0x5E5C / 0x5F08 | 0x5E88 / 0x5F34 | Same decoded instruction bytes in both transfer helpers. |

The v1.3 note names incompatibility after **Z30 1.10, Z fc 1.40 and Z9 4.0**. It makes no claim about false focus or the Z6 II. The dispatcher change fits a compatibility change, but no supplied input identifies a specific body with that branch. v1.1 describes the new-generation Leica M to Nikon Z adapter. The original Chinese notes are decoded losslessly as GBK in the JSON.

The automated comparison recovered 198 candidate entries in v1.2 and 201 in v1.3. It uniquely paired 164 by decoded instruction bytes and one by normalized instructions. Two more changed routines were paired manually from their call sites and data flow. An instruction-byte match can still load a different literal, call a different routine or operate on changed data. Unpaired candidates include duplicate small IRQ wrappers and routines reached indirectly. [Function correspondence](evidence/1.2.0-to-1.3.0-functions.csv) · [SRAM-aligned data comparison](evidence/initialized-data-diff.csv)

## What transfers from the Sony LM-EA9 work

The EA9 project reports a SAM D21E17A, an application base of 0x5000, encoder feedback over SERCOM0, TCC0 drive and an E-mount communications channel on SERCOM1. Its approach of measuring commanded position, actual motion and settling separately applies here. The TZM shares evidence for the application base, TCC0 drive and a cascaded control loop. Its firmware instead shows GPIO-clocked feedback and SPI slave/master drivers on SERCOM0/1. Sony message IDs, encoder conversion factors, motor constants, bootloader behavior and recovery commands therefore require independent TZM evidence. [LM-EA9 implementation and hardware observations](https://github.com/weiziqian/E-mount-impl-on-Techart-EA9) · [Author's Sony autofocus message analysis](https://github.com/weiziqian/E-mount-protocol-RE/blob/main/docs/autofocus.md)

**Recovery-relevant finding.** Startup helper `0x8858` reads 44 bytes from flash address `0x4100` into SRAM at `0x20000748`. Helper `0x5C34` passes that same flash address and SRAM buffer to flash HAL routines. This block includes fields used in position processing. Its per-device contents and persistence rules are unknown. The three update files start at `0x5000`, so they cannot reconstruct that block. [Recovery and validation plan](VALIDATION.md)
