# Release Qualification & Post-Publish Verification: `v0.7.0-rc.2`

**Verification Date:** 2026-12-12  
**Release Candidate Tag:** `v0.7.0-rc.2` (PyPI `virtrig==0.7.0rc2`)  
**Release Commit:** `eaef76e7330f2b355127649100f8753d4c577afa` (with release prep `74d96ca` and Milestone 22 commits `1f11e7e`, `3da945a`, `1299e8c`)  
**Stable Release Preserved:** `v0.6.0` (`pip install virtrig` without `--pre`)  
**Decision:** **GO — Published & Verified Live**

---

## 1. Pre-Release Qualification Gates

| Release Gate | Environment / Scope | Actual Result |
| :--- | :--- | :---: |
| **Core & Optional Printing `pytest`** | macOS `arm64`, Python `3.12.13` (`--extra printing --extra printing-ipp`) | **PASS** (`212 passed, 4 skipped` in `25.67 s`) |
| **Cross-Platform CI (`#48953720005` on `eaef76e`)** | Ubuntu / macOS / Windows × Python `3.11`, `3.12`, `3.13`; Printing Extras + Linux CUPS L2/Avahi L3 + macOS CUPS L2 + Windows offline rendering; Lint & Typecheck; Audits; Clean Wheel; Docker Smoke | **PASS** (`16 / 16` `success`) |
| **Documentation Portal Verification & Deploy (`#48953697770` on `74d96ca`)** | Strict Zensical build, `4,578` internal links (`0` broken), `76` pages, `89` assets (`0` leaks), GitHub Pages deploy | **PASS** (`2 / 2` `success`) |
| **Ruff Lint & Format** | `ruff check .` & `ruff format --check .` | **PASS** (`332` files formatted, `0` issues) |
| **Mypy (CI, Extended & Isolated External Scripts)** | `mypy src tests` (`86` files), `mypy src tests examples scripts` (`120` files), isolated `app_compat` + `printing_stress_qualification.py` (`4` files) | **PASS** (`0` issues) |
| **Security & License Audits** | `scripts/audit_security.py` (OSV + leak scan) & `scripts/audit_licenses.py` | **PASS** (`0` OSV CVEs, `0` leaks, 3 direct core deps) |
| **Third-Party App Compatibility (`scripts/app_compat/run.py all --virtrig-wheel`)** | Exact `virtrig-0.7.0rc2-py3-none-any.whl` (`45d24dcc0aab`) against unmodified **Node-RED `5.0.10`** (`7.95 s`), **Home Assistant Core `2026.12.1`** (`30.02 s`), and **FUXA `v1.3.6-3098`** (`21.83 s`) | **PASS** (`3 / 3`) |
| **Isolated Packaging & Upgrades** | Core-only (`0` PIL/pypdfium2), `[printing]`, `[printing-ipp]`, `[printing,printing-ipp]`, `0.6.0 -> 0.7.0rc2`, `0.7.0rc1 -> 0.7.0rc2` | **PASS** (`6 / 6`) |

---

## 2. Publication & Artifact Checksums (`OIDC == PyPI == GitHub == SHA256SUMS.txt`)

