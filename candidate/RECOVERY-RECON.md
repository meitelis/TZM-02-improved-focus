# Recovery reconnaissance (static; not hardware verified)

The original 2020 Techart Windows updater (PE SHA-256 3d56ec2932fa64eb43487787b44b51894025206b82d6df3d3eec1a490142e2fd) was inspected by parsing PE/CLI metadata and IL without running it.

- MethodDef 17, ReadFirmwareFromAdapter, RVA 0x2e14: rejects a requested address greater than 0x08014000, creates a 64-byte payload, copies spy_tab at offset 0, little-endian address at offset 6, advances FirmwareAddress by 64, calls WriteUSBHID. MethodDef 5 initializes spy_tab from FieldRVA 0x125af0, bytes 95 27 68 18 03 03.
- MethodDef 100, WriteUSBHID, RVA 0x6a38: prepends HID report ID 0, then copies the 64-byte payload into the output report.
- MethodDef 90, ReadCompleted, RVA 0x66b0: removes the first byte of the Windows input report before delivering data.
- MethodDef 10 (IL offset 0x1ed), invokes ReadFirmwareFromAdapter with 0x08005000. MethodDef 21, RVA 0x3354, copies returned payload into FirmwareBin and repeats. At the end it calls PutItemToConfigCache, copies a configuration block into the firmware buffer, then calls WriteDataToAdapter (IL 0x00c8). **Do not use this updater's built-in readback path as a read-only backup method.**
- The EA9 project independently reports a working application-independent USB bootloader and readback. This is encouraging but not proof of TZM-02 equivalence: https://github.com/weiziqian/E-mount-impl-on-Techart-EA9.

## Tool and current gate

readback_probe.py defaults to USB HID enumeration of exactly VID/PID 0483:5710 without opening a device or sending reports. The separate, explicit probe operation uses only the old read request and must match three stock v1.3.0 blocks twice. A mismatch or short report aborts. The optional backup reads the region 0x0000–0xA040 twice after a successful probe; it covers the known application and flash data at 0x4100, not every possible flash region. No erase or program command is implemented. The read opcode and virtual-address translation are still unverified on this model, especially below the application boundary.

Mock tests passed for both supported report representations, exact request bytes, known-stock mismatch abort, repeated backup, bad offsets and short responses. No physical adapter was connected. Do not send any request until the device identity and next step are explicitly approved. The old updater's read operation cannot be assumed safe on TZM-02 from static analysis alone. A successful backup would also not prove independent recovery or safe writing.

Windows enumeration only (with the hidapi Python package installed):
```powershell
python -m pip install hidapi
python candidate/readback_probe.py
```

Offline tests:
```powershell
python candidate/test_readback_probe.py "$env:USERPROFILE\Desktop\tzm02-firmware\original\TZM-02-VER-1-3-0.bin"
```
