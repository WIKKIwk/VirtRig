# Project Status (`STATUS.md`)

> **Source of truth** for VirtRig (`virtrig`) implementation progress, published releases, cross-platform reliability benchmarks, interoperability evidence, and honest adoption metrics.
>
> **Last updated:** 2026-12-15

---

## 1. Current state

### Milestone 29 · `v0.7.0-rc.3` Publication, Contributor Requalification & Thermal Printing CLI

- **Published Public Pre-Release Candidate `v0.7.0-rc.3` (`virtrig==0.7.0rc3`):**
  - **PyPI Pre-Release:** <https://pypi.org/project/virtrig/0.7.0rc3/> | **GitHub Pre-Release:** <https://github.com/WIKKIwk/VirtRig/releases/tag/v0.7.0-rc.3> *(supersedes `v0.7.0-rc.2`; preserves `v0.6.0` as `Latest` stable; `v0.7.0` stable remains on HOLD)*
  - **Immutable Tag Commit:** `996af11c2b0069cc2aca65946fd364af8d5431fc` (Pre-tag CI [`#49544872234`](https://github.com/WIKKIwk/VirtRig/actions/runs/49544872234) `16/16`, Tag Build [`#49548183571`](https://github.com/WIKKIwk/VirtRig/actions/runs/49548183571) `1/1`, OIDC Publishing Run [`#49548182645`](https://github.com/WIKKIwk/VirtRig/actions/runs/49548182645) `2/2`, all `success`).
  - **Verified SHA-256 (`Local == OIDC == PyPI == GitHub == SHA256SUMS.txt`):**
    - `virtrig-0.7.0rc3-py3-none-any.whl` (`210,115 B`): `ba9f5a5c8adea95629b5c18eebfce9338659d66a25ce54f0499a55d3a3a409c0`
    - `virtrig-0.7.0rc3.tar.gz` (`1,196,571 B`): `a04477493b252b2be8dbec313230a7f14bf943acabe6aca40ffecce1ce545ce4`
  - **Post-Publish Acceptance (`5/5 PASS`, `--no-cache`):** Default `virtrig` -> `0.6.0`, clean core `0.7.0rc3`, clean `virtrig[printing,printing-ipp]==0.7.0rc3` (PR `#33` presets/`^GE`/`^GD` + `zxing-cpp` + ESC/POS + PDFium), upgrade `0.6.0 -> 0.7.0rc3`, upgrade `0.7.0rc2 -> 0.7.0rc3`.
- **External Contributor Requalification:**
  - [#35](https://github.com/WIKKIwk/VirtRig/pull/35) (`6261ed3` -> `ae3b390`, TSPL/TSPL2): All protocol, rendering, `BITMAP` polarity/`OVERWRITE`/`OR`/`XOR`, `QRCODE` manual mode, fragmentation, concurrency, and budget checks passed (`423 passed, 5 skipped`); contributor fixed the CI `mypy` `unused-ignore` on `tests/test_tspl_printer.py:870` in `ae3b390` (CI `#49549840598` verifying `16/16`).
  - [#34](https://github.com/WIKKIwk/VirtRig/pull/34) (`a3a743b`, BinaryKits.Zpl external harness): Verified Mypy fix, clean `src/virtrig/` isolation, and merge-conflict resolution; contributor converted PR to **Draft** ([`#7736335864`](https://github.com/WIKKIwk/VirtRig/pull/34#issuecomment-7736335864)) pending upstream `BinaryKits.Zpl` removal of vulnerable / Split-Licensed `SixLabors.ImageSharp 3.x` (**HOLD**).
  - [#25](https://github.com/WIKKIwk/VirtRig/pull/25) Draft and [#4](https://github.com/WIKKIwk/VirtRig/issues/4) (`@yousseffaouzi`) plus all 19 open community issues preserved untouched.
- **Continuous Development (post-`v0.7.0-rc.3` on `main`):**
  - Added `virtrig printing thermal` (zero-YAML loopback TCP ZPL II / ESC/POS virtual printer with optional read-only `PrintJobInspectorServer` and automatic page export) and `virtrig printing render` (offline bounded ZPL II / ESC/POS renderer with PNG/PDF/SVG export, `--decode-barcodes`, and `--json` summary), verified by `tests/test_printing_cli.py` (`9 passed`).

### Milestone 28 · Contributor integration, Prometheus exporter & `v0.7.0-rc.3` preparation

[Release verification report](docs/audits/RELEASE_VERIFICATION_V0_7_0_RC3.md)
(now published as tag `v0.7.0-rc.3` on `996af11`).

- **Merged External Contribution — PR [#33](https://github.com/WIKKIwk/VirtRig/pull/33) (`dfc0bdd`, closes [#30](https://github.com/WIKKIwk/VirtRig/issues/30)):** Integrated [@flaviomartil](https://github.com/flaviomartil)'s 4 media presets (`58x40`, `70x100`, `2x1in`, `4x6in`), ZPL II `^GD`/`^GE`/`^FW`, and ESC/POS `ESC *` bit-image coverage via merge commit preserving original contributor authorship.
- **External Contributor Reviews & Issue Closures:**
  - Submitted evidence-backed `REQUEST CHANGES` reviews on [#34](https://github.com/WIKKIwk/VirtRig/pull/34#pullrequestreview-6351279121) (Mypy error + `SixLabors.ImageSharp 3.1.12` NuGet/OSV CVEs & Split License 1.0 + core-package separation) and [#35](https://github.com/WIKKIwk/VirtRig/pull/35#pullrequestreview-6351279395) (TSC TSPL2 `BITMAP` 1-bit polarity & `OVERWRITE`/`OR`/`XOR` composition mode).
  - Preserved [#25](https://github.com/WIKKIwk/VirtRig/pull/25) as Draft and [#4](https://github.com/WIKKIwk/VirtRig/issues/4) assigned to `@yousseffaouzi`.
  - Closed [#27](https://github.com/WIKKIwk/VirtRig/issues/27) as completed after Telegraf `v1.41.0` passed 3/3 locally and on Linux CI ([`#49540192594`](https://github.com/WIKKIwk/VirtRig/actions/runs/49540192594)) alongside `16/16` CI ([`#49540127004`](https://github.com/WIKKIwk/VirtRig/actions/runs/49540127004)).
- **Real Prometheus Modbus Exporter `v0.5.0` Integration (`scripts/app_compat/prometheus_modbus/`, `examples/app_compat/prometheus_modbus/`):** Added a fifth SHA-256-verified unmodified third-party application compatibility suite (`RichiH/modbus_exporter v0.5.0`, Apache-2.0) covering `FC1`–`FC4`, all four `float32` endiannesses (`big`/`mixed`/`yolo`/`little`), `factor`, `specialValues`, multi-target `sub_target`, timeout/outage HTTP 500 + recovery, and 8 concurrent scrapes (`3/3 PASS` on `virtrig==0.6.0` and `PASS` on `0.7.0rc3`).
- **`v0.7.0-rc.3` Release Candidate Qualified:** Bumped package metadata to `0.7.0rc3` (`pyproject.toml`, `src/virtrig/__init__.py`, `uv.lock`, `CHANGELOG.md`, `docs/releases/v0.7.0-rc.3.md`), verified `385 passed, 5 skipped` full pytest, `5/5` clean install/upgrade paths (`0.6.0`/`0.7.0rc2 -> 0.7.0rc3`), `0` OSV CVEs, and `5/5` unmodified third-party app suites against `virtrig-0.7.0rc3-py3-none-any.whl`. **Stable `v0.6.0` remains published latest; `v0.7.0` stable remains on HOLD.**

### Milestone 27 · Handover, contributor qualification, Telegraf integration & `v0.7.0-rc.3` readiness

[Qualification report](docs/audits/M27_PRINTING_CONTRIBUTOR_AND_RELEASE_READINESS.md)
building on `8b9e51545035cc39d2df241c92fd6db7a5f1a88d`.

- **Real InfluxData Telegraf `v1.41.0` (`inputs.modbus`) Integration (`scripts/app_compat/telegraf/`, `examples/app_compat/telegraf/`, `.github/workflows/app-compat.yml`):**
  Added a fourth reproducible, SHA-256-verified third-party application compatibility suite testing the unmodified Go `telegraf` binary (`UINT16`, signed `INT16`, `FLOAT32` `ABCD`/`CDAB`/`BADC`/`DCBA`, Coils, Discrete Inputs, live updates, `optimization = "max_insert"` vs `"none"`, late-response + `drop_response` Transaction-ID recovery, disconnect + `connection_refused` automatic reconnect, concurrent multi-agent polling, and Modbus RTU over real POSIX PTY). Verified **`3 / 3 PASS`** against published PyPI `virtrig==0.6.0` (`5.01s`–`6.06s`) and **`3 / 3 PASS`** against the checkout wheel (`4.85s`–`5.41s`), alongside `1/1 PASS` checkout-wheel regression checks for Node-RED `5.0.10`, Home Assistant Core `2026.12.1`, and FUXA `v1.3.6-3098`.
- **Independent Contributor Qualification (isolated worktrees on `8b9e515`):**
  - [#33](https://github.com/WIKKIwk/VirtRig/pull/33) (`fae8245`, APPROVED): **GO** for maintainer merge (`385 passed, 5 skipped`, Ruff/Mypy/strict docs clean).
  - [#34](https://github.com/WIKKIwk/VirtRig/pull/34) (`9b21eae`): **REQUEST CHANGES / HOLD** — POSIX process-group cleanup verified `3/3`, but CI `mypy src tests` fails at `tests/test_binarykits_backend.py:670` and `packages.lock.json` pins `SixLabors.ImageSharp 3.1.12` (Six Labors Split License 1.0 + 4 High / 2 Moderate OSV advisories).
  - [#35](https://github.com/WIKKIwk/VirtRig/pull/35) (`d9e2f41`): **REQUEST CHANGES / HOLD** — all 6 prior M26 items and off-loop worker-thread rendering confirmed fixed, but official TSC TSPL/TSPL2 manual audit found inverted `BITMAP` bit polarity (`1`=black instead of `0`=black/`1`=white) and ignored `BITMAP` composition `mode` (`0=OVERWRITE`, `1=OR`, `2=XOR`).
  - [#25](https://github.com/WIKKIwk/VirtRig/pull/25) (`e6c9f22`): Draft preserved untouched; Issue `#4` stays assigned to `@yousseffaouzi`. [#24](https://github.com/WIKKIwk/VirtRig/pull/24) stays closed.
- **Release Readiness:** Stable remains `v0.6.0` (`HOLD` on `v0.7.0` stable). `v0.7.0-rc.3` is conditionally ready pending maintainer merge decision on PR `#33`, version bump (`0.7.0rc3`) + `CHANGELOG.md` update, and release tag authorization.

### Milestone 26 · Contributor integration and protocol fidelity

[Qualification report](docs/audits/M26_CONTRIBUTOR_INTEGRATION_AND_PROTOCOL_FIDELITY.md)
for [2d4c452](https://github.com/WIKKIwk/VirtRig/tree/2d4c4529f2e6139e3e7d1d7ba843e1475895a55b).

- [#26](https://github.com/WIKKIwk/VirtRig/pull/26) is merged. Bounded candump
  import and live Classical CAN and CAN FD replay passed on Linux.
  [#16](https://github.com/WIKKIwk/VirtRig/issues/16) is complete.
- ZPL and ESC/POS rendering now leaves the event loop available. Regression
  tests cover cancellation, stock, buffer accounting and final receipt clipping.
  [CI](https://github.com/WIKKIwk/VirtRig/actions/runs/49221891684) passed all
  16 jobs. [Three external clients](https://github.com/WIKKIwk/VirtRig/actions/runs/49221932113)
  passed three times each against the checkout wheel.
- [#33](https://github.com/WIKKIwk/VirtRig/pull/33#pullrequestreview-6325516961)
  is approved and awaits a merge decision.
  [#34](https://github.com/WIKKIwk/VirtRig/pull/34) and
  [#35](https://github.com/WIKKIwk/VirtRig/pull/35) still need changes.
  The optional reference renderer is independent of the other proposals.
- Stable remains 0.6.0. The checkout shares its version string with the
  published RC2 but contains subsequent work. Stable 0.7.0 is pending.

### Milestone 25 · Simulation lifecycle and contributor qualification

The published versions are unchanged. The following results cover development
revision [ecec326](https://github.com/WIKKIwk/VirtRig/tree/ecec326e8378f9abe74340d6fa036aae70bc258c).
Neither published build contains these changes.

- [Startup and shutdown](docs/ARCHITECTURE.md#4-simulation-lifecycle-and-ownership)
  now track ownership through cancellation, partial start, retry and concurrent
  shutdown. The original cancelled startup now allows immediate TCP port reuse.
- [CI](https://github.com/WIKKIwk/VirtRig/actions/runs/49026603010) passed 16/16
  jobs. The [reliability report](docs/audits/SIMULATION_LIFECYCLE_RELIABILITY_REPORT.md)
  gives per-platform counts, 1,600 measured cycles per runner, a 33,000-cycle
  local run, printing stress and the limits of the resource measurements.
- The [Linux application run](https://github.com/WIKKIwk/VirtRig/actions/runs/49026617999)
  passed three times per client. Node-RED and FUXA ran as full servers.
  Home Assistant ran its headless Core and Modbus integration.
- The [supply-chain audit](docs/audits/SUPPLY_CHAIN_AUDIT.md) covers all 39
  locked Python package versions, including seven core packages. It also
  separates workflow pins, license notices and external client findings.
  The affected pytest version was in development tooling.
- The initial contributor reviews and the [issue #30 discussion](https://github.com/WIKKIwk/VirtRig/issues/30#issuecomment-7657237463)
  established the scope of the follow-up. Issue #4 remains assigned to
  @yousseffaouzi, whose PR #25 is a draft.

### Published versions and earlier milestones

- **Published Latest Stable Release:** **`v0.6.0`** (`virtrig==0.6.0`, install via `pip install virtrig` without `--pre`; supersedes `v0.6.0-rc.1`)
  - **PyPI:** <https://pypi.org/project/virtrig/0.6.0/> (with `Documentation` URL pointing to <https://wikkiwk.github.io/VirtRig/>)
  - **GitHub Stable Release (`Latest`):** <https://github.com/WIKKIwk/VirtRig/releases/tag/v0.6.0>
  - **Release Commit:** `fa1409d` (Pre-tag CI [`#47973499059`](https://github.com/WIKKIwk/VirtRig/actions/runs/47973499059) `13/13`, Interop [`#47973498863`](https://github.com/WIKKIwk/VirtRig/actions/runs/47973498863) `2/2`, Docs & Pages [`#47973499044`](https://github.com/WIKKIwk/VirtRig/actions/runs/47973499044) `2/2`, all `success`)
  - **OIDC Publishing Run:** [`#47973850066`](https://github.com/WIKKIwk/VirtRig/actions/runs/47973850066) (`2/2` `success`)
  - **Verified SHA-256 Checksums (`OIDC == PyPI == GitHub == SHA256SUMS.txt`):**
    - `virtrig-0.6.0-py3-none-any.whl` (`125,824` B): `bd4a82f21c1cdaf41dc39b3c94416acf0cc9c3edc188538f22f0870f353fa0a1`
    - `virtrig-0.6.0.tar.gz` (`477,639` B): `653a79a069c7dc7061fa5bb432e380a0a15c040e30ba976d347fc9c1928d0b16`
  - **Post-Publish Verification:** [`docs/audits/RELEASE_VERIFICATION_V0_6_0.md`](docs/audits/RELEASE_VERIFICATION_V0_6_0.md) (`pip install virtrig` → `0.6.0`, `35` schema `2.0` catalog providers, runtime/SDK validation parity fix `f72e111`, Modbus TCP, MT-SICS PTY, external `SerialPortTransport`, `pytest11` `Mode.STRICT` `2/2`, and live upgrades `0.5.0` → `0.6.0` and `0.6.0rc1` → `0.6.0`).
- **Milestone 23 — Published Public Pre-Release Candidate `v0.7.0-rc.2` & Community Expansion (`virtrig==0.7.0rc2`, `docs/releases/v0.7.0-rc.2.md`, `docs/audits/RELEASE_VERIFICATION_V0_7_0_RC2.md`):**
  - **PyPI Pre-Release:** <https://pypi.org/project/virtrig/0.7.0rc2/> | **GitHub Pre-Release:** <https://github.com/WIKKIwk/VirtRig/releases/tag/v0.7.0-rc.2> *(supersedes `v0.7.0-rc.1`; preserves `v0.6.0` as `Latest` stable)*
  - **Tag Commit:** `eaef76e` (Cross-Platform CI [`#48953720005`](https://github.com/WIKKIwk/VirtRig/actions/runs/48953720005) `16/16`, Docs & Pages [`#48953697770`](https://github.com/WIKKIwk/VirtRig/actions/runs/48953697770) `2/2`, OIDC Publishing Run [`#48954009156`](https://github.com/WIKKIwk/VirtRig/actions/runs/48954009156) `2/2`, Tag Push Run [`#48954009359`](https://github.com/WIKKIwk/VirtRig/actions/runs/48954009359) `success`).
  - **Verified SHA-256 (`Local == OIDC == PyPI == GitHub == SHA256SUMS.txt`):** `.whl` (`193,834 B`) `45d24dcc0aab8fcfd2e5979279133a34a88af91e9223206cbf6924fc800648f5`, `.tar.gz` (`996,892 B`) `f09b2b30154c7f8442240099abacecfe4cc00782c6aafbda98662eb45fa67493`.
  - Passed `3/3` unmodified third-party app suites (Node-RED `5.0.10`, Home Assistant Core `2026.12.1`, FUXA `v1.3.6-3098`) against the exact `0.7.0rc2` wheel, `6/6` isolated installs/upgrades, and `9/9` live `--no-cache` post-publish PyPI & portal acceptance checks.
  - Published all **6 validated contributor opportunities** (Drafts `20`–`25`) on GitHub as Issues **[#27](https://github.com/WIKKIwk/VirtRig/issues/27)–[#32](https://github.com/WIKKIwk/VirtRig/issues/32)** (`22` total open community issues including `6` `good first issue` tickets; all open PRs `#24`, `#25`, `#26` preserved untouched).
- **Milestone 22 — Print Rendering Fidelity & Developer Experience (`main`, `docs/audits/PRINT_RENDERING_FIDELITY_REPORT.md`, `tests/test_printing_fidelity_and_inspector.py`):**
  - Conducted independent raw-PNG pixel, scanline run-width, and `pypdfium2` `/MediaBox` fidelity audits plus model-specific manufacturer specification research (Zebra ZD421/ZT411, Epson TM-T88VII/TM-T20III, TSC TE200/TE300, Xprinter XP-420B/XP-80T, Godex G500/G530, Brother TD-4420DN).
  - Remediated 6 measured rendering fidelity defects (`FID-1`–`FID-6`) and 1 DX adapter gap (`DX-3`): exact floating-point `dpmm` PDF/PNG resolution (`0.0000 mm` `/MediaBox` error at `8`/`12 dpmm`), ZPL white-erase `^GB`/`^GC` (`W`) knockout support, `0`-dot ZPL 1D barcode `^FO` X origin & `^FT` baseline Y positioning, pixel-accurate `^FB` wrapping, `^A` horizontal `font_width` scaling, ESC/POS barcode/QR/bitmap `CONTENT_CLIPPED` diagnostics, and `orientation` forwarding on `media_preset`.
  - Upgraded read-only loopback `PrintJobInspectorServer` (zero extra deps, zero JS, strict `default-src 'none'` CSP + `sandbox` SVG CSP, XSS-tested) with multi-printer filtering, zoom (`Fit`/`50%`/`100%`/`150%`/`200%`), multi-page pagination, physical geometry header, PNG/PDF/SVG/JSON export links, and bounded 4 KiB inline ZPL/hex command preview.
  - Added 12 independent geometry, synthetic industrial label (`50×70`, `40×30`, `100×150`, landscape rotated, copies, boundary/invalid layouts), and inspector security tests (`tests/test_printing_fidelity_and_inspector.py`), audited fresh `0.7.0rc1` first-time DX (`2.16 s`, 4 steps), upgraded staged contributor drafts `21`–`25` to publication-ready quality (preserving Draft `22` `BinaryKits.Zpl` & all open PRs `#24`/`#25`/`#26`), and issued a **`GO` recommendation for `v0.7.0-rc.2`** pre-release (conditional on green CI and maintainer authorization; `HOLD` on `v0.7.0` final).
- **Milestone 21 — Native Printer Discovery & OS Integration (`main`, `src/virtrig/printing/os_integration.py`, `virtrig printing doctor|ipp`, `docs/research/NATIVE_PRINTER_INTEGRATION.md`, `docs/audits/OS_PRINTING_COMPATIBILITY_REPORT.md`):**
  - Added read-only `detect_os_printing_capabilities()`, safe opt-in temporary CUPS driverless queue manager (`CupsQueueManager` — refuses overwriting existing queues, never touches default destination, guarantees `lpadmin -x` cleanup), `virtrig printing doctor|ipp` CLI ergonomics, and dual opt-in mDNS safety gate (`enable_mdns=True` requires explicit `allow_network_discovery=True`; `-r off` remains default).
  - Fixed macOS CUPS `Validate-Job` ISO A4 `media-col` precision mismatch by emitting exact 2-decimal floating-point PPD media dimensions (`ce8c7e1`).
  - Verified **live disposable OS CUPS L2** (`lpadmin -m everywhere`, `lpoptions -l`, `lp`, `lpr`, `cancel`, barcode+QR preservation decoded via `zxing-cpp`, `MEDIA_OUT` fault & recovery, `PrintJobInspectorServer`, clean `lpadmin -x` restoration) on **both Linux (`ubuntu-latest`) and macOS (`macos-latest`)**, PLUS **live disposable Linux L3 automatic discovery** (`avahi-daemon` + `ippfind` + clean withdrawal) in CI Run [`#48712669512`](https://github.com/WIKKIwk/VirtRig/actions/runs/48712669512) (`16/16` `success`). Windows L1/L2 client via inbox Microsoft IPP Class Driver documented with reproducible PowerShell instructions and staged in Draft `24` (honestly unverified live); Draft `25` staged for non-Python IPP clients & AirPrint `_universal` TXT verification.
- **Milestone 20 — Published Public Pre-Release Candidate `v0.7.0-rc.1` (`virtrig==0.7.0rc1`, `docs/releases/v0.7.0-rc.1.md`, `docs/audits/RELEASE_VERIFICATION_V0_7_0_RC1.md`, `PRINTING_RELIABILITY_REPORT.md`, `PRINTING_SECURITY_AUDIT.md`):**
  - **PyPI Pre-Release:** <https://pypi.org/project/virtrig/0.7.0rc1/> | **GitHub Pre-Release:** <https://github.com/WIKKIwk/VirtRig/releases/tag/v0.7.0-rc.1> *(preserves `v0.6.0` as `Latest` stable)*
  - **Tag Commit:** `da24ed7` (Cross-Platform CI [`#48709873009`](https://github.com/WIKKIwk/VirtRig/actions/runs/48709873009) `16/16`, Docs & Pages [`#48709872829`](https://github.com/WIKKIwk/VirtRig/actions/runs/48709872829) `2/2`, OIDC Publishing Run [`#48710185997`](https://github.com/WIKKIwk/VirtRig/actions/runs/48710185997) `2/2`, all `success`).
  - **Verified SHA-256 (`OIDC == PyPI == GitHub == SHA256SUMS.txt`):** `.whl` (`180,454 B`) `f1714578c5b6da21f9b7996dc10a49459155f7372c151c6eacad95bdeee73a30`, `.tar.gz` (`864,972 B`) `d1b291b1db8974044987aff6f16f4e969cc1f146844476a11150eac48ff32872`.
  - Completed full printing reliability stress qualification (`scripts/printing_stress_qualification.py`: `1,000` ZPL @ `307.52 jobs/s`, `1,000` ESC/POS @ `245.21 jobs/s`, `100` multi-page IPP PDF @ `4.41 jobs/s`, `0` spool leftovers, `fd_delta=0`, `0` orphans), remediated `SEC-P1`–`SEC-P6` and thermal disconnect races (`1420fd7`, `6274213`), verified `3/3` third-party app suites (**Node-RED `5.0.10`**, **Home Assistant Core `2026.12.1`**, **FUXA `v1.3.6-3098`**) against `0.7.0rc1`, and passed `7/7` isolated post-publication live PyPI & docs acceptance checks.
- **Milestone 19 Driverless Virtual Network Printing (`src/virtrig/printing/ipp.py`, `document_renderer.py`, `virtrig[printing-ipp]`, `ADR-0008`):**
  - Completed upstream driverless IPP ecosystem research and provider comparison (`docs/research/DRIVERLESS_PRINTING_ECOSYSTEM.md`, `docs/decisions/ADR-0008-driverless-ipp-virtual-printing.md`) covering IPP (`RFC 8010/8011`), IPP Everywhere (`PWG 5100.14`), CUPS `ippeveprinter`, PWG `ippsample`, `PAPPL`, `LPrint`, OpenPrinting Printer Applications, `pyipp`, `pypdfium2`, PWG Raster (`PWG 5102.4`), and DNS-SD/mDNS security boundaries.
  - Added optional `virtrig[printing-ipp]` extra (`pillow>=11.0,<14`, `pypdfium2>=5.0,<6` — `0` core dependency changes, `0` OSV CVEs) plus `VirtualIppPrinter` wrapping upstream Apache-2.0 **CUPS `ippeveprinter`** with strictly loopback binding (`-n localhost` -> `127.0.0.1` + `[::1]` verified via `lsof`), `-r off` (mDNS disabled by default), `--no-web-forms`, generated PPD (`A4`, `A5`, `Letter`, `Legal`, custom sizes, color/monochrome, duplex), and process-isolated PDFium/Pillow/PWG-Raster document rendering feeding directly into `PrintJobStore`, `PrintAssertions`, and read-only `PrintJobInspectorServer` (preserving Issues `#5` & `#11` and Drafts `21`–`23` untouched).
  - Verified live against CUPS `v2.3.4` `ipptool` (`get-printer-attributes.test`, `create-job.test`, `Print-Job`, `Create-Job` + `Send-Document`, `Cancel-Job`, `MEDIA_OUT` fault + recovery, `set_unavailable()` outage + same-port recovery) and unmodified **`pyipp==0.17.2`** (`33 / 33` passes across `3` repeated runs, `0` flakes, `0` orphan processes; `44.7 ms` in-process / `397.2 ms` isolated subprocess for 3-page A4 PDF @ 150 DPI), published `docs/audits/DRIVERLESS_PRINTING_VERIFICATION_REPORT.md`, synthetic 3-page reference PDF & portal previews, and updated Hardware Hub Virtual Printing Lab docs.
- **Milestone 17 Virtual Printing Lab (`src/virtrig/printing/`, `virtrig[printing]`, `ADR-0007`, `docs/portal/hardware-hub/virtual-printing-lab.md`):**
  - Completed primary-source printer ecosystem and open-source renderer research (`docs/research/PRINTER_ECOSYSTEM_RESEARCH.md`, `docs/research/PRINT_RENDERER_COMPARISON.md`) and documented modular architecture in `docs/decisions/ADR-0007-virtual-printing-lab-architecture.md` while strictly preserving community-reserved [Issue #11](https://github.com/WIKKIwk/VirtRig/issues/11) and [Issue #5](https://github.com/WIKKIwk/VirtRig/issues/5).
  - Built optional `virtrig[printing]` extra (`pillow==13.0.0`, `python-barcode==0.16.1`, `segno==1.6.6`, `zxing-cpp==3.2.1` — `0` core runtime dependency additions, `0` OSV vulnerabilities, `100%` permissive offline wheels) providing stateful `zpl_printer` (ZPL II subset -> PNG/PDF/SVG) and `escpos_printer` (Epson ESC/POS subset -> dynamic roll PNG/PDF + `DLE EOT 1..4` real-time status) over real TCP and POSIX PTY transports.
  - Verified all 8 physical media presets (`30x20`, `40x30`, `50x70`, `100x150`, `receipt_58mm`, `receipt_80mm`, `A4`, `A5`, custom, `203`/`300`/`600` DPI), independent `zxing-cpp` decoding of all 6 barcode symbologies (Code 128, Code 39, EAN-13, UPC-A, QR Code, Data Matrix), explicit clipping/unsupported-command diagnostics, security bounds (`max_job_bytes`, `max_pixels`, `max_copies_per_job`, bounded FIFO store), read-only loopback `PrintJobInspectorServer`, live unmodified **`python-escpos==3.1`** and **`simple-zpl2==0.3.0`** TCP interop, synthetic `50x70 mm` ERP & `80 mm` POS demos (`25/25` pytest), and benchmarks (`13.2 ms` @ 203 DPI ZPL, `21.1 ms` @ 203 DPI ESC/POS, `< 0.4 MiB` Python heap).
  - Published the Hardware Hub **Virtual Printing Lab** guide with reference PNGs, verification report (`docs/audits/PRINT_RENDERING_VERIFICATION_REPORT.md`), and 3 staged local contributor issue drafts (`docs/issues/21`–`23`).
- **Milestone 16 Reproducible Application Testing (`scripts/app_compat/`, `.github/workflows/app-compat.yml`, `docs/portal/hardware-hub/applications.md`, `docs/audits/APPLICATION_COMPATIBILITY_REPORT.md`):**
  - Audited Milestone 15 evidence, corrected execution-mode boundaries (full server for Node-RED and FUXA vs. headless Core component bootstrap for Home Assistant Core), removed unverified Linux claims prior to CI execution, and codified exact upstream pins (`modbus-connection[tmodbus]==4.12.8`, SHA-256-verified FUXA `v1.3.6` commit `56f9703520` + `modbus-serial@8.0.19`).
  - Built isolated, version-pinned, `pytest`-backed compatibility suites testing published PyPI `virtrig==0.6.0` via `python3 scripts/app_compat/run.py {nodered|homeassistant|fuxa|all}` with readiness/state polling, stale-value / `unavailable` detection, full end-to-end Node-RED `\n` MT-SICS PTY framing verification, and reliable process/symlink cleanup.
  - Verified **`9 / 9` passes (`3 / 3` per app, `0` flakes, `0` orphan processes, `0` leaked path artifacts)** on macOS `arm64`: Node-RED `5.92s`–`7.24s`, Home Assistant Core `15.35s`–`31.99s` (median `15.44s`), FUXA `21.44s`–`21.76s` (`~1.1 GB` total cached environments, `44.81s` cold provision).
  - Added a separate, manually triggered (`workflow_dispatch`), least-privilege (`permissions: contents: read`) Linux CI workflow (`.github/workflows/app-compat.yml`) with bounded `20m` job timeouts, resource measurement, and sanitized artifact uploads (keeping contributor PR CI lightweight).
- **Milestone 15 Real-World Application Compatibility (`docs/research/REAL_WORLD_APPLICATIONS.md`, `docs/audits/APPLICATION_COMPATIBILITY_REPORT.md`, `docs/portal/hardware-hub/applications.md`):**
  - Surveyed 11 maintained open-source industrial/automation applications and independently executed **3 unmodified third-party applications** against the **published PyPI `virtrig==0.6.0`** package (zero app source modifications, zero VirtRig imports, zero monkey-patching):
    1. **Node-RED `5.0.10`** (`node-red-contrib-modbus@5.62.1` + `node-red-node-serialport@2.1.1`) — verified Modbus TCP (`FC3` poll, state update, `FC6` write, `drop_response`, `connection_refused`, reconnect) + MT-SICS over real POSIX PTY (`S\r\n`, state update, `drop_response`, recovery; verified `\n` vs. `\r\n` delimiter framing nuance).
    2. **Home Assistant Core `2026.12.1`** (`homeassistant.components.modbus`, `pymodbus==3.13.1`, `tmodbus==1.1.0`) — verified Modbus TCP `FLOAT32` `CDAB` (`swap: word`), `UINT16`, `switch` coil (`verify: {}`, `switch.turn_off` `FC5`), `drop_response` -> `unavailable` (`8.54s`) -> recovery (`1.01s`), and forced disconnect + `connection_refused` -> all 3 entities `unavailable` (`1.00s`) -> recovery (`1.01s`).
    3. **FUXA Web SCADA/HMI `v1.3.6-3098`** (`modbus-serial@8.0.19`) — verified concurrent Modbus TCP (`Float32` `ABCD`, `UInt16`, `Bool` coil) + **Modbus RTU over real POSIX PTY** (`UInt16`), bidirectional SCADA writes (`POST /api/setTagValue`), `drop_response` recovery (`6.07s`), and outage reconnect recovery (`3.94s`), documenting FUXA's default coalesced `FC3` reads vs. VirtRig's strict PLC register map (`allow_unmapped_reads: false`) and stale-value caching during timeouts.
  - Extended the live Hardware Hub with a dedicated **Application Compatibility** section (`docs/portal/hardware-hub/applications.md`) and staged 1 non-overlapping local contributor draft (`docs/issues/20-intermediate-telegraf-modbus-app-compat.md`). Zero VirtRig protocol or transport defects were uncovered across all 16 live scenarios.
- **Milestone 14 Search Discoverability, GSC Setup & Organic Adoption Strategy:**
  - Audited live <https://wikkiwk.github.io/VirtRig/> against Google Search Central & RFC 9309 (`docs/audits/SEARCH_DISCOVERABILITY_REPORT.md`), fixed `73/73` duplicate global meta descriptions with unique front matter & `catalog.json`-derived descriptions (enforced in `scripts/verify_docs_site.py`), and prepared exact manual Google Search Console URL-prefix verification instructions (`docs/portal/google<token>.html` empirically verified with Zensical).
  - Authored `docs/research/ORGANIC_ADOPTION_STRATEGY.md` with community rule audits and 5 ready-for-review, unposted technical drafts (Python Discuss, Show HN, `r/PLC`, `r/embedded`, DEV Community), synchronized all portal pages and CI recipes to `v0.6.0`, and refreshed `docs/research/ADOPTION_BASELINE.md` with live `2026-12-08` `pypistats.org` (`1,746` with mirrors / `528` without mirrors) and GitHub API metrics.
- **Previous Stable Release (`v0.5.0`):** <https://pypi.org/project/virtrig/0.5.0/> | <https://github.com/WIKKIwk/VirtRig/releases/tag/v0.5.0> (`2e6d61c`, OIDC `#47800757620`, [`docs/audits/RELEASE_VERIFICATION_V0_5_0.md`](docs/audits/RELEASE_VERIFICATION_V0_5_0.md)).
- **Community Milestones:** **3 external contributor PRs merged** — [@suirindo](https://github.com/suirindo) ([PR #8](https://github.com/WIKKIwk/VirtRig/pull/8) closing [Issue #2](https://github.com/WIKKIwk/VirtRig/issues/2)), [@qorud02](https://github.com/qorud02) ([PR #9](https://github.com/WIKKIwk/VirtRig/pull/9) closing [Issue #1](https://github.com/WIKKIwk/VirtRig/issues/1)), and [@Tarun160706](https://github.com/Tarun160706) ([PR #22](https://github.com/WIKKIwk/VirtRig/pull/22) closing [Issue #12](https://github.com/WIKKIwk/VirtRig/issues/12)); `16` community issues (`#3`–`#7`, `#10`–`#11`, `#13`–`#21`) remain preserved open for external contributors.
- **Milestone 8 Stable Release Summary (`docs/audits/STABLE_RELEASE_READINESS.md`):**
  - Fixed 5 independently reproduced defects (`REL-1`–`REL-5`: deep `virtrig validate` & strict `extra="forbid"` with documented RC upgrade note, piped `READY` flushing, clean CLI diagnostics, and `SyncSimulationHarness` thread-safe reads/parity) with regression coverage (`93 / 93` pytest tests).
  - Closed both Milestone 7 cross-platform reliability open items in Run [`#47791616532`](https://github.com/WIKKIwk/VirtRig/actions/runs/47791616532): observed flat Linux `VmRSS` (`+4 KiB` net over min 4–10 without `tracemalloc`) and flat Windows Working Set (`33.1–34.2 MiB`) with `handle_delta = 0` on stress ramps and `-1` post-soak (`2.44M` ops). *(Finite soak tests do not prove the absolute absence of leaks under unseen multi-day workloads.)*

- **Milestone 9 Virtual Hardware Ecosystem (`docs/hardware/`, `ADR-0005`):**
  - Published the structured **Virtual Hardware Knowledge Base** (`docs/hardware/README.md`, `SERIAL.md`, `USB.md`, `NETWORK.md`, `BLUETOOTH.md`, `HID.md`, `CAN.md`, `GPIO_I2C_SPI.md`, `INDUSTRIAL.md`, `COMPATIBILITY_MATRIX.md`, `SECURITY_AND_PRIVILEGES.md`, `SOLUTION_REGISTRY.md`) plus bundled machine-readable `src/virtrig/hardware/catalog.json` (`30` audited solutions across 8 categories, zero new runtime dependencies).
  - Added read-only `virtrig hardware list`, `virtrig hardware doctor`, and `virtrig hardware show <id>` CLI/SDK diagnostics (`src/virtrig/hardware/`).
  - Completed the **transparent virtual serial audit** (`docs/hardware/SERIAL.md`) with unmodified `pyserial`, `pymodbus` `ModbusSerialClient`, compiled C11 POSIX `termios` (`scripts/interop/c_posix_serial/termios_client.c`), and Node.js `node:fs` clients; fixed two confirmed `PosixPtyTransport` ownership/FD-rollback defects with regression tests (`101 / 101` pytest tests on `main` after PR `#9`).
  - Preserved all 5 remaining open community issues (`#3`–`#7`) untouched for external contributors.

- **Milestone 10 Transparent Port Virtualization & Hardware Discovery (`docs/research/`, `docs/audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md`):**
  - Published three code-verified research reports: [`TRANSPARENT_PORT_DISCOVERY.md`](docs/research/TRANSPARENT_PORT_DISCOVERY.md) (Level 1/2/3 capability model & upstream source audit of `pyserial`, Node.js `@serialport/bindings-cpp`, Rust `serialport-rs`, `.NET System.IO.Ports`, and Java `jSerialComm`), [`WINDOWS_VIRTUAL_COM_PROVIDERS.md`](docs/research/WINDOWS_VIRTUAL_COM_PROVIDERS.md) (verifying `com0com` Secure Boot/HVCI blocks, Microsoft `VirtualSerial2`, WHLK-signed `vadimgrn/usbip-win2` `v.0.9.8.1`, `RahulP5/SerialLoom` `v0.5.0` MIT, and commercial VSPs), and [`SOCKETCAN_INTEGRATION.md`](docs/research/SOCKETCAN_INTEGRATION.md).
  - Upgraded `src/virtrig/hardware/catalog.json` to **schema `2.0`** (`35` audited providers with all 14 required metadata fields & `L1`/`L2`/`L3` levels) and upgraded `virtrig hardware doctor` to distinguish **6 explicit states** (`verified_in_environment`, `available`, `installed`, `missing_prerequisite`, `documented`, `unsupported`) plus `unsupported_capabilities`.
  - Implemented two minimal, zero-new-dependency built-in transports: **`SocketCanTransport`** (`transport.type: socketcan`, pure stdlib `socket.AF_CAN`, physical CAN refusal guardrail) and **`SerialPortTransport`** (`transport.type: serial`, attaching unprivileged to existing user-configured POSIX `/dev/ttyGS*`/`/dev/tnt*` or Windows `\\.\COMx` ports with `usbser.sys`-safe timeouts).
  - Executed **7-language transparent virtual serial interoperability** (Python `pyserial 3.5`, C11 `termios`, Rust `serialport 4.10.1`, Go `go.bug.st/serial v1.8.0`, Node.js `serialport 13.0.0`, C# `.NET System.IO.Ports 8.0.0`, Java `jSerialComm 2.11.0`) AND **live Linux SocketCAN `vcan0` verification** (`can-utils` `cansend`/`candump`, `python-can 4.6.1`, `virtrig hardware doctor` `verified_in_environment`, `6/6` `test_socketcan_transport.py`) in CI Run [`#47833091933`](https://github.com/WIKKIwk/VirtRig/actions/runs/47833091933) (plus local macOS `arm64`).
  - Staged 4 Milestone 10 contributor opportunity drafts (`D1`–`D4`) locally in `docs/CONTRIBUTION_OPPORTUNITIES.md` while preserving open GitHub Issues `#3`–`#7` untouched.

- **Published Pre-Release Candidate:** `v0.6.0-rc.1` (`virtrig==0.6.0rc1`, install via `pip install --pre "virtrig==0.6.0rc1"`; `v0.5.0` preserved as `Latest` stable)
  - **PyPI:** <https://pypi.org/project/virtrig/0.6.0rc1/> | **GitHub Pre-Release:** <https://github.com/WIKKIwk/VirtRig/releases/tag/v0.6.0-rc.1>
  - **Tag Commit:** `05fdc54` (OIDC Run [`#47846360027`](https://github.com/WIKKIwk/VirtRig/actions/runs/47846360027) `2/2` `success`; `d7c6c06` full CI [`#47843549963`](https://github.com/WIKKIwk/VirtRig/actions/runs/47843549963) `13/13` & Interop [`#47843600016`](https://github.com/WIKKIwk/VirtRig/actions/runs/47843600016) `2/2` `success`)
  - **Verified SHA-256 (`GitHub == PyPI == SHA256SUMS.txt`):** `.whl` (`125,087` B) `ef7cbef60d20cc35f75ef3761328c9abde160130644824cbb0a267725c05a44c`, `.tar.gz` (`396,127` B) `68f6842783f7b4193a3a76f5ac595cc21f0596699141c2c38b6b451bcd8f1381`
  - **Post-Publish Verification:** [`docs/audits/RELEASE_VERIFICATION_V0_6_0_RC1.md`](docs/audits/RELEASE_VERIFICATION_V0_6_0_RC1.md) (`pip install virtrig` → `0.5.0`, `pip install "virtrig==0.6.0rc1"` → `0.6.0rc1`, `35` catalog providers, PTY/Serial/Modbus/pytest11 `Mode.STRICT`, live `0.5.0` → `0.6.0rc1` upgrade)
- **Milestone 13 VirtRig Hardware Hub & Documentation Portal (`zensical.toml`, `docs/portal/`, `ADR-0006`):**
  - Evaluated Zensical (`0.1.5`), MkDocs/Material (`1.6.1`/`9.8.2`), Sphinx/Furo (`9.2.0` — requires Python `>= 3.13`), VitePress, and Docusaurus in [`docs/research/DOCUMENTATION_PLATFORM_COMPARISON.md`](docs/research/DOCUMENTATION_PLATFORM_COMPARISON.md) and documented the selection of **Zensical** (MIT, isolated `[dependency-groups] docs`, zero runtime dependency changes) in [`ADR-0006`](docs/decisions/ADR-0006-documentation-portal-architecture.md).
  - Built deterministic single-source-of-truth generator (`scripts/generate_hardware_hub.py`) producing `45` Hardware Hub files (`index.md`, `8` category pages, `35` provider detail pages, and static `assets/hardware-catalog.json` powering zero-backend client-side filtering) directly from `src/virtrig/hardware/catalog.json`, plus curated Getting Started, `v0.5.0` vs `v0.6.0-rc.1` Installation, 8 Verified Device Recipes, Guides/Reference, Contributor/Hardware Hub contribution docs, and a synthetic industrial ERP/MES integration blueprint (`docs/research/INDUSTRIAL_ERP_MES_INTEGRATION_PLAN.md`).
  - Enabled **GitHub Pages** (`build_type: workflow`, HTTPS enforced, no custom domain) and deployed the verified static portal live at <https://wikkiwk.github.io/VirtRig/> via least-privilege `.github/workflows/docs.yml` (`verify-docs`: `contents: read`; `deploy`: `pages: write`, `id-token: write`, `actions/configure-pages@v6`, `actions/upload-pages-artifact@v5`, `actions/deploy-pages@v5`, Run [`#47968041226`](https://github.com/WIKKIwk/VirtRig/actions/runs/47968041226)). Independently verified the live public HTTPS site (`77 / 77` live URLs & assets HTTP `200`, all `35` provider pages, `8` category pages, `8` device recipes, `489` search entries, `0` leaks) and real browser Desktop (`1280×800`) + Mobile (`390×844`) layouts, full-text search, and Hardware Hub filters.
- **Milestone 12 Community Launch & `v0.6.0-rc.1` Publication (`docs/audits/RELEASE_VERIFICATION_V0_6_0_RC1.md`):**
  - Published all **12 reviewed contribution drafts** on GitHub as Issues **[#10](https://github.com/WIKKIwk/VirtRig/issues/10)–[#21](https://github.com/WIKKIwk/VirtRig/issues/21)** (`16` currently open community issues after PR `#22` closed `#12`, including `5` `good first issue` tickets), updated repository topics to `18 / 20`, verified **CodeTriage** public listing (<https://www.codetriage.com/wikkiwk/virtrig>, `HTTP 200`), and published the **Up For Grabs** listing ([`up-for-grabs/up-for-grabs.net#6604`](https://github.com/up-for-grabs/up-for-grabs.net/pull/6604), **merged**, `_data/projects/virtrig.yml` live `HTTP 200`).
  - Hardened `SerialPortTransport` (`V06-1` 64-bit Win32 `CreateFileW` prototypes, `V06-2` `CancelIoEx` teardown), aligned `release.yml` `mypy` scope (`05fdc54`), published `v0.6.0-rc.1` via PyPI OIDC Trusted Publishing + GitHub Pre-Release, and passed full isolated post-publication acceptance and upgrade verification.
- **Milestone 11 Community Growth & Developer Adoption (`docs/research/`, `docs/issues/08`–`19`, `docs/tutorials/`):**
  - Published verified community strategy, developer demand, discovery platform audit, and refreshed adoption baseline (`docs/research/COMMUNITY_GROWTH_STRATEGY.md`, `DEVELOPER_DEMAND_RESEARCH.md`, `CONTRIBUTOR_DISCOVERY_PLATFORMS.md`, `ADOPTION_BASELINE.md`), plus a submission-ready Up For Grabs draft (`docs/submissions/up-for-grabs-virtrig.yml` & `UP_FOR_GRABS_PR_DRAFT.md`, not submitted externally).
  - Prepared **12 reviewed, primary-source-verified contribution issue drafts** (`docs/issues/08`–`19`: 4 Beginner, 5 Intermediate, 3 Advanced) spanning Python, C/C++, Rust, Go, JS/TS, C#, Java, Linux, Windows, Embedded, Industrial Automation, QA, and Tech Docs—preserving open GitHub Issues `#3`–`#7` untouched.
  - Authored and verified **3 practical technical tutorials** (`docs/tutorials/`, `examples/tutorials/`, `tests/test_tutorials.py`): Modbus TCP without a physical PLC, serial MT-SICS weighing scale over POSIX PTY, and Linux SocketCAN `vcan0` integration testing, plus concise community-ready summaries.
  - Improved `README.md` discoverability with an explicit 5-tier **Capability Maturity Matrix**, refreshed `pyproject.toml` keywords & `docs/GITHUB_METADATA.md` topic suggestions, upgraded `CONTRIBUTING.md` with zero-core-edit contribution tracks and `< 48h` review expectations, added `.github/ISSUE_TEMPLATE/hardware_catalog_entry.yml`, and streamlined `.github/PULL_REQUEST_TEMPLATE.md`.

| # | Milestone 7–11 Deliverable | Status | Reference |
| :--- | :--- | :--- | :--- |
| 0 | Milestone 11 Community Growth & Adoption: demand/platform/growth research, 12 reviewed multi-language issue drafts (`08`–`19`), Up For Grabs draft, 3 verified tutorials (`tests/test_tutorials.py`), README maturity matrix, and zero-core-edit onboarding | **Completed & Verified** | `docs/research/COMMUNITY_GROWTH_STRATEGY.md`, `docs/research/CONTRIBUTOR_DISCOVERY_PLATFORMS.md`, `docs/issues/README.md`, `docs/tutorials/README.md`, `docs/submissions/UP_FOR_GRABS_PR_DRAFT.md` |
| 1 | Published first stable `v0.5.0` via PyPI Trusted Publishing + GitHub Release (`Latest`) + isolated `pip install virtrig` (no `--pre`) acceptance & upgrade verification | **Completed & Verified** | `docs/audits/RELEASE_VERIFICATION_V0_5_0.md`, `docs/releases/v0.5.0.md` |
| 2 | Milestone 10 Transparent Port Virtualization: Level 1/2/3 discovery research, Windows COM archaeology, `catalog.json` v2 (35 providers), 6-state `hardware doctor`, `SocketCanTransport` (`vcan0` verified), `SerialPortTransport`, and 7-language serial interop | **Completed & Verified** | `docs/research/TRANSPARENT_PORT_DISCOVERY.md`, `docs/research/WINDOWS_VIRTUAL_COM_PROVIDERS.md`, `docs/research/SOCKETCAN_INTEGRATION.md`, `docs/audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md`, Run [`#47833091933`](https://github.com/WIKKIwk/VirtRig/actions/runs/47833091933) |
| 3 | Virtual Hardware Knowledge Base (`docs/hardware/`), `ADR-0005`, read-only `virtrig hardware` CLI, and `PosixPtyTransport` ownership/FD-rollback hardening | **Completed & Verified** | `docs/hardware/README.md`, `docs/decisions/ADR-0005-virtual-hardware-provider-architecture.md`, `tests/test_transparent_serial.py` |
| 4 | Reviewed & published 7 genuine contributor GitHub issues (`#1`–`#7`); merged external PRs `#8` (`@suirindo`, closing `#2`) and `#9` (`@qorud02`, closing `#1`); `#3`–`#7` preserved open | **Active** | `docs/issues/README.md`, <https://github.com/WIKKIwk/VirtRig/issues> |
| 5 | External contributor onboarding dry run + Troubleshooting & single-test reproduction documentation | **Completed & Verified** | `README.md`, `CONTRIBUTING.md`, `docs/TUTORIAL_FIRST_ADAPTER.md`, `docs/CONTRIBUTING_PROFILES.md` |
| 6 | Cross-platform reliability: 50/100/250/500 clients + 60m soaks + Linux `--no-tracemalloc` flat `VmRSS` & Windows 64-bit RSS/handle verification | **Completed & Closed** | `docs/audits/CROSS_PLATFORM_RELIABILITY.md`, Runs [`#47773916633`](https://github.com/WIKKIwk/VirtRig/actions/runs/47773916633), [`#47791616532`](https://github.com/WIKKIwk/VirtRig/actions/runs/47791616532) |
| 7 | Independent cross-language interoperability over real TCP & Serial/SocketCAN (Python, C, Rust, Go, Node.js, C#, Java, `can-utils`, `python-can`) | **Executed & Passed** | `docs/audits/INDEPENDENT_INTEROPERABILITY.md`, `docs/audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md`, Runs [`#47775004243`](https://github.com/WIKKIwk/VirtRig/actions/runs/47775004243), [`#47833091933`](https://github.com/WIKKIwk/VirtRig/actions/runs/47833091933) |
| 8 | Stable release readiness audit, 5 verified usability/schema/CLI/thread-safety fixes (`REL-1`–`REL-5`), and updated adoption baseline | **Completed & Verified** | `docs/audits/STABLE_RELEASE_READINESS.md`, `docs/research/ADOPTION_BASELINE.md`, `docs/research/ADOPTION_OPPORTUNITIES.md` |

---

## 2. Cross-platform reliability

For current measurements see the [lifecycle stress results](docs/audits/SIMULATION_LIFECYCLE_RELIABILITY_REPORT.md#measured-lifecycle-stress)
and [connection bursts](docs/audits/SIMULATION_LIFECYCLE_RELIABILITY_REPORT.md#sustained-operation-and-connection-bursts).
On the local macOS host, one of ten 500-client connection bursts lost 42
connections during the handshake. The ten trials completed 24,790 of 25,000
exchanges. Limiting handshakes in flight to 50 gave 25,000 of 25,000 with
all 500 clients connected during each traffic phase.

The [one-hour run on Linux and Windows](https://github.com/WIKKIwk/VirtRig/actions/runs/49026611186)
and a separate macOS run each recorded activity from all eleven workers,
zero unexpected errors and zero lingering tasks. The [measurements](docs/audits/SIMULATION_LIFECYCLE_RELIABILITY_REPORT.md#one-hour-measurements)
include raw resource counts and a same-revision comparison with Python
allocation tracing enabled and disabled.

### Historical benchmark snapshot

The numbers below refer to the earlier runs and dependencies at that time.
The old soak harness could omit a worker that failed during initial connection.
The current harness checks progress from each worker and reports failed starts.

- **60-Minute Continuous Multi-Device Soak (`3,600 s` per OS, `0` unexpected errors on all 3 platforms, Run `#47773916633`) + Isolated RSS/Handle Verification (Run `#47791616532`):**
  - **Linux (`ubuntu-latest`, Xeon 8573C, 4 vCPU):** `3,232,995` ops (`60m`, `0` errors, flat Python heap `8.84 -> 8.90 MiB`, `fd_delta=0`); isolated `--no-tracemalloc` 10m soak (`613,491` ops, `1,022.4 ops/s`, `p99=2.25 ms`, `0` errors) confirmed completely flat OS `VmRSS` (`64,160 -> 64,164 KiB`, `+4 KiB` net across min 4–10) and `fd_delta=0`.
  - **Windows (`windows-latest`, Windows Server 2025, 4 vCPU):** `11,370,134` ops (`60m`, `0` errors, flat Python heap `12.65 -> 12.95 MiB`); follow-up stress + 10m soak (`2,439,929` ops, `4,065.2 ops/s`, `0` errors) with fixed 64-bit `ctypes` telemetry confirmed flat Working Set (`33.1–34.2 MiB`) and `0` leaked kernel handles (`handle_delta=0` on 50/100/250/500 ramp and `-1` post-soak).
  - **macOS (`Apple M4`, 10-core arm64):** `3,286,620` ops (`60m`, `912.9 ops/s`, `p99=5.32 ms`, `0` errors), flat RSS (`43.1 MiB`), flat Python heap (`8.66 -> 9.02 MiB`), `fd_delta=0`.
- **50 / 100 / 250 / 500 Concurrent TCP Clients:** `0` errors and `fd_delta = 0` across all 4 concurrency tiers on Linux, Windows, and macOS.
- **Historical dependency check** covered six packages and reported zero OSV matches at the time. See the current [audit scope](docs/audits/SUPPLY_CHAIN_AUDIT.md#python-dependencies).

---

## 3. Explicit Platform & Operational Boundaries

- **Windows Virtual COM (`COMx`):** VirtRig does **not** bundle or install kernel drivers (`com0com` fails Windows 11 Secure Boot/HVCI Code 52). Users with an already-installed Microsoft-signed provider (e.g., `RahulP5/SerialLoom` via WHLK-signed `usbip-win2` + `usbser.sys`, or commercial WHQL-signed VSPs) can attach VirtRig via `transport.type: serial` or bridge via `tcp`; live Windows 11 Secure Boot COM-pair verification remains open (`D1`).
- **POSIX PTY Enumeration & Physics:** POSIX PTYs (`transport.type: pty`) are verified **Level 1** across all 7 languages (`0/7` auto-enumerated); Level 3 Linux USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) requires `dummy_hcd.ko` (omitted in cloud CI kernels, tracked in `D2`). Electrical RS-232/RS-485 timing and physical CAN bus electrical voltages/bus-off silicon are not emulated.
- **Non-Python Interop Coverage:** Verified over real TCP (C `libmodbus`, Node.js `modbus-serial`, Go `simonvetter/modbus`, Rust `tokio-modbus`, C11 POSIX), over real POSIX PTY serial across **all 7 languages** (Python `pyserial`, C11 `termios`, Rust `serialport`, Go `go.bug.st/serial`, Node.js `serialport`, C# `.NET System.IO.Ports`, Java `jSerialComm`), and over real Linux `vcan0` (`can-utils`, `python-can`).
- **Control API (`virtrig[api]`):** Proposed in `ADR-0004` and opened for community contribution in [Issue #5](https://github.com/WIKKIwk/VirtRig/issues/5); not yet implemented.
- **External Adoption:** Honest baseline as of `2026-12-09` records **3 confirmed external contributors** ([@suirindo](https://github.com/suirindo), [PR #8](https://github.com/WIKKIwk/VirtRig/pull/8) closing [#2](https://github.com/WIKKIwk/VirtRig/issues/2); [@qorud02](https://github.com/qorud02), [PR #9](https://github.com/WIKKIwk/VirtRig/pull/9) closing [#1](https://github.com/WIKKIwk/VirtRig/issues/1); [@Tarun160706](https://github.com/Tarun160706), [PR #22](https://github.com/WIKKIwk/VirtRig/pull/22) closing [#12](https://github.com/WIKKIwk/VirtRig/issues/12)), `5` external forks (including `yousseffaouzi/VirtRig`, with `@yousseffaouzi` expressing interest in [Issue #4](https://github.com/WIKKIwk/VirtRig/issues/4)), `2` stars, live **Up For Grabs** listing (`up-for-grabs/up-for-grabs.net#6604` merged, `_data/projects/virtrig.yml` live), live **CodeTriage** listing (<https://www.codetriage.com/wikkiwk/virtrig>), and `0` confirmed external production integrations (`docs/research/ADOPTION_BASELINE.md`).
