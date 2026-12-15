# VirtRig `v0.7.0-rc.3` Release Qualification Report (Pre-Publication)

- **Date:** 2026-12-15
- **Target Version:** `0.7.0rc3` (proposed Git tag: `v0.7.0-rc.3`, pre-release; **NOT YET TAGGED OR PUBLISHED**)
- **Preserved Stable Baseline:** `v0.6.0` (`virtrig==0.6.0`)
- **Superseded Pre-Release:** `v0.7.0-rc.2` (`virtrig==0.7.0rc2`, tag `eaef76e`)
- **Host Qualification Environment:** macOS `Darwin 27.3.0 arm64`, CPython `3.12.13` via `uv`, CUPS `ippeveprinter`, Node.js `v22`, InfluxData Telegraf `v1.41.0`, Prometheus Modbus Exporter `v0.5.0`

---

## 1. Included Changes Since `v0.7.0-rc.2`

1. **Merged Community Contributions (original authorship preserved):**
   - **PR `#26`** (`@exitliqllm`, merged `55248d2`, closed Issue `#16`): Zero-dependency `candump` Classical CAN & CAN FD log importer (`virtrig import-trace --format candump`), verified live on Linux `vcan0`.
   - **PR `#33`** (`@flaviomartil`, merged `dfc0bdd`, closed Issue `#30`): 4 new media presets (`58x40`, `70x100`, `2x1in`, `4x6in`), ZPL II `^GD` / `^GE` / `^FW`, ESC/POS `ESC *` bit-image graphics with bounds & SVG/PNG parity.
2. **Maintainer Hardening (Milestones 24–28):**
   - Transactional simulation lifecycle & resource ownership across TCP, PTY, serial, SocketCAN, recorder, inspector, and IPP (`tests/test_simulation_lifecycle.py`).
   - Off-loop ZPL/ESC-POS worker-thread rendering (`asyncio.to_thread`) and preflight allocation bounds (`tests/test_printing_{scheduling,bounds,lifecycle}.py`).
   - Full 39-package locked supply-chain & license audit (`scripts/audit_{licenses,security}.py`, `tests/test_supply_chain.py`) + `uv sync --locked` + SHA-pinned GitHub Actions workflows.
   - Real **InfluxData Telegraf `v1.41.0`** (`inputs.modbus`, closed Issue `#27`) and **Prometheus Modbus Exporter `v0.5.0`** (`RichiH/modbus_exporter`, Apache-2.0) compatibility suites & standalone recipes.

---

## 2. Contributor Queue Status

- **PR `#33`** (`@flaviomartil`, `fae8245`): **Merged** (`dfc0bdd`), Issue `#30` closed (`completed`).
- **PR `#34`** (`@flaviomartil`, `9b21eae`): **REQUEST CHANGES** submitted (`#6351279121`) — Mypy error (`tests/test_binarykits_backend.py:670`), `SixLabors.ImageSharp 3.1.12` (6 active NuGet/OSV CVEs + Split License 1.0), and core-package separation; excluded from `v0.7.0-rc.3`.
- **PR `#35`** (`@flaviomartil`, `d9e2f41`): **REQUEST CHANGES** submitted (`#6351279395`) — TSC TSPL2 `BITMAP` 1-bit polarity (`0`=black/`1`=white) and ignored `mode` (`0=OVERWRITE`/`1=OR`/`2=XOR`); excluded from `v0.7.0-rc.3`.
- **PR `#25`** (`@yousseffaouzi`, `e6c9f22`): Draft preserved untouched; Issue `#4` remains assigned to `@yousseffaouzi`.

---

## 3. Qualification Matrix (`virtrig==0.7.0rc3`)

| Gate | Command / Scope | Status | Evidence |
| :--- | :--- | :---: | :--- |
| Version consistency | `pyproject.toml`, `src/virtrig/__init__.py`, `uv.lock`, wheel `METADATA` | **PASS** | All aligned to `0.7.0rc3` (1-line `uv.lock` update; 0 dependency drift) |
| Ruff lint & format | `ruff check .` & `ruff format --check .` | **PASS** | `354` files, `0` errors |
| Strict Mypy (CI & Extended) | `mypy src tests` & `mypy src tests examples scripts` | **PASS** | `93` / `134` source files, `0` issues |
| Full Pytest (+ printing & IPP) | `pytest -q` (includes merged PR `#26` & `#33`) | **PASS** | **`385 passed, 5 skipped`** (`28.99s`; `5` skipped = Linux-only SocketCAN & Avahi L3 on macOS) |
| License Audit | `scripts/audit_licenses.py` | **PASS** | `39` locked packages checked, `2` notices (`pathspec` MPL-2.0 tooling, `pypdfium2`), `0` failures |
| Security & OSV Audit | `scripts/audit_security.py` | **PASS** | `0` private paths/credentials; `0` OSV advisories across `39` Python packages + `8` pinned Actions |
| Hardware Hub & Strict Docs | `generate_hardware_hub.py --check`, `zensical build --clean --strict`, `verify_docs_site.py` | **PASS** | `45` generated files, `76` HTML pages, `4578` links (`0` broken), `0` leaks |
| Wheel Hygiene & Core Deps | `uv build`, zipfile inspection | **PASS** | `67` files (`0` junk), exactly `3` direct core runtime deps (`pydantic`, `pymodbus`, `pyyaml`) |
| Clean Installs & Upgrades | Core wheel, `[printing,printing-ipp]` wheel + PR `#33` presets/shapes/`zxing-cpp`, `0.6.0 -> rc3`, `0.7.0rc2 -> rc3`, clean sdist | **PASS** | `5/5` isolated venv scenarios green (`['070RC3-OK']` decoded independently) |
| App Compat (`0.7.0rc3` wheel) | `scripts/app_compat/run.py all --virtrig-wheel` | **PASS** | **5/5 apps green:** Node-RED `7.50s`, Home Assistant Core `30.73s`, FUXA `21.74s`, Telegraf `v1.41.0` `4.93s` (`6/6`), Prometheus `modbus_exporter` `v0.5.0` `2.45s` (`3/3`) |
| Cross-Platform CI | GitHub Actions `CI` (Linux/macOS/Windows × Py 3.11–3.13 + Printing + IPP + Docker) + Docs Portal + Linux `prometheus_modbus` | **Verified on pushed commit** | See Milestone 28 final report for exact commit SHA & run URLs |

---

## 4. Artifact Checksums (Pre-Tag Local Verification)

- `virtrig-0.7.0rc3-py3-none-any.whl` (`205 KiB`): `ba9f5a5c8adea95629b5c18eebfce9338659d66a25ce54f0499a55d3a3a409c0`
- *(Note: Official PyPI & GitHub Pre-Release artifacts and `SHA256SUMS.txt` will be built cleanly from the authorized `v0.7.0-rc.3` Git tag via OIDC Trusted Publishing `.github/workflows/release.yml`.)*

---

## 5. Pre-Publication Decision

- **`v0.7.0-rc.3` Pre-Release Recommendation:** **GO** (subject to green cross-platform CI on the final `0.7.0rc3` commit and explicit maintainer authorization to push tag `v0.7.0-rc.3`).
- **`v0.7.0` Stable Release Recommendation:** **HOLD** (keep `v0.6.0` as latest stable until `v0.7.0-rc.3` pre-release validation completes and remaining external printing PR decisions are settled).
