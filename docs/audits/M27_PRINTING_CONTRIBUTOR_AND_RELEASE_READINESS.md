# Milestone 27 — Handover, Contributor Qualification, Telegraf Integration & `v0.7.0-rc.3` Readiness

- **Date:** 2026-12-15
- **Baseline Synchronized:** `8b9e51545035cc39d2df241c92fd6db7a5f1a88d` (`origin/main`)
- **Host Environment:** macOS `Darwin 27.3.0 arm64` (Apple Silicon), CPython `3.12.13` via `uv`, CUPS `ippeveprinter`, Node.js `v22`, InfluxData Telegraf `v1.41.0`
- **Published Releases Preserved Untouched:** Stable `v0.6.0` (`virtrig==0.6.0`), Pre-release `v0.7.0-rc.2` (`virtrig==0.7.0rc2`)

---

## 1. Safe Handover & Context Recovery

- Local workspace started clean on `d6b7e4c` (`0` ahead, `48` behind `origin/main`, `0` stashes, `0` untracked files, `0` local unpushed commits).
- Executed `git fetch origin --prune` and `git pull --ff-only origin main` to **`8b9e51545035cc39d2df241c92fd6db7a5f1a88d`**.
- External handover archives (`M24`/`M25`/`M26` folders and `VirtRig-M24..26.zip`) were not present on this host; full Milestone 24–26 context was recovered directly from Git history (`d6b7e4c..8b9e515`), `STATUS.md`, `docs/audits/M26_CONTRIBUTOR_INTEGRATION_AND_PROTOCOL_FIDELITY.md`, `docs/audits/SIMULATION_LIFECYCLE_RELIABILITY_REPORT.md`, and `docs/audits/SUPPLY_CHAIN_AUDIT.md`.
- All Milestone 24–26 hardening fixes (PR `#26` candump importer, transactional lifecycle & ownership, off-loop ZPL/ESC-POS worker rendering, supply-chain audit, and locked `uv` / pinned-SHA CI workflows) were preserved intact and regression-verified (`133 passed in 1.86s`).

---

## 2. Independent External Contributor Qualification

All contributor PRs were audited in full diff inspection before execution and tested in isolated temporary worktrees (removed cleanly afterward) against `8b9e51545035cc39d2df241c92fd6db7a5f1a88d`. No external PR was merged, closed, commented on, modified, or had its CI workflow approved.

| PR | Author | Issue | Exact Head SHA | State / CI | Independent Verdict | Summary |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| `#24` | `@kartikbhai23` | `#4` | `42bc457ecf12a55690f3ac9de5f5e7c025b9ff34` | Closed (not merged) | **N/A (Closed)** | Preserved closed; code not copied. |
| `#25` | `@yousseffaouzi` | `#4` | `e6c9f2267694809f1e7e79535d0c48ff3265d321` | Open **Draft** (CI `48364952405` success) | **HOLD (Draft)** | Issue `#4` remains assigned to `@yousseffaouzi`; awaiting contributor ready-for-review. |
| `#26` | `@exitliqllm` | `#16` | `c237b9d9e621c541b392d831cf3319626f85d53a` | Merged (`55248d2`) | **Merged / Verified** | Zero regressions (`tests/test_recording_and_replay.py` green). |
| `#33` | `@flaviomartil` | `#30` | `fae8245a3345b2e61ada7151d4de22e8f9b4cb5d` | Open, **APPROVED** (`#6325516961`), CI `49223568064` (16/16) & Docs `49223568076` success | **GO (Merge Ready)** | Clean auto-merge onto `8b9e515`; Ruff/format PASS, Mypy (`93` files) PASS, `124` focused + `385 passed, 5 skipped` full pytest PASS, strict `zensical` build PASS, core-only import PASS. |
| `#34` | `@flaviomartil` | `#29` | `9b21eae481dcccbc2ba5c11f266b498cb043cc13` | Open, CI `49338829535` `action_required` | **REQUEST CHANGES / HOLD** | Process-group ownership (`timeout`/`early_exit`/`cancel`: `0` surviving parents/grandchildren, `0` leaked threads) and pre-draw budgets verified locally (`26 passed, 2 skipped`; live `.NET 8` UNAVAILABLE on this host). **Blockers:** (1) CI-scope `mypy src tests` fails at `tests/test_binarykits_backend.py:670` (`Popen[bytes]` vs `Popen[str]`); (2) `packages.lock.json` pins transitive `SixLabors.ImageSharp 3.1.12` (Six Labors Split License 1.0 + **6 active OSV advisories: 4 HIGH, 2 MODERATE** — `CVE-2026-106110`, `CVE-2026-106113`, `CVE-2026-106115`, `CVE-2026-106118`, `CVE-2026-106114`, `CVE-2026-106116`) while exporting `BinaryKitsZplBackend` from `src/virtrig/printing/__init__.py`. |
| `#35` | `@flaviomartil` | `#28` | `d9e2f41be451196db14d752d87bb0637d82d6fdc` | Open, CI `49453850106` `action_required` | **REQUEST CHANGES / HOLD** | Clean fast-forward on `8b9e515`; Ruff/Mypy (`95` files) PASS; `118` printing tests PASS; all 6 prior M26 review items & off-loop worker-thread rendering (`5` event-loop ticks during heavy render + safe cancellation) confirmed fixed. **New TSC TSPL/TSPL2 spec blockers:** (1) `BITMAP` bit polarity in `backends.py:856-867` is inverted (`1`=black instead of official TSC TSPL2 `0`=black, `1`=white: `0x00` renders blank `None` and `0xFF` renders solid black); (2) `BITMAP` composition `mode` (`0=OVERWRITE`, `1=OR`, `2=XOR`) is accepted by parser and silently ignored by renderer (always executes `OR`, failing to erase on `OVERWRITE` or invert on `XOR`). |

