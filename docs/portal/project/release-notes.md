---
description: "VirtRig release history and verified PyPI / GitHub Releases: current stable v0.6.0, pre-release v0.7.0-rc.4 (TSPL/TSPL2, modbus_rtu init, unified printing CLI, independent printing interop), v0.7.0-rc.3, v0.7.0-rc.2, v0.7.0-rc.1, v0.5.0, and SHA-256 audits."
---
# Release Notes & Version History

VirtRig follows [Semantic Versioning](https://semver.org/) and publishes verified wheels and sdists to PyPI via **OIDC Trusted Publishing** with matching GitHub Release `SHA256SUMS.txt` checksums.

---

## Current Published Releases

### `v0.7.0-rc.4` (Current Public Pre-Release Candidate — `2026-12-21`)
- **Install:** `pip install --pre "virtrig[printing]==0.7.0rc4"` or `pip install --pre "virtrig[printing-ipp]==0.7.0rc4"` *(supersedes `v0.7.0-rc.3`; preserves `v0.6.0` as default stable)*
- **Links:** [PyPI `0.7.0rc4`](https://pypi.org/project/virtrig/0.7.0rc4/) · [GitHub Pre-Release](https://github.com/WIKKIwk/VirtRig/releases/tag/v0.7.0-rc.4) · [Release Notes](https://github.com/WIKKIwk/VirtRig/blob/main/docs/releases/v0.7.0-rc.4.md) · [Verification Audit](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/RELEASE_VERIFICATION_V0_7_0_RC4.md) · [Printing Interop Report](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/PRINTING_INTEROPERABILITY_REPORT.md)
- **Highlights:**
  - **Community Contributions:** TSC TSPL/TSPL2 virtual label printer (`tspl_printer`, `PillowTsplBackend`) by [@flaviomartil](https://github.com/flaviomartil) ([#35](https://github.com/WIKKIwk/VirtRig/pull/35)); `virtrig init modbus_rtu` loopback starter profile with `CDAB` `float32` by [@Abolfazlrwm](https://github.com/Abolfazlrwm) ([#36](https://github.com/WIKKIwk/VirtRig/pull/36)).
  - **Unified Thermal Printing CLI:** `virtrig printing thermal` and `virtrig printing render` supporting `--protocol zpl|escpos|tspl`, physical media presets/custom mm, DPI/`dpmm`, PNG/PDF/SVG export, `--decode-barcodes`, `--max-job-bytes`, and optional read-only `--inspector`.
  - **Independent Printing Interoperability & Hardening:** Live loopback TCP verification against unmodified MIT-licensed `simple-zpl2==0.3.0`, `python-escpos==3.1`, and Rust `tspl2==0.3.0`; cross-OS font-free golden PNG visual regression (`max_mae=0.0`); explicit `MALFORMED_GF` diagnostics for malformed/truncated ZPL `^GF` bitmaps; `5/5` third-party application compatibility suites green.

### `v0.7.0-rc.3` (Superseded Pre-Release Candidate — `2026-12-15`)
- **Install:** `pip install --pre "virtrig[printing]==0.7.0rc3"` or `pip install --pre "virtrig[printing-ipp]==0.7.0rc3"` *(supersedes `v0.7.0-rc.2`; preserves `v0.6.0` as default stable)*
- **Links:** [PyPI `0.7.0rc3`](https://pypi.org/project/virtrig/0.7.0rc3/) · [GitHub Pre-Release](https://github.com/WIKKIwk/VirtRig/releases/tag/v0.7.0-rc.3) · [Release Notes](https://github.com/WIKKIwk/VirtRig/blob/main/docs/releases/v0.7.0-rc.3.md) · [Verification Audit](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/RELEASE_VERIFICATION_V0_7_0_RC3.md) · [Lifecycle Report](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/SIMULATION_LIFECYCLE_RELIABILITY_REPORT.md) · [Supply-Chain Audit](https://github.com/WIKKIwk/VirtRig/blob/main/docs/audits/SUPPLY_CHAIN_AUDIT.md)
- **Highlights:**
  - **Community Contributions:** Zero-dependency `candump` Classical CAN & CAN FD log importer by [@exitliqllm](https://github.com/exitliqllm) ([#26](https://github.com/WIKKIwk/VirtRig/pull/26)); 4 new media presets (`58x40`, `70x100`, `2x1in`, `4x6in`), ZPL II `^GD`/`^GE`/`^FW`, and ESC/POS `ESC *` bit-image coverage by [@flaviomartil](https://github.com/flaviomartil) ([#33](https://github.com/WIKKIwk/VirtRig/pull/33)).
  - **Lifecycle, Off-Loop Rendering & Supply Chain:** Transactional startup/teardown ownership (`lifecycle.py`), off-loop ZPL/ESC-POS worker-thread rendering (`asyncio.to_thread`), tighter preflight allocation bounds, `uv sync --locked`, SHA-pinned Actions, and full 39-package OSV & license audits (`0` advisories).
  - **5 Unmodified Third-Party Applications Verified:** Added SHA-256-verified **InfluxData Telegraf `v1.41.0`** (`inputs.modbus`) and **Prometheus Modbus Exporter `v0.5.0`** (`RichiH/modbus_exporter`) suites alongside Node-RED `5.0.10`, Home Assistant Core `2026.12.1`, and FUXA `v1.3.6-3098`.

### `v0.7.0-rc.2` (Superseded Pre-Release Candidate — `2026-12-12`)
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
