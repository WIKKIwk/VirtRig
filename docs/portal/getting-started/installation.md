---
description: "Install VirtRig v0.6.0 stable or v0.7.0-rc.4 pre-release (including optional virtrig[printing] and virtrig[printing-ipp] extras) from PyPI, Docker, or local uv."
---
# Installation & Release Channels

VirtRig requires **Python 3.11+** (verified on Python `3.11`, `3.12`, and `3.13` across Ubuntu Linux, macOS, and Windows) and installs only **3 direct runtime dependencies**: `pydantic`, `PyYAML`, and `pymodbus`.

---

## Choosing a Version Channel

| Channel | Install Command | Included Capabilities | Recommended For |
| :--- | :--- | :--- | :--- |
| **Stable (`v0.6.0`, Latest)** | `pip install virtrig` | All transports (`tcp`, `pty`, `serial`, Linux `socketcan`), protocols (`generic_tcp`, `modbus_tcp`, `modbus_rtu`, `mt_sics`, `replay`), `virtrig hardware list\|doctor\|show` (35-provider schema `2.0` catalog), strict CLI/runtime/SDK validation, fault injection, JSONL recording/redaction, `tshark` importer, `pytest11` plugin | All production CI suites and local hardware testing (no `--pre` flag required) |
| **Pre-Release (`v0.7.0-rc.4`)** | `pip install --pre "virtrig==0.7.0rc4"`<br>`pip install --pre "virtrig[printing]==0.7.0rc4"`<br>`pip install --pre "virtrig[printing-ipp]==0.7.0rc4"` | Everything in `v0.6.0` plus the optional **Virtual Printing Lab** (`zpl_printer`, `escpos_printer`, `tspl_printer`, `virtrig printing thermal\|render`, `58x40`/`70x100`/`2x1in`/`4x6in` presets, `^GD`/`^GE`/`^FW`, `ESC *`, off-loop worker rendering, fidelity fixes `FID-1`–`FID-6`, Print Job Inspector, `zxing-cpp` barcode verification), **Driverless Virtual IPP Printing** (`VirtualIppPrinter`, `virtrig printing doctor\|ipp`, Linux/macOS CUPS L2, PDFium/PWG Raster), `virtrig init modbus_rtu`, `candump` CAN/CAN FD importer, and transactional lifecycle hardening | Developers evaluating thermal label/receipt (ZPL II, ESC/POS, TSPL/TSPL2), native OS CUPS, driverless IPP printing, and `candump` CAN replay ahead of `v0.7.0` final |
| **Previous Stable (`v0.5.0`)** | `pip install "virtrig==0.5.0"` | `tcp`, `pty`, `generic_tcp`, `modbus_tcp`, `modbus_rtu`, `mt_sics`, `replay`, fault injection, recording/redaction, `pytest11` (pre-Hardware Hub / pre-`serial` / pre-`socketcan`) | Pinned legacy environments before upgrading to `v0.6.0` |
| **Development (`main`)** | `pip install "git+https://github.com/WIKKIwk/VirtRig.git"` | Latest merged commits on `main` ahead of the next release tag | Contributors testing upcoming changes |

!!! note "Superseded Pre-Releases"
    `v0.6.0-rc.1` (`virtrig==0.6.0rc1`) has been superseded by stable **`v0.6.0`**. Run `pip install --upgrade virtrig` (without `--pre`) and verify with `virtrig --version` (`virtrig 0.6.0`).

---

## Local Development Checkout (Contributors)

=== "`uv` (recommended)"

    ```bash
    git clone https://github.com/WIKKIwk/VirtRig.git
    cd VirtRig
    uv sync --dev
    ```

=== "Standard `pip` (`>= 25.1`)"

    ```bash
    git clone https://github.com/WIKKIwk/VirtRig.git
    cd VirtRig
    python3.12 -m venv .venv
    source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -e . --group dev
    ```

=== "Documentation Portal Preview (`docs` group)"

    ```bash
    uv sync --dev --group docs
    uv run python scripts/generate_hardware_hub.py
    uv run zensical serve
    ```

---

## Docker Container (Non-Root `python:3.12-slim`)

```bash
docker build -t virtrig:local .
docker run --rm -p 9100:9100 virtrig:local run examples/profiles/generic_tcp.yaml
```

*(Verified in GitHub Actions `Docker Build & Container Smoke Test`.)*

---

## Upgrading from `v0.5.0` or `v0.6.0-rc.1` to `v0.6.0`

`v0.6.0` is **100% backward compatible** with `v0.5.0` and `v0.6.0-rc.1` YAML profiles and Python SDK APIs:

```bash
pip install --upgrade virtrig
virtrig --version          # virtrig 0.6.0
virtrig hardware doctor
```