Combined worktree integration (`8b9e515` + `#33` + `#35` + `#34`) merged cleanly with zero git conflicts, passing Ruff and `447 passed, 7 skipped` pytest, and failing only on PR `#34`'s mypy error at `tests/test_binarykits_backend.py:670`.

---

## 3. Real InfluxData Telegraf `inputs.modbus` Integration (Issue `#27`)

Confirmed Issue `#27` was open with zero assignees and zero contributor comments. Implemented a full, unmodified, SHA-256-verified InfluxData Telegraf `v1.41.0` (`MIT`) integration:

- **Harness & Manifest:** `scripts/app_compat/telegraf/manifest.json` (`darwin_arm64`, `darwin_amd64`, `linux_amd64`, `linux_arm64` official InfluxData checksums), `scripts/app_compat/telegraf/test_telegraf.py`, wired into `scripts/app_compat/run.py` and `.github/workflows/app-compat.yml`.
- **Standalone User Recipe:** `examples/app_compat/telegraf/{virtrig_modbus_plc.yaml,telegraf_modbus.conf,README.md}` — verified end-to-end emitting exact InfluxDB line protocol (`batch_count=1234i,delta_temp=-125i,temp_abcd=23.75,voltage_cdab=415.25`, `valve_open=true`, `door_closed=true`).
- **Repeated-Run Reliability:**
  - Against published PyPI `virtrig==0.6.0`: **`3 / 3 PASS`** (`5.01s`–`6.06s`, median `5.03s`, `6/6` tests per run, `0` flakes, `0` orphan processes).
  - Against checkout wheel (`e46dc91c0078...`): **`3 / 3 PASS`** (`4.85s`–`5.41s`, median `5.00s`, `6/6` tests per run).
- **Verified Scenarios:** `UINT16`, signed `INT16`, `FLOAT32` (`ABCD`/`CDAB`/`BADC`/`DCBA`), Coils, Discrete Inputs, live updates; `optimization = "max_insert"` vs `"none"` on strict sparse vs contiguous maps; `delay` (> timeout) + `drop_response` Transaction-ID alignment recovery (confirmed Telegraf `v1.41.0` redials on `i/o timeout`, preventing shifted registers); forced disconnect + `connection_refused` automatic reconnect; concurrent multi-instance polling; and Modbus RTU over real POSIX PTY (`file://<symlink>`) with clean symlink teardown.

---

## 4. Full Local Verification Matrix