- **PyPI OIDC Publishing Run:** [`#48954009156`](https://github.com/WIKKIwk/VirtRig/actions/runs/48954009156) (`success`, `publish_to_pypi=true` on tag `v0.7.0-rc.2`)
- **Tag Push Verification Run:** [`#48954009359`](https://github.com/WIKKIwk/VirtRig/actions/runs/48954009359) (`success`)
- **PyPI Pre-Release:** <https://pypi.org/project/virtrig/0.7.0rc2/>
- **GitHub Pre-Release:** <https://github.com/WIKKIwk/VirtRig/releases/tag/v0.7.0-rc.2> (`prerelease=true`, `make_latest=false`; `releases/latest` verified still `v0.6.0`)

| Artifact | Size | Verified SHA-256 (`Local == OIDC == PyPI == GitHub`) |
| :--- | :---: | :--- |
| `virtrig-0.7.0rc2-py3-none-any.whl` | `193,834 B` | `45d24dcc0aab8fcfd2e5979279133a34a88af91e9223206cbf6924fc800648f5` |
| `virtrig-0.7.0rc2.tar.gz` | `996,892 B` | `f09b2b30154c7f8442240099abacecfe4cc00782c6aafbda98662eb45fa67493` |

---

## 3. Post-Publication Live PyPI & Portal Acceptance (`--no-cache`)

Executed in completely fresh isolated virtual environments installing directly from live PyPI:

| # | Post-Publication Acceptance Check | Result |
| :---: | :--- | :---: |
| 1 | Default `pip install virtrig` (no `--pre`) resolves to stable `virtrig 0.6.0` | **PASS** |
| 2 | Live upgrade `virtrig[printing,printing-ipp]==0.7.0rc1` -> `0.7.0rc2` | **PASS** |
| 3 | Fresh `virtrig[printing,printing-ipp]==0.7.0rc2` CLI: `--version` (`0.7.0rc2`), `virtrig printing doctor --json`, `virtrig printing ipp --help` | **PASS** |
| 4 | Real ZPL TCP (`50×70 mm` @ `8 dpmm`): `400×560 px`, exact `50.00×70.00 mm` PDF `/MediaBox` (`FID-1`), `^GB...,W` white-erase pixel `255` (`FID-2`), `zxing-cpp` `Code128: PYPI-RC2`, `MEDIA_OUT` fault -> `FAILED` -> `READY` recovery | **PASS** |
| 5 | Real ESC/POS TCP (`80 mm` @ `203 DPI`): `DLE EOT 1` (`0x12`), `zxing-cpp` `Code128: ESC-RC2!`, cut | **PASS** |
| 6 | Upgraded `PrintJobInspectorServer`: multi-printer filter (`zpl-post (3)`, `esc-post (1)`), `zoom=100` (`width:400px`), PDF download, SVG download (`Content-Security-Policy: sandbox`) | **PASS** |
| 7 | Real live IPP 2-page A4 PDF submission (`VirtualIppPrinter` + `ipptool`): `COMPLETE`, `2` pages, `210.0×297.0 mm` | **PASS** |
| 8 | Downloaded GitHub Release wheel & sdist match `SHA256SUMS.txt` and PyPI JSON digests | **PASS** |
| 9 | Live public portal (`installation/`, `virtual-printing-lab/`, `release-notes/`) returns HTTP `200` with `0.7.0rc2` install commands | **PASS** |

---

## 4. Published Community Opportunities (Drafts 20–25)

Validated against all existing open issues (`#3`–`#7`, `#10`–`#11`, `#13`–`#21`), open PRs (`#24`–`#26`), and Milestone 21–22 code, then published with zero overlap:

- **[#27](https://github.com/WIKKIwk/VirtRig/issues/27)** (Draft 20) — InfluxData Telegraf `inputs.modbus` compatibility (`help wanted`, `testing`, `documentation`, `modbus`)
- **[#28](https://github.com/WIKKIwk/VirtRig/issues/28)** (Draft 21) — TSC TSPL / TSPL2 virtual label printer backend `tspl_printer` (`help wanted`, `enhancement`, `protocol`, `printing`)
- **[#29](https://github.com/WIKKIwk/VirtRig/issues/29)** (Draft 22) — Optional external `BinaryKits.Zpl` (.NET) reference renderer backend (`help wanted`, `enhancement`, `testing`, `printing`)
- **[#30](https://github.com/WIKKIwk/VirtRig/issues/30)** (Draft 23) — Expand Virtual Printing Lab media presets & ZPL/ESC/POS commands (`good first issue`, `help wanted`, `enhancement`, `printing`)
- **[#31](https://github.com/WIKKIwk/VirtRig/issues/31)** (Draft 24) — Windows 10/11 Microsoft IPP Class Driver & WPP verification (`help wanted`, `testing`, `documentation`, `printing`)
- **[#32](https://github.com/WIKKIwk/VirtRig/issues/32)** (Draft 25) — Cross-language IPP client interoperability & controlled mDNS/AirPrint discovery (`help wanted`, `testing`, `printing`)
