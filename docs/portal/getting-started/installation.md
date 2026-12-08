# Installation & Release Channels

VirtRig requires **Python 3.11+** (verified on Python `3.11`, `3.12`, and `3.13` across Ubuntu Linux, macOS, and Windows) and installs only **3 direct runtime dependencies**: `pydantic`, `PyYAML`, and `pymodbus`.

---

## Choosing a Version Channel

| Channel | Install Command | Included Capabilities | Recommended For |
| :--- | :--- | :--- | :--- |
| **Stable (`v0.5.0`)** | `pip install virtrig` | `tcp`, `pty`, `generic_tcp`, `modbus_tcp`, `modbus_rtu`, `mt_sics`, `replay`, fault injection, JSONL recording/redaction, `tshark` importer, `pytest11` plugin | Production CI suites needing stable TCP and POSIX PTY simulation |
| **Pre-Release (`v0.6.0-rc.1`)** | `pip install --pre "virtrig==0.6.0rc1"` | Everything in `v0.5.0` **plus** `virtrig hardware list|doctor|show` (35-provider schema `2.0` catalog), `transport.type: serial`, Linux `transport.type: socketcan`, hardened Win32 serial prototypes & `CancelIoEx` | Teams testing external serial port attachment, Linux `vcan0`, or host hardware capability diagnostics |
| **Development (`main`)** | `pip install "git+https://github.com/WIKKIwk/VirtRig.git"` | Latest merged commits and contributor fixes (e.g., PR #22 CLI validation diagnostics) | Contributors and early testing before the next tag |

!!! warning "Avoid Version Mismatch Confusion"
    Commands tagged **`v0.6.0-rc.1+`** in this portal (`virtrig hardware ...`, `transport.type: serial`, `transport.type: socketcan`) do **not** exist in stable `v0.5.0`. Verify your active version with `virtrig --version`.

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

## Upgrading from `v0.5.0` to `v0.6.0-rc.1`

`v0.6.0-rc.1` is **100% backward compatible** with `v0.5.0` YAML profiles and Python SDK APIs:

```bash
pip install --upgrade --pre "virtrig==0.6.0rc1"
virtrig --version          # virtrig 0.6.0rc1
virtrig hardware doctor
```
