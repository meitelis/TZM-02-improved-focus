# Techart TZM-02 Improved Focus

Custom firmware for the Techart TZM-02 Nikon Z autofocus adapter, based on factory v1.3.0.

**Early Arrival** improves motor positioning by refreshing encoder feedback, clearing stale controller output after timeouts and stopping the motor as soon as the requested position is reached. On-camera testing indicates substantially better focus stability and less hunting. Factory motor power, maximum speed and Nikon packet format remain unchanged. Low-light search can still end at maximum extension.

## Installation (Windows)

### Requirements

- Techart TZM-02 and its USB firmware-update dock.
- Python 3, Git and PyUSB with the working libusb-win32 backend (USB device `0483:5710`).
- Original factory v1.3.0 firmware and the verified backup of **your own adapter**.

This experimental installer is qualified against the pinned factory image and backup. It refuses unknown firmware or mismatched protected flash. Do not substitute another adapter's calibration.

### 1. Download

```powershell
git clone https://github.com/meitelis/TZM-02-improved-focus.git
cd TZM-02-improved-focus
py -m pip install pyusb==1.3.1
```

For an existing checkout, fetch `main` and check out the latest commit.

### 2. Prepare the backup

By default the installer expects:

```text
specimens/
  TZM-02-VER-1-3-0.bin
  TZM02-backup-20261126-165713/
    application.bin
    boot-config.bin
    calibration.bin
    flash-prefix.bin
```

Keep these files private and unchanged. Custom locations are supported with `--backup PATH --stock PATH`. The verified original specimens are available in the private [backup archive](https://github.com/meitelis/TZM-02-improved-focus/tree/f772d3812546a2c393fb59fd37dacc0cc0597fa9/specimens).

### 3. Install

Disconnect the adapter from the camera and use the USB dock.

```powershell
py install.py --install
```

Follow the disconnect/reconnect prompts. Confirm with `INSTALL EARLY ARRIVAL`. Leave USB connected during programming, then follow the cold-reconnect prompt for full readback verification. Use the adapter only after `PASS full readback`.

Running `py install.py` without arguments checks the connected adapter without programming. If already on Early Arrival, installation makes no changes. If a check fails or programming is interrupted, stop; do not retry packets or mount the adapter on a camera.

## Restore factory firmware

```powershell
py install.py --restore-stock
```

Confirm with `RESTORE STOCK` and complete the same full readback verification. `--restore-v2` restores Stock Plus V2 instead of factory firmware.

## Feedback Guard — experimental

This branch adds invalid-feedback protection and a no-progress duplicate-request timeout guard. For controlled hardware testing, use `py install.py --install-guard` and confirm `INSTALL FEEDBACK GUARD`. Roll back from this branch with `py install.py --restore-early-arrival` and confirm `INSTALL EARLY ARRIVAL`. The same backup and full readback requirements apply. [Details](docs/feedback-guard.md).

## Development

[Adaptive AF source-build notes](docs/adaptive-af.md). The default `--install` still installs Early Arrival.

[Technical notes](docs/engineering.md) · [Firmware builder](firmware.py) · [Tests](tests/test_firmware.py) · [CI](https://github.com/meitelis/TZM-02-improved-focus/actions)

The current image is tested against the original qualified Early Arrival build byte for byte. Optical performance and low-light recovery require continued physical testing.
