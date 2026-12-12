---
description: "VirtRig release history and verified PyPI / GitHub Releases: current stable v0.6.0, pre-release v0.7.0-rc.2 (Native OS Printing & Fidelity), v0.7.0-rc.1, v0.5.0, and SHA-256 audits."
---
# Release Notes & Version History

VirtRig follows [Semantic Versioning](https://semver.org/) and publishes verified wheels and sdists to PyPI via **OIDC Trusted Publishing** with matching GitHub Release `SHA256SUMS.txt` checksums.

---

## Current Published Releases

### `v0.7.0-rc.2` (Current Public Pre-Release Candidate — `2026-12-12`)
- **Install:** `pip install --pre "virtrig[printing]==0.7.0rc2"` or `pip install --pre "virtrig[printing-ipp]==0.7.0rc2"` *(supersedes `v0.7.0-rc.1`; preserves `v0.6.0` as default stable)*
- **Links:** [PyPI `0.7.0rc2`](https://pypi.org/project/virtrig/0.7.0rc2/) · [GitHub Pre-Release](https://github.com/WIKKIwk/VirtRig/releases/tag/v0.7.0-rc.2) · [Release Notes](https://github.com/WIKKIwk/VirtRig/blob/main/docs/releases/v0.7.0-rc.2.md) · [Fidelity Report](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/PRINT_RENDERING_FIDELITY_REPORT.md) · [OS Printing Report](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/OS_PRINTING_COMPATIBILITY_REPORT.md)
- **Highlights:**
  - **Native OS Printer Integration:** Linux CUPS L2 + opt-in Avahi L3, macOS CUPS L2 (exact floating-point PPD media dimensions), `CupsQueueManager`, dual opt-in mDNS safety gate, and `virtrig printing doctor|ipp`.
  - **Measured Rendering Fidelity (`FID-1`–`FID-6` & `DX-3`):** Exact `dpmm` PDF/PNG resolution (`0.0000 mm` `/MediaBox` error), ZPL white-erase `^GB`/`^GC`, `0`-dot ZPL 1D barcode `^FO`/`^FT` placement, pixel-accurate `^FB` wrapping, `^A` horizontal font-width scaling, ESC/POS barcode/QR/bitmap clipping diagnostics, and `orientation` on `media_preset`.
  - **Upgraded Read-Only Loopback Print Job Inspector:** Multi-printer filter, zoom (`Fit`/`50%`–`200%`), multi-page pagination, physical geometry header, PNG/PDF/SVG/JSON export endpoints, and bounded `4 KiB` inline ZPL/hex preview.

### `v0.7.0-rc.1` (Superseded Pre-Release Candidate — `2026-12-11`)
- **Install:** `pip install --pre "virtrig[printing]==0.7.0rc1"` or `pip install --pre "virtrig[printing-ipp]==0.7.0rc1"` *(preserves `v0.6.0` as default stable)*
- **Links:** [PyPI `0.7.0rc1`](https://pypi.org/project/virtrig/0.7.0rc1/) · [GitHub Pre-Release](https://github.com/WIKKIwk/VirtRig/releases/tag/v0.7.0-rc.1) · [Release Notes](https://github.com/WIKKIwk/VirtRig/blob/main/docs/releases/v0.7.0-rc.1.md) · [Reliability Report](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/PRINTING_RELIABILITY_REPORT.md) · [Security Audit](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/PRINTING_SECURITY_AUDIT.md)
- **Highlights:**
  - Optional **Virtual Printing Lab** (`virtrig[printing]`): stateful `zpl_printer` (ZPL II subset) and `escpos_printer` (Epson ESC/POS subset) with exact millimeter media rendering (`30×20` through `A4`/`A5`/`Letter`/`Legal`/custom), independent `zxing-cpp` decoding across 6 barcode symbologies, bounded FIFO `PrintJobStore`, `PrintAssertions`, and read-only loopback `PrintJobInspectorServer` (IPv4 & IPv6).
  - Optional **Driverless Virtual Network Printing** (`virtrig[printing-ipp]`): `VirtualIppPrinter` wrapping upstream Apache-2.0 CUPS `ippeveprinter` (`-n localhost`, `-r off`, `--no-web-forms`) + process-isolated `pypdfium2` PDF & PWG Raster document renderer.
  - Zero new mandatory core runtime dependencies; 100% backward compatible with `v0.6.0` (verified against unmodified Node-RED `5.0.10`, Home Assistant Core `2026.12.1`, and FUXA `v1.3.6-3098`).

### `v0.6.0` (Current Stable Release — `2026-12-08`)
- **Install:** `pip install virtrig` *(no `--pre` required)*
- **Links:** [PyPI `0.6.0`](https://pypi.org/project/virtrig/0.6.0/) · [GitHub Release (`Latest`)](https://github.com/WIKKIwk/VirtRig/releases/tag/v0.6.0) · [Release Notes](https://github.com/WIKKIwk/VirtRig/blob/main/docs/releases/v0.6.0.md) · [Verification Audit](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/RELEASE_VERIFICATION_V0_6_0.md)
- **Highlights:**
  - Bundled 35-provider Hardware Catalog (`schema 2.0`) and 6-state `virtrig hardware list|doctor|show` CLI/SDK (`zero` new runtime dependencies).
  - Stdlib `SerialPortTransport` (`transport.type: serial`) with hardened 64-bit Win32 `CreateFileW` prototypes and `CancelIoEx` teardown.
  - Stdlib Linux `SocketCanTransport` (`transport.type: socketcan`), verified live on `vcan0` against `can-utils` and `python-can 4.6.1`.
  - 7-language transparent POSIX serial interoperability and 3 verified practical tutorials.
  - Strict transport option validation parity across CLI (`validate`, `run`, `scenario`), runtime, and Python SDK (`SimulationEngine`), building on [@Tarun160706](https://github.com/Tarun160706)'s CLI diagnostics & 17 regression tests ([PR #22](https://github.com/WIKKIwk/VirtRig/pull/22), closing [Issue #12](https://github.com/WIKKIwk/VirtRig/issues/12)).
  - Modbus V1.1b3 quantity & bit-packing boundary tests contributed by [@qorud02](https://github.com/qorud02) ([PR #9](https://github.com/WIKKIwk/VirtRig/pull/9), closing [Issue #1](https://github.com/WIKKIwk/VirtRig/issues/1)).
  - Live VirtRig Hardware Hub & Documentation Portal published at <https://wikkiwk.github.io/VirtRig/>.

### `v0.5.0` (Previous Stable Release — `2026-12-07`)
- **Install:** `pip install "virtrig==0.5.0"`
- **Links:** [PyPI `0.5.0`](https://pypi.org/project/virtrig/0.5.0/) · [GitHub Release](https://github.com/WIKKIwk/VirtRig/releases/tag/v0.5.0) · [Release Notes](https://github.com/WIKKIwk/VirtRig/blob/main/docs/releases/v0.5.0.md) · [Verification Audit](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/RELEASE_VERIFICATION_V0_5_0.md)
- **Highlights:**
  - First stable non-prerelease version: `tcp` & `pty` transports, `generic_tcp`, `modbus_tcp`, `modbus_rtu`, `mt_sics`, `replay`, strict config validation (`extra="forbid"`), JSONL recording/redaction, `tshark` importer, `pytest11` plugin, and 60-minute cross-platform reliability verification.
  - MT-SICS formatting edge-case tests contributed by [@suirindo](https://github.com/suirindo) ([PR #8](https://github.com/WIKKIwk/VirtRig/pull/8), closing [Issue #2](https://github.com/WIKKIwk/VirtRig/issues/2)).

### Superseded Pre-Release Candidates
- **`v0.6.0-rc.1`** (`2026-12-07`, superseded by stable `v0.6.0`) — [GitHub Pre-Release](https://github.com/WIKKIwk/VirtRig/releases/tag/v0.6.0-rc.1) · [Verification Audit](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/RELEASE_VERIFICATION_V0_6_0_RC1.md)

Full history: [`CHANGELOG.md`](https://github.com/WIKKIwk/VirtRig/blob/main/CHANGELOG.md).
