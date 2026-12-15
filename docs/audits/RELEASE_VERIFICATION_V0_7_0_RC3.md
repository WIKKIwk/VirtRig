# VirtRig `v0.7.0-rc.3` Release Qualification & Post-Publication Verification

- **Date:** 2026-12-15
- **Published Pre-Release Version:** `0.7.0rc3` (annotated Git tag `v0.7.0-rc.3` on `996af11c2b0069cc2aca65946fd364af8d5431fc`)
- **PyPI Pre-Release:** <https://pypi.org/project/virtrig/0.7.0rc3/>
- **GitHub Pre-Release:** <https://github.com/WIKKIwk/VirtRig/releases/tag/v0.7.0-rc.3>
- **Preserved Stable Baseline:** `v0.6.0` (`virtrig==0.6.0`, `pip install virtrig` without `--pre`)
- **Superseded Pre-Release:** `v0.7.0-rc.2` (`virtrig==0.7.0rc2`, tag `eaef76e`)
- **CI & OIDC Runs:** Pre-tag CI [`#49544872234`](https://github.com/WIKKIwk/VirtRig/actions/runs/49544872234) (`16/16` `success`), Docs Portal [`#49544872060`](https://github.com/WIKKIwk/VirtRig/actions/runs/49544872060) (`2/2` `success`), Linux `prometheus_modbus` [`#49544873744`](https://github.com/WIKKIwk/VirtRig/actions/runs/49544873744) (`1/1` `success`), Tag Build [`#49548183571`](https://github.com/WIKKIwk/VirtRig/actions/runs/49548183571) (`1/1` `success`), OIDC Trusted Publishing [`#49548182645`](https://github.com/WIKKIwk/VirtRig/actions/runs/49548182645) (`2/2` `success`)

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

## 4. Published Artifact Checksums & Live Post-Publication Acceptance

Verified byte-for-byte identical across **Local == OIDC Build == PyPI == GitHub Release == `SHA256SUMS.txt`**:

- `virtrig-0.7.0rc3-py3-none-any.whl` (`210,115 B`): `ba9f5a5c8adea95629b5c18eebfce9338659d66a25ce54f0499a55d3a3a409c0`
- `virtrig-0.7.0rc3.tar.gz` (`1,196,571 B`): `a04477493b252b2be8dbec313230a7f14bf943acabe6aca40ffecce1ce545ce4`

### Live `--no-cache` PyPI Post-Publication Acceptance (`5 / 5 PASS`)
1. Default `uv pip install --no-cache virtrig` (no `--pre`) -> resolved **`virtrig 0.6.0`** (stable preserved).
2. Clean `virtrig==0.7.0rc3` core-only install -> **`virtrig 0.7.0rc3`**, `virtrig validate` green.
3. Clean `virtrig[printing,printing-ipp]==0.7.0rc3` install -> ZPL II + PR `#33` presets (`58x40`, `70x100`, `2x1in`, `4x6in`) + `^GE`/`^GD` + `zxing-cpp` decode (`PYPI-RC3`) + ESC/POS + PDFium PDF render all **PASS**.
4. Live PyPI upgrade `0.6.0 -> 0.7.0rc3` -> **`virtrig 0.7.0rc3` PASS**.
5. Live PyPI upgrade `0.7.0rc2 -> 0.7.0rc3` -> **`virtrig 0.7.0rc3` PASS**.

---

## 5. Publication Status & Stable Decision

- **`v0.7.0-rc.3` Pre-Release:** **PUBLISHED & VERIFIED** on PyPI and GitHub Pre-Releases (tag `v0.7.0-rc.3` immutable at `996af11c2b0069cc2aca65946fd364af8d5431fc`).
- **`v0.7.0` Stable Release:** **HOLD** (keep `v0.6.0` as latest stable until `v0.7.0-rc.3` community feedback and remaining external PR decisions are settled).