| Check | Scope / Command | Status | Result |
| :--- | :--- | :---: | :--- |
| Ruff lint & format | `ruff check .` & `ruff format --check .` | **PASS** | `350` files formatted, `0` errors |
| Strict Mypy (CI) | `mypy src tests` | **PASS** | `93` source files, `0` issues |
| Strict Mypy (Extended) | `mypy src tests examples scripts` | **PASS** | `133` source files, `0` issues |
| Full Pytest (+ printing & IPP) | `pytest -q` | **PASS** | `343 passed, 5 skipped` (`30.59s`; `5` skipped = Linux-only SocketCAN & Linux Avahi L3 on macOS) |
| Targeted M24–M26 Regressions | `test_recording_and_replay`, `test_simulation_lifecycle`, `test_printing_{scheduling,bounds,lifecycle}`, `test_supply_chain` | **PASS** | `133 passed in 1.86s`, `0` orphans |
| License Audit | `scripts/audit_licenses.py` | **PASS** | `39` locked packages checked, `2` notices (`pathspec` MPL-2.0 tooling, `pypdfium2` BSD/Apache), `0` failures |
| Security & OSV Audit | `scripts/audit_security.py` | **PASS** | `0` private paths/credentials; `0` OSV advisories across `39` Python packages + `8` pinned Actions |
| Hardware Hub & Strict Docs | `generate_hardware_hub.py --check`, `zensical build --clean --strict`, `verify_docs_site.py` | **PASS** | `76` HTML pages, `4578` internal links (`0` broken), `0` leaks |
| Wheel/sdist & Clean Upgrade | `uv build`, clean venv `0.6.0 -> checkout wheel` | **PASS** | `3` direct core deps (`pydantic`, `pymodbus`, `pyyaml`), `67` wheel files (`0` junk), upgrade + CLI smoke green |
| App Compat (Checkout Wheel) | `telegraf` (`3x`), `nodered` (`1x`), `homeassistant` (`1x`), `fuxa` (`1x`) | **PASS** | Telegraf `3/3` (`4.85s–5.41s`), Node-RED `1/1` (`6.39s`), Home Assistant `1/1` (`30.03s`), FUXA `1/1` (`21.26s`) |
| Linux SocketCAN / Windows CI | Native macOS host limitation | **UNAVAILABLE LOCALLY** | Verified via GitHub Actions cross-platform matrix after push |

---

## 5. `v0.7.0-rc.3` Release Readiness & `v0.7.0` Stable Hold

- **Current Version Discrepancy Observed:** `pyproject.toml` still declares `version = "0.7.0rc2"` (matching the already-published `v0.7.0-rc.2` tag `eaef76e`) while `main` carries `48+` subsequent commits (PR `#26`, simulation lifecycle & ownership hardening, off-loop ZPL/ESC-POS worker rendering, supply-chain audit, and real Telegraf `v1.41.0` integration). `CHANGELOG.md` `[Unreleased]` is currently empty and must be populated before tagging `v0.7.0-rc.3`.
- **`v0.7.0-rc.3` Pre-Release Readiness:** **CONDITIONALLY READY (GO after 3 maintainer steps):**
  1. Decide whether to merge already-approved **PR `#33`** (`fae8245`, `GO`) before cutting `v0.7.0-rc.3` (recommended: clean, low-risk, additive printing presets & shapes).
  2. Bump `pyproject.toml` (`version = "0.7.0rc3"`), refresh `uv.lock`, populate `CHANGELOG.md` `[0.7.0-rc.3]` and `docs/releases/v0.7.0-rc.3.md`, and run cross-platform CI + wheel/sdist SHA-256 verification on the exact `0.7.0rc3` commit.
  3. Authorize tag `v0.7.0-rc.3` & OIDC PyPI pre-release publication (`virtrig==0.7.0rc3`).
- **`v0.7.0` Stable Release Verdict:** **HOLD.** Retain `v0.6.0` as the latest stable release until `v0.7.0-rc.3` is published and qualified across all platforms, PR `#35` (TSPL2 `BITMAP` polarity/mode) and PR `#34` (mypy + `ImageSharp` CVE/Split-License governance) are resolved or explicitly deferred to `v0.7.x` / `v0.8.0`, and external pre-release feedback is collected.
