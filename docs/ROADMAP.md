# Product Roadmap & MVP Scope

## 1. Milestone 1 — Core Platform & Generic TCP Vertical Slice (Completed)

- [x] Evidence-based market, competitor, pain-point, and protocol research (`docs/research/`).
- [x] Headless modular `asyncio` architecture, ADRs (`0001`–`0003`), and open-source foundations.
- [x] Generic TCP virtual device with 4 framing codecs, deterministic fault injection, CLI, Plugin SDK, and real-network integration tests.

---

## 2. Milestone 2 — Industrial Protocol Integration (Completed — `v0.2.0`)

- [x] Finalized **Apache-2.0** licensing (`LICENSE`, `NOTICE`, `pyproject.toml`, ADR-0001 Accepted).
- [x] Audited Milestone 1 and fixed 6 confirmed architectural/lifecycle/concurrency defects with regression coverage.
- [x] **Modbus TCP Virtual Device (`ModbusTcpAdapter`)** using `pymodbus` PDU codecs + `ModbusMbapFramer` (Coils, Discrete Inputs, Input/Holding Registers, FC `0x01`–`0x06`, `0x0F`, `0x10`, standard exceptions, unit IDs, read-only maps, dynamic state, independent `pymodbus` client tests).
- [x] **MT-SICS Virtual Weighing Scale (`MtSicsScaleAdapter`)** (Level 0 & Level 1 commands `I0`–`I4`, `S`, `SI`, `SIR` continuous streaming, `Z`, `ZI`, `T`, `TI`, `TA`, `TAC`, `@`, `ES`/`ET`/`EL`, precision, limits, gross/net/tare/zero).
- [x] **Unified Transport vs. Protocol Fault Injection** including true OS-level `connection_refused` (`ConnectionRefusedError`) vs. `unavailable`, plus `protocol_error` hooks.
- [x] **Extended Declarative YAML Scenarios** with `initial_states`, request-triggered hooks (`triggers`), `wait_for_event`, and built-in assertions.
- [x] **Community Adapter Contract Test Suite** (`verify_adapter_contract`), updated adapter guide, and protocol docs.
- [x] **Independent Multi-Device Reference Application** (`examples/factory_station/`) combining Modbus TCP, MT-SICS, and Generic TCP.
- [x] Reproducible startup/memory/100-device concurrency benchmarks (`scripts/benchmark.py`, `docs/BENCHMARKS.md`).

---

## 3. Milestone 3 — Public Release Readiness (Completed — `v0.3.0-rc.1`)

- [x] Built-in `pytest11` plugin (`virtrig_sync`, `virtrig_harness`, `virtrig_modbus_plc`, `virtrig_mt_sics_scale`) + `SyncSimulationHarness`.
- [x] Cross-platform CI matrix verified (Ubuntu/macOS/Windows × Python 3.11–3.13 + Docker smoke test).
- [x] Canonical Apache-2.0 license detection on GitHub, OSV security audit, wheel/sdist build verification, GitHub pre-release `v0.3.0-rc.1`, and PyPI publication (`virtrig==0.3.0rc1`).

---

## 4. Milestone 4 — Evidence-Driven Engineering & Proven Solution Integration (Completed — `v0.4.0-rc.1`)

- [x] Independent isolated PyPI `0.3.0rc1` acceptance testing (`docs/audits/PYPI_ACCEPTANCE_REPORT.md`) and remediation of all 3 discovered external-user defects (`pytest-asyncio` `Mode.STRICT` fixture compatibility, `virtrig init`, `virtrig --version`).
- [x] Evidence-based solution archaeology, live PyPI/OSV dependency audit, and explicit unsolved-problem boundaries (`docs/research/`, `docs/decisions/MILESTONE_4_DECISIONS.md`).
- [x] Typed multi-register Modbus mapping (`ABCD`/`CDAB`/`BADC`/`DCBA`) reusing `pymodbus` codecs with zero new dependencies.
- [x] Modbus RTU (`modbus_rtu` reusing `pymodbus.framer.FramerRTU`) over TCP (all platforms) and zero-dependency stdlib POSIX PTY transport (`pty`, Linux/macOS only).
- [x] Bounded JSON Lines (`.jsonl`) simulated-device traffic recording (`--record`), configurable regex/hex redaction (`--redact`), and bounded replay adapter (`protocol: replay`, including per-connection cursors and Modbus TCP Transaction ID echoing).
- [x] Published `v0.4.0-rc.1` (`virtrig==0.4.0rc1`) on GitHub and PyPI via Trusted Publishing OIDC, verified with 13/13 CI matrix and isolated PyPI acceptance suite.

---

## 5. Milestone 5 — Reliability & Real Developer Problems (Completed on `main`)

- [x] Deep stability audit with concurrency stress (`18,189 ops/s`), 25× start/stop soak (`0` FD leaks), backpressure isolation, abrupt RST recovery, and 1,000-stream framer fuzzing (`docs/audits/STABILITY_REPORT.md`, `tests/test_stability_and_stress.py`).
- [x] Fixed 4 confirmed stability defects (`state.reset()` re-initialization in Modbus & MT-SICS adapters, `DelimiterFramer` `max_frame_bytes` enforcement on delimiterless streams, `ScenarioEngine` `match_hex` beyond 64 bytes).
- [x] Verified real-world issue research (23 real GitHub issues across 7 ecosystems in `docs/research/REAL_WORLD_ISSUES.md`) and proven solution / RFC 2217 / physical capture feasibility evaluations (`docs/research/VERIFIED_SOLUTIONS.md`).
- [x] Real-world regression scenario library: 8 declarative YAML scenarios (`examples/regression_scenarios/`), `docs/REGRESSION_SCENARIOS.md`, and independent-client suite (`tests/test_real_world_regressions.py`).
- [x] Zero-dependency authorized `tshark -T json` capture importer (`import_tshark_json` / `virtrig import-trace`) with resource caps and redaction.
- [x] Refreshed community `docs/CONTRIBUTION_OPPORTUNITIES.md` removing obsolete items and detailing 7 evidence-backed beginner/intermediate tasks.

---

## 6. Milestone 6 — Production Reliability & Community Adoption (Completed — `v0.5.0-rc.1`)

- [x] Extended stress ramp (`50/100/250/500` clients) + **genuine 60-minute continuous soak** (`3,286,620` ops, `0` errors, `fd_delta=0`, flat steady-state heap) in `scripts/soak_benchmark.py` and `docs/audits/EXTENDED_STABILITY_REPORT.md`.
- [x] Independent manufacturing batching & dosing integration example (`examples/manufacturing_batcher/`, zero VirtRig imports, retries, commit-drop duplicate prevention, 6 business invariants).
- [x] Community contribution audit & 7 ready-to-review contributor issue specifications (`docs/issues/`).
- [x] Evidence-based language-independent Control API architecture proposal (`docs/CONTROL_API_PROPOSAL.md`, `ADR-0004`) for optional `virtrig[api]` (`starlette` + `uvicorn`, localhost-only, OpenAPI 3.1, bounded SSE).
- [x] Prepared `v0.5.0-rc.1` release notes, clean wheel/sdist build checks, and `docs/audits/RELEASE_READINESS_V0_5_0_RC1.md`.

---

## 7. Milestone 7 — Public Adoption, Community Growth & Cross-Platform Reliability (Completed)

- [x] Published `v0.5.0-rc.1` (`virtrig==0.5.0rc1`) on PyPI via Trusted Publishing OIDC and GitHub Pre-Release, verified in clean external virtual environments (`docs/audits/RELEASE_VERIFICATION_V0_5_0_RC1.md`).
- [x] Reviewed and published 7 genuine contributor issues on GitHub (`#1`–`#7`), reserved for external contributors.
- [x] Audited contributor onboarding via fresh external clone and fixed documentation gaps (`CONTRIBUTING.md`, `docs/TUTORIAL_FIRST_ADAPTER.md`, `docs/CONTRIBUTING_PROFILES.md`, `docs/PLUGIN_DEVELOPMENT.md`).
- [x] Extended reliability verification to real Linux (`ubuntu-latest`, `3.23M` ops) and Windows (`windows-latest`, `11.37M` ops) 60-minute continuous soaks + 50/100/250/500-client stress ramps (`docs/audits/CROSS_PLATFORM_RELIABILITY.md`).
- [x] Executed independent cross-language interoperability tests over real TCP using C (`libmodbus 3.1.11`), Node.js (`modbus-serial 8.0.25`), Go (`simonvetter/modbus v1.6.4`), Rust (`tokio-modbus 0.17.0`), and C11 POSIX (`docs/audits/INDEPENDENT_INTEROPERABILITY.md`).
- [x] Researched developer adoption opportunities (`docs/research/ADOPTION_OPPORTUNITIES.md`), improved `README.md` & practical example docs, and recorded an honest public adoption baseline (`docs/research/ADOPTION_BASELINE.md`).

---

## 8. Milestone 8 — Stable Release `v0.5.0` & Community Support (Completed)

- [x] Closed Linux `glibc 2.43` `VmRSS` investigation (`--no-tracemalloc` soak Run `#47791616532` observed flat `VmRSS` with `+4 KiB` net across min 4–10) and verified real Windows 64-bit Working Set RSS (`33.1–34.2 MiB`) and kernel handles (`handle_delta = 0` on 50–500 ramp, `-1` post-soak).
- [x] Audited `virtrig==0.5.0rc1` as a first-time PyPI developer and fixed 5 confirmed defects (`REL-1`–`REL-5`: deep `virtrig validate`, strict `extra="forbid"`, piped `READY` flushing, clean CLI error reporting, `SyncSimulationHarness` thread safety & parity).
- [x] Published `docs/audits/STABLE_RELEASE_READINESS.md`, added `README.md` Troubleshooting and `CONTRIBUTING.md` single-test commands, and updated the honest adoption baseline (`@suirindo` PR `#8` merged, Issues `#1` and `#3`–`#7` preserved open).
- [x] Published first stable release **`v0.5.0`** (`virtrig==0.5.0`) on GitHub Releases and PyPI via Trusted Publishing (`#47800757620`), verified clean `pip install virtrig` (without `--pre`), upgrades from `0.4.0rc1`/`0.5.0rc1`, and identical SHA-256 checksums (`docs/audits/RELEASE_VERIFICATION_V0_5_0.md`).

---

## 9. Milestone 9 — Universal Virtual Hardware Ecosystem Foundation (Completed on `main`)

- [x] Conducted live solution archaeology across Serial, USB, Network, Bluetooth, HID, CAN, GPIO/I2C/SPI, and Industrial virtualization ecosystems (verifying upstream repos, versions, licenses, privileges, driver-signing constraints, and EOL status).
- [x] Created the structured **Virtual Hardware Knowledge Base** (`docs/hardware/`) with cross-platform `COMPATIBILITY_MATRIX.md`, `SOLUTION_REGISTRY.md`, `SECURITY_AND_PRIVILEGES.md`, category guides, and bundled machine-readable `src/virtrig/hardware/catalog.json`.
- [x] Evaluated unified Virtual Hardware Provider architecture and prioritized implementation roadmap in `docs/decisions/ADR-0005-virtual-hardware-provider-architecture.md`.
- [x] Audited transparent virtual serial communication with unmodified `pyserial`, `pymodbus` `ModbusSerialClient`, C11 `termios`, and Node.js clients; fixed `PosixPtyTransport` non-symlink overwrite and startup FD-leak defects with real-OS regression tests (`tests/test_transparent_serial.py`).
- [x] Implemented read-only, zero-dependency `virtrig hardware list`, `virtrig hardware doctor`, and `virtrig hardware show <id>` diagnostics (`src/virtrig/hardware/`).

---

## 10. Milestone 10 — Transparent Port Virtualization & Hardware Discovery (Completed on `main`)

- [x] **P0 — Automatic Virtual Serial Port Discovery (`docs/research/TRANSPARENT_PORT_DISCOVERY.md`):** Audited upstream source code of `pyserial`, Node.js `@serialport/bindings-cpp`, Rust `serialport-rs`, `.NET System.IO.Ports`, and Java `jSerialComm`, establishing explicit Level 1 / Level 2 / Level 3 capability classifications without monkey-patching enumeration APIs.
- [x] **P0 — Windows Native Virtual COM Archaeology (`docs/research/WINDOWS_VIRTUAL_COM_PROVIDERS.md`):** Audited `com0com` and GitHub forks, Microsoft `VirtualSerial2` (`UMDF 2`), WHLK-signed `vadimgrn/usbip-win2` (`v.0.9.8.1`), emerging `RahulP5/SerialLoom` (`v0.5.0` MIT via `usbip-win2` + `usbser.sys`), and commercial VSPs; implemented zero-dependency `SerialPortTransport` (`transport.type: serial`) to attach safely to existing user-configured OS serial / Windows COM ports.
- [x] **P1 — Linux SocketCAN `vcan` Integration (`docs/research/SOCKETCAN_INTEGRATION.md`, `src/virtrig/transport/socketcan.py`):** Implemented zero-dependency `SocketCanTransport` (`socket.AF_CAN`, Classical CAN + CAN FD + `CAN_RAW_FILTER`, physical CAN refusal guardrail) and verified live on Linux `vcan0` against `can-utils` (`cansend`/`candump`) and `python-can 4.6.1` (CI Run `#47833091933`).
- [x] **P2 — USB & Bluetooth Feasibility Proposals:** Updated `docs/hardware/USB.md` and `docs/hardware/BLUETOOTH.md` with unmodified-app discovery analysis (`dummy_hcd`, `FunctionFS`, `USB/IP`, `umockdev`, `usbip-win2`, `Bumble`, BlueZ `/dev/vhci`, `bluez-peripheral`) without implementing custom drivers or stacks.
- [x] **Unified Provider Catalog v2 & 6-State `hardware doctor`:** Extended `src/virtrig/hardware/catalog.json` to schema `2.0` (`35` providers, all 14 structured metadata fields, `--level` filter) and upgraded `virtrig hardware doctor` to distinguish `verified_in_environment`, `available`, `installed`, `missing_prerequisite`, `documented`, and `unsupported`.
- [x] **7-Language Transparent Serial Interoperability (`docs/audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md`):** Verified independent zero-VirtRig-import clients in Python (`pyserial 3.5`), C11 (`termios`), Rust (`serialport 4.10.1`), Go (`go.bug.st/serial v1.8.0`), Node.js (`serialport 13.0.0`), C# (`.NET System.IO.Ports 8.0.0`), and Java (`jSerialComm 2.11.0`) across Linux CI (`#47833091933`) and macOS `arm64`.
- [x] **Community Boundaries Preserved:** Kept open GitHub Issues `#3`–`#7` untouched and staged 4 evidence-backed Milestone 10 contributor drafts (`D1`–`D4`) locally in `docs/CONTRIBUTION_OPPORTUNITIES.md`.

---

## 11. Milestone 11 — Community Growth & Developer Adoption (Completed on `main`)

- [x] Audited developer search demand, primary-source hardware testing pain points, and contributor discovery platforms (`docs/research/DEVELOPER_DEMAND_RESEARCH.md`, `CONTRIBUTOR_DISCOVERY_PLATFORMS.md`, `COMMUNITY_GROWTH_STRATEGY.md`, refreshed `ADOPTION_BASELINE.md`).
- [x] Prepared submission-ready Up For Grabs listing draft (`docs/submissions/up-for-grabs-virtrig.yml` & `UP_FOR_GRABS_PR_DRAFT.md`, awaiting maintainer approval; honestly documented `goodfirstissue.dev` `>= 10` contributors prerequisite).
- [x] Authored **12 reviewed contribution issue drafts** (`docs/issues/08`–`19`: 4 Beginner, 5 Intermediate, 3 Advanced) across 12+ language/domain tracks while preserving open GitHub Issues `#3`–`#7` and `@suirindo`/`@qorud02` attributions.
- [x] Created and verified **3 practical technical tutorials** (`docs/tutorials/`, `examples/tutorials/`, `tests/test_tutorials.py`, wired into `.github/workflows/interop.yml` for live Linux `vcan0` verification) with concise maintainer-reviewable community summaries.
- [x] Upgraded `README.md` (5-tier Capability Maturity Matrix + accurate search terminology), `CONTRIBUTING.md` (zero-core-edit tracks, hardware catalog instructions, review SLA), `pyproject.toml` keywords, `docs/GITHUB_METADATA.md`, and `.github/` templates.

---

## 12. Milestone 12 — Community Launch & `v0.6.0-rc.1` Publication (Completed)

- [x] Published all 12 reviewed multi-language contribution opportunities on GitHub as Issues `#10`–`#21` (`17` total open issues including `6` `good first issue` tickets; `#3`–`#7` preserved untouched).
- [x] Updated GitHub repository topics (`18 / 20`, adding `serial-port`, `virtual-serial-port`, `socketcan`, `can-bus`, `plc`, `pytest`).
- [x] Published Up For Grabs project listing ([`up-for-grabs/up-for-grabs.net#6604`](https://github.com/up-for-grabs/up-for-grabs.net/pull/6604), **merged**, live `HTTP 200`) and verified live **CodeTriage** listing (<https://www.codetriage.com/wikkiwk/virtrig>, `HTTP 200`).
- [x] Hardened `SerialPortTransport` (`V06-1` 64-bit `CreateFileW` prototypes & `V06-2` `CancelIoEx` teardown), aligned `release.yml` `mypy` scope (`05fdc54`), published **`v0.6.0-rc.1`** on PyPI (`virtrig==0.6.0rc1`) and GitHub Pre-Release while preserving `v0.5.0` as stable, and passed isolated post-publish install/upgrade verification (`docs/audits/RELEASE_VERIFICATION_V0_6_0_RC1.md`).

---

## 13. Milestone 13 — VirtRig Hardware Hub & Public Documentation Portal (Completed & Deployed)

- [x] Compared Zensical, MkDocs/Material, Sphinx/Furo, VitePress, and Docusaurus (`docs/research/DOCUMENTATION_PLATFORM_COMPARISON.md`) and adopted **Zensical** (`ADR-0006`) in an isolated `[dependency-groups] docs` group (zero core dependency impact).
- [x] Built automated single-source-of-truth Hardware Hub generator (`scripts/generate_hardware_hub.py`) rendering `8` category pages, `35` provider pages, and a static multi-facet client-side filter from `src/virtrig/hardware/catalog.json` with explicit 5-tier maturity separation.
- [x] Authored curated developer documentation under `docs/portal/` covering Getting Started, Stable (`v0.5.0`) vs. Pre-Release (`v0.6.0-rc.1`) Installation, 8 Verified Device Recipes, Protocols, Transports, Fault Injection, Replay, `pytest`, SDK, CLI, Cross-Language Examples, ERP/MES Adoption Plan (`docs/research/INDUSTRIAL_ERP_MES_INTEGRATION_PLAN.md`), Contributor/Hardware Hub Guide, Architecture, Security, Release Notes, and Deployment.
- [x] Enabled GitHub Pages (`build_type: workflow`, HTTPS enforced) and deployed the verified static portal live at <https://wikkiwk.github.io/VirtRig/> via least-privilege `.github/workflows/docs.yml` (`actions/configure-pages@v6`, `actions/upload-pages-artifact@v5`, `actions/deploy-pages@v5`, Run `#47968041226`), independently verified across all 77 live HTTPS URLs/assets (`35` provider pages, `8` recipes, `0` leaks) and Desktop (`1280×800`) + Mobile (`390×844`) browser QA, and linked from the GitHub repository website field and `README.md`.

---

## 14. Milestone 14 — Stable `v0.6.0` Release & Organic Developer Adoption (Completed)

- [x] **Runtime/SDK Validation Parity (`f72e111`):** Enforced strict validation inside `SerialPortTransport`, `SocketCanTransport`, `pack_can_filters`, `PosixPtyTransport`, and `ComponentRegistry` so CLI (`validate`/`run`/`scenario`), runtime, and Python SDK share a single validation boundary (`+21` parity regression tests, `150 passed, 2 skipped`).
- [x] **Published Stable `v0.6.0` (`fa1409d`):** Passed `13/13` CI (`#47973499059`), `2/2` Interop (`#47973498863`), and `2/2` Docs & Pages (`#47973499044`), published `virtrig==0.6.0` via PyPI OIDC (`#47973850066`) with `Documentation = https://wikkiwk.github.io/VirtRig/`, published GitHub `Latest` release with byte-identical `SHA256SUMS.txt`, and passed isolated `pip install virtrig` (no `--pre`) and `0.5.0`/`0.6.0rc1` → `0.6.0` upgrade verification (`docs/audits/RELEASE_VERIFICATION_V0_6_0.md`).
- [x] **Search Discoverability & GSC Preparation (`docs/audits/SEARCH_DISCOVERABILITY_REPORT.md`):** Audited live HTTPS portal against Google Search Central & RFC 9309, resolved `73/73` duplicate meta descriptions with unique front matter & catalog-generated descriptions (enforced in `scripts/verify_docs_site.py`), and documented exact manual Google Search Console URL-prefix verification steps.
- [x] **Organic Adoption Strategy & Portal Synchronization:** Authored `docs/research/ORGANIC_ADOPTION_STRATEGY.md` (5 unposted, community-specific technical drafts), synchronized all portal pages, Hardware Hub, CI recipes, `README.md`, `STATUS.md`, and `ADOPTION_BASELINE.md` to `v0.6.0` while preserving all 16 open community issues and contributor attributions.

---

## 15. Milestone 15 — Real-World Application Compatibility (Completed)

- [x] **Real-World Industrial Application Survey (`docs/research/REAL_WORLD_APPLICATIONS.md`):** Audited 11 maintained open-source industrial/automation applications (Node-RED, Home Assistant Core, FUXA, Telegraf, Prometheus `modbus_exporter`, ThingsBoard Gateway, `mbpoll`, `cantools`/`can-utils`, Serial Studio, `tio`, openHAB) with live versions, licenses, and verified upstream GitHub issue evidence.
- [x] **Unmodified Third-Party Application Verification (`docs/audits/APPLICATION_COMPATIBILITY_REPORT.md`):** Independently executed **Node-RED `5.0.10`** (`node-red-contrib-modbus@5.62.1` + `node-red-node-serialport@2.1.1`), **Home Assistant Core `2026.12.1`** (`homeassistant.components.modbus`), and **FUXA `v1.3.6-3098`** (`modbus-serial@8.0.19`) against **published PyPI `virtrig==0.6.0`** with zero source-code edits, zero VirtRig imports, and zero monkey-patching across `16 / 16` live scenarios (Modbus TCP, Modbus RTU over POSIX PTY, MT-SICS over POSIX PTY, live state changes, bidirectional writes, `drop_response`, forced disconnects, and automatic reconnection).
- [x] **Evidence-Driven Gap Analysis & Hardware Hub Extension (`docs/portal/hardware-hub/applications.md`):** Classified 7 observed real-world integration nuances by root cause (application vs. OS vs. configuration alignment; zero VirtRig protocol defects uncovered), published reproducible application integration recipes in the Hardware Hub, and staged local draft `docs/issues/20-intermediate-telegraf-modbus-app-compat.md` while preserving all 16 open community issues.

---

## 16. Milestone 16 — Reproducible Application Testing (Completed)

- [x] **Milestone 15 Evidence Audit & Documentation Corrections (`docs/audits/APPLICATION_COMPATIBILITY_REPORT.md`, `docs/portal/hardware-hub/applications.md`):** Audited prior findings, distinguished full server execution (Node-RED, FUXA) from headless Core component execution (Home Assistant Core), removed unverified Linux claims pending CI dispatch, and documented omitted upstream pins (`modbus-connection[tmodbus]==4.12.8` and FUXA `modbus-serial@8.0.19`).
- [x] **Isolated Version-Pinned Automated Suites (`scripts/app_compat/`):** Built `python3 scripts/app_compat/run.py {nodered|homeassistant|fuxa|all}` testing published PyPI `virtrig==0.6.0` with readiness/state polling, bidirectional writes, timeout/outage fault injection, stale-value/`unavailable` detection, full end-to-end Node-RED LF (`\n`) MT-SICS PTY verification, and clean process/symlink teardown (`9 / 9` repeated passes, `0` flakes).
- [x] **Manual Least-Privilege CI Workflow (`.github/workflows/app-compat.yml`):** Added a separate `workflow_dispatch` matrix workflow (`permissions: contents: read`, `timeout-minutes: 20`, resource telemetry, sanitized artifacts) keeping routine contributor PR checks fast.

---

## 17. Milestone 17 — Virtual Printing Lab (Completed)

- [x] **Printer Ecosystem & Renderer Research (`docs/research/PRINTER_ECOSYSTEM_RESEARCH.md`, `docs/research/PRINT_RENDERER_COMPARISON.md`, `ADR-0007`):** Separated command languages, document formats, raster formats, transports, and job-management protocols; audited permissive vs. copyleft renderers; selected zero-core-bloat optional extra `virtrig[printing]` (`pillow`, `python-barcode`, `segno`, `zxing-cpp`).
- [x] **Optional Printing Subsystem MVP (`src/virtrig/printing/`, `tests/test_virtual_printing.py`):** Implemented stateful `zpl_printer` (ZPL II subset -> PNG/PDF/SVG) and `escpos_printer` (Epson ESC/POS subset -> continuous roll PNG/PDF + `DLE EOT 1..4`), physical media presets (`30x20`–`A4`, `203`/`300`/`600` DPI), independent `zxing-cpp` decoding across 6 symbologies, explicit clipping & unsupported-command diagnostics, security bounds, bounded `PrintJobStore`, `PrintAssertions`, and read-only loopback `PrintJobInspectorServer`.
- [x] **Industrial Demos, External Client Interop, & Hardware Hub (`examples/printing/`, `docs/portal/hardware-hub/virtual-printing-lab.md`, `docs/audits/PRINT_RENDERING_VERIFICATION_REPORT.md`):** Verified synthetic `50x70 mm` ERP label & `80 mm` POS receipt workflows, unmodified `python-escpos==3.1` & `simple-zpl2==0.3.0` TCP interop, rendering benchmarks, golden reference PNGs, and 3 local contributor drafts (`docs/issues/21`–`23`) while preserving Issue #11 and Issue #5 untouched.

---

## 18. Milestone 19 — Driverless Virtual Network Printing (Completed)

- [x] **Driverless IPP Ecosystem Research & Architecture (`docs/research/DRIVERLESS_PRINTING_ECOSYSTEM.md`, `docs/decisions/ADR-0008-driverless-ipp-virtual-printing.md`):** Audited IPP (`RFC 8010/8011`), IPP Everywhere (`PWG 5100.14`), CUPS `ippeveprinter`, PWG `ippsample`, `PAPPL`, `LPrint`, OpenPrinting Printer Applications, PWG Raster (`PWG 5102.4`), DNS-SD/mDNS discovery, and L1/L2/L3 OS compatibility boundaries; selected upstream Apache-2.0 CUPS `ippeveprinter` + optional `virtrig[printing-ipp]` (`pillow`, `pypdfium2`) with zero core dependency additions.
- [x] **Isolated Virtual IPP Printer & Physical Document Renderer (`src/virtrig/printing/ipp.py`, `document_renderer.py`, `_render_worker.py`, `media.py`):** Added `letter`/`legal` presets and PWG 5101.1 media keyword parsing, loopback-only `-n localhost -r off --no-web-forms` `VirtualIppPrinter` supervisor with generated PPD media support (`A4`, `A5`, `Letter`, `Legal`, custom), process-isolated PDFium/Pillow/PWG-Raster rendering with hard size/page/pixel/timeout bounds (safely rejecting `application/postscript`), fault & outage simulation/recovery, and seamless `PrintJobStore` / `PrintAssertions` / `PrintJobInspectorServer` reuse.
- [x] **Independent Interop, Verification Report & Hardware Hub (`tests/test_ipp_virtual_printing.py`, `examples/printing/ipp_document_workflow.py`, `docs/audits/DRIVERLESS_PRINTING_VERIFICATION_REPORT.md`, `docs/portal/hardware-hub/virtual-printing-lab.md`):** Verified live L1 interop against CUPS `v2.3.4` `ipptool` (`get-printer-attributes.test`, `create-job.test`, `Print-Job`, `Cancel-Job`, fault/outage recovery) and `pyipp==0.17.2`, verified `33 / 33` repeated test passes (`0` flakes, `0` orphan processes), generated synthetic 3-page reference PDF & portal previews, and preserved all community-reserved issues (`#5`, `#11`) and local drafts (`docs/issues/21`–`23`).

---

## 19. Milestone 20 — `v0.7.0-rc.1` Release Qualification & Publication (Completed)

- [x] **Printing Stress & Reliability Qualification (`scripts/printing_stress_qualification.py`, `tests/test_printing_reliability_and_security.py`, `docs/audits/PRINTING_RELIABILITY_REPORT.md`):** Executed `1,000` ZPL + `1,000` ESC/POS + `100` multi-page IPP PDF jobs + mixed concurrent + start/stop/recovery cycles (`fd_delta = 0`, `0` orphans, `0` spool leftovers) and regression-tested `1420fd7`/`6274213` disconnect races.
- [x] **Security Qualification (`docs/audits/PRINTING_SECURITY_AUDIT.md`):** Audited all printing subsystems, remediated `SEC-P1`–`SEC-P6`, and documented explicit subprocess vs. kernel-sandbox boundaries.
- [x] **Backward Compatibility & Third-Party App Qualification:** Verified `v0.6.0 -> 0.7.0rc1` upgrade, all existing YAML profiles, and unmodified Node-RED `5.0.10`, Home Assistant Core `2026.12.1`, and FUXA `v1.3.6-3098` suites against the exact `0.7.0rc1` wheel (`3/3` PASS).
- [x] **Cross-Platform CI, Tag `v0.7.0-rc.1`, OIDC Publication & Post-Publish PyPI Acceptance (`docs/audits/RELEASE_VERIFICATION_V0_7_0_RC1.md`):** Passed `16/16` CI (`#48709873009`), `2/2` Docs (`#48709872829`), published `virtrig==0.7.0rc1` via PyPI OIDC (`#48710185997`) and GitHub Pre-Release `v0.7.0-rc.1` with verified SHA-256 checksums while preserving `v0.6.0` as `Latest` stable, and passed `7/7` isolated live PyPI acceptance checks.

---

## 20. Milestone 21 — Native Printer Discovery & OS Integration (Completed on `main`)

- [x] **Native OS Printing Research & Capability Model (`docs/research/NATIVE_PRINTER_INTEGRATION.md`):** Audited Linux CUPS (`lpadmin -m everywhere`, `pdftopdf`, Avahi), macOS CUPS/Bonjour/AirPrint (`_universal._sub._ipp._tcp`), Windows inbox Microsoft IPP Class Driver / WPP, PAPPL, and L1/L2/L3 capability boundaries.
- [x] **Safe OS Integration Helpers, Dual Opt-In mDNS Gate & CLI Ergonomics (`src/virtrig/printing/os_integration.py`, `src/virtrig/cli.py`, `ce8c7e1`):** Added `CupsQueueManager` (overwrite refusal, guaranteed `lpadmin -x` cleanup), `detect_os_printing_capabilities()`, `virtrig printing doctor|ipp`, dual opt-in `enable_mdns` + `allow_network_discovery` guardrail, and exact floating-point PPD media geometry fixing macOS CUPS `Validate-Job` `media-col` matching.
- [x] **Live Disposable OS L2/L3 Verification, Audit & Drafts (`tests/test_native_os_printing.py`, `docs/audits/OS_PRINTING_COMPATIBILITY_REPORT.md`, `docs/issues/24`–`25`):** Verified live Linux CUPS L2 + Avahi L3 and macOS CUPS L2 (including OS-pipeline barcode & QR preservation decoded by `zxing-cpp`) in CI Run `#48712669512` (`16/16`), updated Virtual Printing Lab docs, and staged Drafts `24`–`25` while preserving Drafts `20`–`23` and all open community issues/PRs.

---

## 21. Milestone 22 — Print Rendering Fidelity & Developer Experience (Completed on `main`)

- [x] **Independent Geometry Audit & Fidelity Fixes (`FID-1`–`FID-6`, `DX-3`):** Measured raw PNG ink bboxes, scanline barcode run-widths, and `pypdfium2` `/MediaBox` geometry independently; fixed native `dpmm` PDF/PNG resolution (`0.0000 mm` drift), ZPL `^GB`/`^GC` white-erase (`W`), `0`-dot ZPL 1D barcode `^FO`/`^FT` positioning, pixel-accurate `^FB` wrapping, `^A` horizontal width scaling, ESC/POS barcode/QR/bitmap clipping diagnostics, and `orientation` forwarding on `media_preset`.
- [x] **Manufacturer-Specific Matrix & Synthetic Industrial Label Suite (`docs/audits/PRINT_RENDERING_FIDELITY_REPORT.md`, `tests/test_printing_fidelity_and_inspector.py`):** Documented model-specific specs for Zebra ZD421/ZT411, Epson TM-T88VII/TM-T20III, TSC TE200/TE300, Xprinter XP-420B/XP-80T, Godex G500/G530, and Brother TD-4420DN; verified `50×70`, `40×30`, `100×150`, rotated landscape, multi-copy, and tight-boundary/invalid synthetic labels with `zxing-cpp`.
- [x] **Print Job Inspector Usability & Security Upgrade (`src/virtrig/printing/inspector.py`):** Added multi-printer filter, zoom (`Fit`/`50%`/`100%`/`150%`/`200%`), multi-page pagination, physical geometry header, PNG/PDF/SVG/JSON export endpoints (`sandbox` CSP on SVG), bounded 4 KiB inline ZPL/hex preview, and XSS regression coverage while keeping zero JS frameworks and strict loopback read-only isolation (preserving Issue `#5`).
- [x] **First-Time DX Audit, Publication-Ready Drafts `20`–`25`, & `v0.7.0-rc.2` Readiness:** Audited clean `v0.7.0rc1` onboarding (`2.16 s`, 4 steps), upgraded local contributor drafts `21`–`25` to full publication-ready specifications (preserving Draft `22` `BinaryKits.Zpl` and active PRs `#24`/`#25`/`#26`), and prepared `v0.7.0-rc.2` GO/NO-GO release readiness report (`GO` for `rc.2` pre-release upon maintainer authorization; `HOLD` on `v0.7.0` final).

---

## 22. Milestone 23 — `v0.7.0-rc.2` Publication & Community Expansion (Completed)

- [x] **Release Qualification & App Compatibility (`docs/releases/v0.7.0-rc.2.md`, `docs/audits/RELEASE_VERIFICATION_V0_7_0_RC2.md`):** Passed `16/16` cross-platform CI (`#48953720005` on `eaef76e`), `2/2` Docs Portal (`#48953697770`), `3/3` third-party app compatibility suites (Node-RED `5.0.10`, Home Assistant Core `2026.12.1`, FUXA `v1.3.6-3098`) against the exact `0.7.0rc2` wheel, and `6/6` isolated install/upgrade checks (`0.6.0`/`0.7.0rc1` → `0.7.0rc2`).
- [x] **PyPI OIDC & GitHub Pre-Release `v0.7.0-rc.2` Publication:** Published `virtrig==0.7.0rc2` via OIDC Trusted Publishing (`#48954009156`) and GitHub Pre-Release `v0.7.0-rc.2` with byte-identical `SHA256SUMS.txt` while preserving `v0.6.0` as `Latest` stable; passed `9/9` live `--no-cache` post-publish PyPI & portal acceptance checks.
- [x] **Community Expansion (`#27`–`#32`):** Validated and published all 6 staged drafts (`20`–`25`) as non-duplicative GitHub issues (`#27`–`#32`, bringing total open community issues to `22`, including `6` `good first issue` tickets) and synchronized `docs/issues/README.md`, `docs/CONTRIBUTION_OPPORTUNITIES.md`, and the Hardware Hub contributor guide.

---

## 23. Milestones 24 and 25 — Independent audit and simulation reliability

- [x] Reproduce the cancelled startup leak and other maintainer defects on
  `d6b7e4c`. Document the [lifecycle contract](ARCHITECTURE.md#4-simulation-lifecycle-and-ownership)
  for startup, partial acquisition, failure, cancellation, shutdown and restart.
- [x] Verify TCP, PTY, serial, recorder, printer and worker ownership with
  [controlled faults and cross-platform stress](audits/SIMULATION_LIFECYCLE_RELIABILITY_REPORT.md).
  Account for every soak worker and distinguish connection bursts from sustained traffic.
- [x] Expand the [dependency audit](audits/SUPPLY_CHAIN_AUDIT.md), update
  affected test tooling, pin workflow actions and run the three application
  suites on Linux with both stable and development builds.
- [x] Qualify [PR #26](https://github.com/WIKKIwk/VirtRig/pull/26) with
  can-utils and SocketCAN on a disposable Linux bus. Give the authors of
  PRs #33–#35 reproducible feedback and coordinate overlapping interest on
  [issue #30](https://github.com/WIKKIwk/VirtRig/issues/30#issuecomment-7657237463).

---

## 24. Milestone 26 · Contributor integration and protocol fidelity

- [x] Integrate [#26](https://github.com/WIKKIwk/VirtRig/pull/26) after live
  Linux qualification and document how replay keys treat interface identity.
- [x] Measure ZPL and ESC/POS responsiveness, correct final-item clipping and
  pending byte accounting, and verify standard QR symbols independently.
- [x] Qualify the printing proposals separately and together, reproduce the
  community SVG findings and compare TCP bursts with plain socket controls.
  See the [Milestone 26 audit](audits/M26_CONTRIBUTOR_INTEGRATION_AND_PROTOCOL_FIDELITY.md).

---

## 25. Milestone 27 · Handover, Contributor Qualification, Telegraf Integration & `v0.7.0-rc.3` Readiness (Completed on `main`)

- [x] Synchronized cleanly to `origin/main` (`8b9e515`) preserving all Milestone 24–26 lifecycle, concurrency, printing, CAN, and supply-chain hardening fixes (`133` targeted regressions green).
- [x] Independently qualified [PR #33](https://github.com/WIKKIwk/VirtRig/pull/33) (`fae8245`, **GO**), [PR #34](https://github.com/WIKKIwk/VirtRig/pull/34) (`9b21eae`, **REQUEST CHANGES**: mypy line 670 + `ImageSharp 3.1.12` CVEs/Split License), and [PR #35](https://github.com/WIKKIwk/VirtRig/pull/35) (`d9e2f41`, **REQUEST CHANGES**: TSPL2 `BITMAP` polarity & `mode` `0/1/2`) in isolated worktrees individually and combined.
- [x] Implemented real, SHA-256-verified **InfluxData Telegraf `v1.41.0`** (`inputs.modbus`) compatibility suite (`scripts/app_compat/telegraf/`, `examples/app_compat/telegraf/`, `.github/workflows/app-compat.yml`), verified `3/3 PASS` against both published `virtrig==0.6.0` and the checkout wheel, alongside Node-RED, Home Assistant Core, and FUXA.
- [x] Published [Milestone 27 Audit & Release Readiness Report](audits/M27_PRINTING_CONTRIBUTOR_AND_RELEASE_READINESS.md) assessing `v0.7.0-rc.3` readiness and maintaining `HOLD` on `v0.7.0` stable.

---

## 26. Milestone 28 · Contributor Integration, Prometheus Exporter & `v0.7.0-rc.3` Qualification (Completed on `main`)

- [x] Merged [PR #33](https://github.com/WIKKIwk/VirtRig/pull/33) (`dfc0bdd`, closing [#30](https://github.com/WIKKIwk/VirtRig/issues/30)) preserving original contributor authorship; submitted evidence-backed `REQUEST CHANGES` reviews on [PR #34](https://github.com/WIKKIwk/VirtRig/pull/34) and [PR #35](https://github.com/WIKKIwk/VirtRig/pull/35); preserved [PR #25](https://github.com/WIKKIwk/VirtRig/pull/25) draft & [#4](https://github.com/WIKKIwk/VirtRig/issues/4); closed [#27](https://github.com/WIKKIwk/VirtRig/issues/27) with verified Telegraf CI links.
- [x] Added real SHA-256-verified **Prometheus Modbus Exporter `v0.5.0`** (`RichiH/modbus_exporter`, Apache-2.0) compatibility suite (`scripts/app_compat/prometheus_modbus/`, `examples/app_compat/prometheus_modbus/`, `.github/workflows/app-compat.yml`), expanding the verified third-party compatibility matrix to **5 unmodified applications**.
- [x] Prepared and qualified **`0.7.0rc3`** (`CHANGELOG.md`, `docs/releases/v0.7.0-rc.3.md`, `docs/audits/RELEASE_VERIFICATION_V0_7_0_RC3.md`, exact wheel/sdist builds, `5/5` clean install/upgrade paths, and `5/5` app-compat suites against `virtrig==0.7.0rc3`).

---

## 27. Milestone 29 · `v0.7.0-rc.3` Publication, Contributor Requalification & Thermal Printing CLI (Completed)

- [x] Published annotated tag `v0.7.0-rc.3` (`996af11`), PyPI `virtrig==0.7.0rc3` via OIDC Trusted Publishing (`#49548182645`), and GitHub Pre-Release `v0.7.0-rc.3` with byte-for-byte SHA-256 parity and `5/5` live `--no-cache` PyPI install/upgrade acceptance tests while preserving `v0.6.0` as stable `Latest`.
- [x] Requalified [PR #35](https://github.com/WIKKIwk/VirtRig/pull/35) (`6261ed3` -> `ae3b390`, `16/16` CI `#49549840598`, `APPROVED` `#6351990681`) and [PR #34](https://github.com/WIKKIwk/VirtRig/pull/34) (`a3a743b`, converted to Draft by contributor `#7736335864` pending upstream `ImageSharp` resolution).
- [x] Added `virtrig printing thermal` and `virtrig printing render` CLI ergonomics (`8f2bf84`, CI `#49550405743` `16/16`) without overlapping any open community issue.

---

## 28. Milestone 30 · TSPL/TSPL2 Integration & Unified Printing CLI (Completed on `main`)

- [x] Merged [PR #35](https://github.com/WIKKIwk/VirtRig/pull/35) (`d38947e`, closing [#28](https://github.com/WIKKIwk/VirtRig/issues/28)) preserving `@flaviomartil`'s original commit authorship after isolated pre-merge verification on `8f2bf84` (`432 passed, 5 skipped`).
- [x] Extended `virtrig printing thermal` and `virtrig printing render` to a unified 3-protocol interface (`--protocol zpl|escpos|tspl` + `--max-job-bytes`), updated `PrintJobInspectorServer` `.tspl` raw download extension, added reproducible synthetic samples (`examples/printing/cli_samples/`), and verified all 3 protocols across `203`/`300`/`600` DPI, `8`/`12`/`24` `dpmm`, PNG/PDF/SVG, `zxing-cpp` barcode/QR decoding, live TCP + inspector, and core-only safety (`tests/test_printing_cli.py`: `23 passed`).
- [x] Preserved `v0.7.0-rc.3` (`996af11`) immutable and clearly separated published `0.7.0rc3` features from post-RC3 `main` changes in all CLI and Virtual Printing Lab documentation.

---

## 29. Milestone 31 · Green CI, PR `#36`/`#25` Qualification, Independent Printing Interop & `v0.7.0-rc.4` Readiness (Completed on `main`)

- [x] Confirmed `main` CI `#49568259693` macOS cancellation was runner capacity exhaustion and restored green `16/16` CI via rerun (attempt 2).
- [x] Independently audited, tested (`447 passed, 5 skipped`, real PyModbus `FramerType.RTU` + `CDAB` + `RO` FC6/FC16), approved CI (`#50487776862` `16/16`), and submitted `APPROVED` review (`#6435843194`) on [PR #36](https://github.com/WIKKIwk/VirtRig/pull/36) (`@Abolfazlrwm`); re-qualified [PR #25](https://github.com/WIKKIwk/VirtRig/pull/25) (`@yousseffaouzi`) against `main` (`447 passed, 5 skipped`) and politely clarified its remaining `draft: true` state (`#7903807889`); preserved [PR #34](https://github.com/WIKKIwk/VirtRig/pull/34) on Draft/HOLD.
- [x] Built and verified the independent 3-client printing interoperability suite (`simple-zpl2==0.3.0`, `python-escpos==3.1`, Rust `tspl2==0.3.0` — all MIT, `0` OSV CVEs) with captured fixtures, cross-OS font-free golden visual regression, fragmented streams, malformed diagnostics, concurrency/limits, and disconnect recovery (`64a6c2e`, `tests/test_printing_interoperability.py`, `docs/audits/PRINTING_INTEROPERABILITY_REPORT.md`).
- [x] Qualified `v0.7.0-rc.4` (`d31f75c`, CI [`#50745452480`](https://github.com/WIKKIwk/VirtRig/actions/runs/50745452480) `16/16`, Docs [`#50745452557`](https://github.com/WIKKIwk/VirtRig/actions/runs/50745452557) `2/2`).

---

## 30. Milestone 32 · PR `#36` Integration, Printing Hardening & Final `v0.7.0-rc.4` Qualification (Completed on `main`)

- [x] Merged [PR #36](https://github.com/WIKKIwk/VirtRig/pull/36) (`a7f058a`, closing [#3](https://github.com/WIKKIwk/VirtRig/issues/3)) preserving `@Abolfazlrwm`'s original commit authorship (`46e3828`) after isolated pre-merge requalification on `d31f75c` (`455 passed, 5 skipped`).
- [x] Fixed silent malformed/truncated ZPL `^GF` handling (`286a136`, explicit `MALFORMED_GF` diagnostics), expanded `tests/test_printing_interoperability.py` (`13/13 passed`: 1-byte TCP binary fragmentation, malformed binary payloads, copy limits, 36-client concurrent burst), and re-verified live `simple-zpl2`, `python-escpos`, and Rust `tspl2` (`3/3 PASS`) plus `450`-job 3-protocol benchmark (`184.7 jobs/s`, `FD delta=0`).
- [x] Rebuilt and re-qualified final `v0.7.0-rc.4` artifacts (`9d17237`, CI [`#50749538776`](https://github.com/WIKKIwk/VirtRig/actions/runs/50749538776) `16/16`, Docs [`#50749538719`](https://github.com/WIKKIwk/VirtRig/actions/runs/50749538719) `2/2`).

---

## 31. Milestone 33 · `v0.7.0-rc.4` Publication, Public Verification, ZPL `^GFA` RLE & Stable `v0.7.0` Readiness (Completed)

- [x] Published annotated tag `v0.7.0-rc.4` (`9d17237`), PyPI `virtrig==0.7.0rc4` via OIDC Trusted Publishing ([`#50753340001`](https://github.com/WIKKIwk/VirtRig/actions/runs/50753340001) `2/2`), and GitHub Pre-Release `v0.7.0-rc.4` with byte-for-byte SHA-256 parity (`Local == OIDC == PyPI == GitHub == SHA256SUMS.txt`), `6/6` live `--no-cache` PyPI install/upgrade checks, `5/5` third-party app suites, and `3/3` live independent printing clients while preserving `v0.6.0` as stable `Latest`.
- [x] Implemented bounded Zebra ZPL II `^GFA` RLE decompression (`d214ed6`, `tests/test_zpl_gfa_rle.py`, golden fixture) as a post-RC4 improvement on `main` with decompression-bomb protection (`GF_DECOMPRESSION_LIMIT`) and explicit `:Z64:`/`:B64:` diagnostics.
- [x] Published [Stable `v0.7.0` Release Readiness Assessment](audits/STABLE_V0_7_0_READINESS.md) confirming zero technical/security blockers while maintaining **HOLD** pending RC4 soak and explicit maintainer release approval.

## 32. Milestone 34 · PR `#25` Integration, ZPL `:Z64:`/`:B64:` & `~DG`/`^XG`, and Protocol Status/Fault Simulation (Completed on `main`)

- [x] Merged [PR #25](https://github.com/WIKKIwk/VirtRig/pull/25) (`b3b01db`, closing [#4](https://github.com/WIKKIwk/VirtRig/issues/4)) preserving `@yousseffaouzi`'s original commit authorship (`e6c9f22`) after isolated pre-merge qualification (`466 passed, 5 skipped`, independent `pymodbus` FC3/FC4/FC6/FC16 verification, post-merge CI [`#50792437821`](https://github.com/WIKKIwk/VirtRig/actions/runs/50792437821) `16/16`).
- [x] Implemented official Zebra ZPL II `:Z64:`/`:B64:` decoding (CRC-16-CCITT + bounded streaming zlib), RAM-only bounded `ZplGraphicStore` (`~DG`/`^XG` with `mx`/`my` `1..10`, cross-connection persistence, deterministic cleanup), and live protocol status/fault-recovery handling across ZPL (`~HS`/`~HI`/`~PP`/`~PS`/`~JA`), TSPL (`<ESC>!?`), and ESC/POS (`DLE ENQ 1/2`) (`a631f09`, `tests/test_zpl_zb64_and_stored_graphics.py`, `tests/test_printing_status_and_workloads.py`).
- [x] Verified identical before/after performance benchmarks (`FD delta = 0`, `task delta = 0`), fresh wheel/sdist build, `477 passed, 5 skipped`, `5/5` unmodified industrial app suites, `3/3` live independent printing clients, `0` OSV advisories, and updated [Stable `v0.7.0` Release Readiness Assessment](audits/STABLE_V0_7_0_READINESS.md).

## 33. Milestone 35 · Green macOS CI, Post-RC4 Audit, 1-Hour Mixed-Protocol Soak & `v0.7.0-rc.5` Qualification (Completed — Release On HOLD)

- [x] Restored fully green `16/16` macOS CI on [`#50794364750`](https://github.com/WIKKIwk/VirtRig/actions/runs/50794364750) (attempt 4), confirming attempts 1–3 were GitHub hosted `macOS arm64` runner capacity cancellations (`steps: 0`).
- [x] Fixed three post-RC4 audit findings (`7bfde5a`): `ZplPrinterAdapter` concurrent `~DG` vs. render race (`_render_lock` + `ZplGraphicStore.revision`), multi-line wrapped MIME Base64 `~DG` framing, and truncated zlib (`not decomp.eof`) / lowercase `:z64:` handling.
- [x] Built reproducible [`scripts/mixed_protocol_soak.py`](../scripts/mixed_protocol_soak.py), verified RC4 vs. RC5 throughput gain (`432.15 -> 464.65 ops/s`, `-6.52 MB` peak RSS), and completed a genuine 1-hour (`3,600.639 s`) mixed-protocol soak (`1,508,509` ops, `0` errors, `23/23` fault/recovery & isolation cycles, `FD/task delta = 0`).
- [x] Prepared and qualified `0.7.0rc5` (`479 passed, 5 skipped`, `6/6` clean installs/upgrades, `5/5` industrial apps, `3/3` printing clients); caught freshly disclosed upstream **`GHSA-rr9w-vmjp-9cg9` (`CVE-2026-137940`)** on optional `pillow==13.0.0` via unweakened `scripts/audit_security.py` and placed both `v0.7.0-rc.5` and stable `v0.7.0` on **HOLD** (`docs/audits/RELEASE_VERIFICATION_V0_7_0_RC5.md`).

## 34. Milestone 36 · RC4 `CVE-2026-137940` Security Audit, Pillow Hardening & 7-Device MES Packaging Line (Completed — RC5 On HOLD)

- [x] Completed empirical static & dynamic security impact audit of `CVE-2026-137940` (`GHSA-rr9w-vmjp-9cg9`) against published PyPI `virtrig==0.7.0rc4` (`docs/audits/SECURITY_ASSESSMENT_RC4_CVE_2026_137940.md`), confirming `0%` core exposure, `0` transitive references to `PIL.ImageMath` across all optional dependencies, and preparing draft user mitigation guidance for maintainer approval.
- [x] Enforced strict `formats=["PNG"]`/`["JPEG"]` Pillow decoder allowlists (`8e3cfa2`) eliminating MIME-spoofed TIFF decoding across `document_renderer.py`, `barcodes.py`, and `testing.py`, and mapped ZPL `~HS` `OFFLINE` and `PAPER_JAM`/`MARK_SENSOR_ERROR` flags.
- [x] Built runnable 7-device ERP/MES packaging & dispatch line example (`5e85bce`, `examples/mes_packaging_line/`, `tests/test_mes_packaging_line.py`) exercising deterministic jitter, partial responses, disconnect/offline/online recovery, multi-label copies, and cross-device isolation (`483 passed, 5 skipped`, `5/5` industrial apps, `3/3` printing clients, `0` FD/task leaks).

## 35. Milestone 37 · Controlled Performance Investigation, Advanced IPP Simulation & Cross-Language Thermal Interop (Completed — RC5 On HOLD)

- [x] Conducted controlled 10× alternating A/B (`n=20` trials) and `60 s` sustained benchmarks comparing M35 (`7c49f10`) vs. M36 (`42d8155`) in isolated Git worktrees (`docs/audits/PERFORMANCE_INVESTIGATION_M35_M36_M37.md`), proving no code regression (`-1.88%` median, overlapping 95% CIs, identical `2.801` vs. `2.817 ms/op`, M36 `+14.1%` in 60s sustained) and completing a genuine 1-hour M37 soak (`1,510,703` ops, `419.56 ops/s`, `0` errors, `23/23` fault/isolation cycles, peak RSS `63.55 MB`, `FD/task delta = 0`).
- [x] Implemented cross-platform RFC 8010/8011 `VirtualIppServer` (`891ad5c`, `src/virtrig/printing/ipp_server.py`, `tests/test_ipp_advanced.py`) with multi-document jobs (`Create-Job` + `Send-Document` + `Close-Job`), concurrent bounded queues (`server-error-busy`), live fault states, cancellation during submission & mid-rendering, abrupt disconnect recovery, official CUPS `ipptool` validation, optional `--with-ipp` MES dispatch manifest workflow, and CUPS `ippeveprinter` hook `SIGTERM` hardening (`a5a9bba`).
- [x] Built and executed pure-stdlib **Go**, **Java**, and **C#/.NET** thermal printing clients (`c87b229`, `a928b52`, `examples/cross_language/`, `scripts/cross_lang_printing_interop.py`, `docs/audits/CROSS_LANGUAGE_PRINTING_INTEROP_M37.md`) verified live on Ubuntu CI (`#51000356110`, `MAE = 0.0` cross-language parity, `zxing-cpp` barcodes, fault/pause/interrupted recovery, `FD/task delta = 0`) while preserving Issue `#32` (IPP/mDNS) and keeping `v0.7.0-rc.5` / stable `v0.7.0` on **HOLD** pending upstream Pillow `> 13.0.0`.

## 36. Milestone 38 · Deep `VirtualIppServer` Hardening, TSPL2 Shapes/`DMATRIX`, 3-OS Cross-Language Interop & Controlled M36/M37/M38 Qualification (Completed — RC5 On HOLD)

- [x] Verified M37 macOS CI `#51011740069` cancellations via GitHub check-run annotations (`steps=0`, `macOS arm64` runner capacity exhaustion); M38 CI [`#51044021035`](https://github.com/WIKKIwk/VirtRig/actions/runs/51044021035) attempt 2 passed **15/16** jobs including all **4/4 `macos-latest`**, **4/4 `ubuntu-latest`**, and **4/4 `windows-latest`** jobs (only `Dependency & License Audit` fails on external `pillow==13.0.0` `GHSA-rr9w-vmjp-9cg9`).
- [x] Independently audited `VirtualIppServer` against RFC 8010/8011 and resolved **8 confirmed defects (`IPP-DEF-1`–`IPP-DEF-8`)** (`9275bf5`, `docs/audits/VIRTUAL_IPP_SERVER_HARDENING_M38.md`) covering recursive collections, HTTP smuggling/slowloris/connection caps, RFC 8011 validation, `cancel_event`-driven PDFium subprocess termination (`0.359 ms` median cancel turnaround), concurrent fault recovery, terminal raw-PDF RAM release, and ABBA deadlock elimination.
- [x] Implemented official TSC TSPL2 `CIRCLE`, `ELLIPSE`, `DIAGONAL`, and `DMATRIX` across PNG/SVG/PDF (`7e94bc8`, `tests/test_tspl_extended_fidelity.py`, font-free golden PNG `MAE = 0.0`, `zxing-cpp` decoding).
- [x] Extended pure-stdlib Go, Java, and C#/.NET thermal clients with TSPL shapes/`DMATRIX` and `refused-check` outage/reconnect recovery, verifying live on 3 OS runners (`#51044018550`: `ubuntu-latest` `3/3`, `windows-latest` `3/3`, `macos-latest` `2/2` with missing `go` explicitly reported; `MAE = 0.0`, `0` leaks) while preserving Issue `#32`.
- [x] Completed controlled 10× alternating 3-way benchmark (`M36 42d8155` vs. `M37 47dd014` vs. `M38 5135056`, paired throughput medians within `±0.75%`, residual thermal uncertainty honestly reported), dedicated IPP multi-doc/cancellation benchmarks, genuine 1-hour M38 soak (`1,486,944` ops, `412.96 ops/s`, `0` errors, `23/23` fault/isolation cycles, `fd_delta = 0`, `task_delta = 0`), `500 passed, 5 skipped`, `5/5` clean installs/upgrades, and `5/5` industrial app suites (`docs/audits/PERFORMANCE_INVESTIGATION_M36_M37_M38.md`). Kept `v0.7.0-rc.5` & stable `v0.7.0` on **HOLD** pending PyPI Pillow `> 13.0.0`.

## 37. Milestone 39 · Native IPP Builtin CLI, IPP Benchmark Integrity, ESC/POS & ZPL Fidelity & Isolated Linux M36–M39 Qualification (Completed — RC5 On HOLD)

- [x] Verified M38 macOS CI `#51059385385` cancellations (`steps=0`, `macOS arm64` runner capacity exhaustion); pinned `actions/setup-go@d8cbb8045d7f43706b9177cceb36c1f91a6644d5` (`v7.1.0`, `Go 1.26.12`, `0` OSV CVEs) with `--require-all` across Linux, macOS, and Windows (`4e0f9c7`); fixed a real post-await fault-clobbering race in `TsplPrinterAdapter`/`ZplPrinterAdapter` (`22f35c3`) and passed **9/9** compiled Go/Java/.NET clients across all 3 OSes (`#51225882296`, `MAE = 0.0`, `0` leaks).
- [x] Audited M38 IPP benchmark arithmetic, promoted [`scripts/ipp_workload_benchmark.py`](../scripts/ipp_workload_benchmark.py) with `pypdfium2` fixture checks and `validate_ipp_benchmark_accounting` assertions (`daf82d5`), transparently corrected `VIRTUAL_IPP_SERVER_HARDENING_M38.md`, and verified both `[2, 1]` (`72`/`36` pages) and symmetric `[3, 3]` (`144`/`72` pages) workloads on macOS and Linux.
- [x] Exposed cross-platform `VirtualIppServer` via `virtrig printing ipp --backend builtin` (`7a6263c`, `2e9c1f6`, `263e84b`, `examples/printing/ipp_builtin_cli_demo.py`, `tests/test_printing_cli.py`) supporting A4/A5/Letter/Legal + custom `--width-mm`/`--height-mm`, queue/resource limits, subprocess isolation toggle, `--out-dir`, `--inspector`, and clean `SIGINT`/`SIGTERM` shutdown while preserving `--backend cups`.
- [x] Expanded ESC/POS (`ESC t` 11 codepages + unknown warnings, `ESC 2`/`ESC 3 n` spacing, `ESC G` double-strike, `GS H 1/3`, `GS v 0` modes `0..3`, right-aligned bitmaps) and ZPL II (`^GF`/`^XG` vector SVG parity, rotated/reversed SVG text) with cross-OS font-free golden fixtures (`7c3e34f`, `tests/test_zpl_escpos_fidelity_m39.py`).
- [x] Executed isolated Linux (`ubuntu-latest`, AMD EPYC 9V74) 10-block balanced M36–M39 comparison (`7248359`, `#51226597244`, `docs/audits/PERFORMANCE_INVESTIGATION_M36_M39_LINUX.md`) narrowing paired 95% CIs to `[-0.67%, +1.02%]` (`60 s` spread `< 0.85%`), completed genuine 1-hour (`3,600.669 s`) M39 soak (`1,531,267` ops, `425.27 ops/s`, `0` errors, `23/23` fault/isolation cycles, `fd_delta = 0`, `task_delta = 0`), and kept `v0.7.0-rc.5` & stable `v0.7.0` on **HOLD** pending PyPI Pillow `> 13.0.0`.

## 38. Milestone 40 · Memory Optimization, Declarative IPP, Windows Interop & Industrial Fidelity (Completed — RC5 On HOLD)

- [x] Investigated the M38 (`67.42 MB`) vs. M39 (`77.59 MB`) 1-hour RSS gap via `tracemalloc` (`0` retained objects, identical `3.75–3.78 MB` Python heap) and alternating worktree runs, proving no leak or M39 regression, then fixed four genuine native allocation hotspots (`4e34d77`: dynamic ESC/POS scratch canvas, globally bounded FreeType `_FONT_POOL`, explicit PIL intermediate `.close()`, and scanline `Image.frombytes` 1D barcodes).
- [x] Verified **10/10 paired Linux CI blocks** (`#51247996999`, AMD EPYC 7763): M40 achieved **`+13.64%`** throughput (`226.55 -> 257.43 ops/s`), **`-7.76%`** CPU/op, **`-34.81%`** Peak RSS (`109.35 -> 71.19 MB`), **`-36.55%`** Final RSS (`109.29 -> 69.24 MB`), `60 s` sustained **`-44.3%`** private USS (`101.25 -> 56.39 MB`), and a genuine 1-hour (`3,600.653 s`) M40 soak at **`57.36 MB` Peak / `56.00 MB` Final RSS** (`-26.1%` vs. M39, `1,518,000` ops, `0` errors, `23/23` fault/isolation cycles, `fd_delta = 0`, `task_delta = 0`).
- [x] Integrated `VirtualIppServer` declaratively as `protocol: ipp_server` (`e9d7859`, `091aabb`, `fbea69f`, `examples/printing/ipp_server_profile.yaml`, 8-device `examples/mes_packaging_line/profile_with_ipp.yaml`, `tests/test_declarative_ipp_device.py`) with startup rollback, store isolation, live fault sync, and Windows concurrency fixes (`docs/audits/MILESTONE_40_MEMORY_IPP_AND_FIDELITY_REPORT.md`).
- [x] Verified `virtrig printing ipp --backend builtin` live on `windows-latest` (`#51254626458`) via an independent PowerShell / .NET `HttpClient` RFC 8010/8011 client (`d3fd3a3`, `8756388`, `scripts/interop/windows_ipp_interop.ps1`) across discovery, multi-doc/multi-page, A4/A5/Letter/Legal/custom PNG verification, cancel+recovery, `4/4` concurrent jobs, and isolated-render graceful shutdown (`rc=0`), preserving Issues `#31` and `#32`.
- [x] Expanded ESC/POS (`ESC *` modes `1`/`33`, `ESC $`, `GS L`, zero-gap multi-band stitching, `23` `ESC t` codepages) and ZPL II (`^TB` wrapped/clipped/rotated text blocks across PNG/SVG/PDF, GS1-128 `^BC` modes `D`/`U` + FNC1 verified by `zxing-cpp` as `GS1`/`]C1`) with two font-free golden fixtures (`f499008`, `tests/test_zpl_escpos_fidelity_m40.py`), **9/9** 3-OS Go/Java/.NET interop (`#51250483847`), **5/5** external industrial apps (`#51248009474`), and kept `v0.7.0-rc.5` & stable `v0.7.0` on **HOLD** pending upstream PyPI Pillow `> 13.0.0`.

## 39. Next recommended steps

- [ ] **Resolve Upstream Pillow `GHSA-rr9w-vmjp-9cg9` Blocker:** Update `pillow` in `uv.lock` as soon as upstream publishes a patched PyPI release (`> 13.0.0` containing `python-pillow/Pillow#10641`), confirm `16/16` CI including `Dependency & License Audit`, and request maintainer approval for `v0.7.0-rc.5` / stable `v0.7.0`.
- [ ] **Keep [PR #34](https://github.com/WIKKIwk/VirtRig/pull/34) in Draft/HOLD** until upstream `SixLabors.ImageSharp 3.x` CVE and Split License blockers are resolved.
- [ ] **Milestone 41 Engineering Priorities (Non-Blocking):** Add optional `ipp_server` support to `PrintJobInspectorServer` multi-device YAML startup, expand ZPL II `^A@`/UTF-8 `^CI28` shaping and TSPL2 `BLOCK`/`REVERSE` fidelity, add declarative `ipp_server` load/cancellation scenarios to `scripts/mixed_protocol_soak.py`, and monitor GitHub hosted `macos-latest` runner availability without weakening the CI matrix.
- [ ] **Register Google Search Console Property:** Follow `docs/audits/SEARCH_DISCOVERABILITY_REPORT.md` §4 to verify `https://wikkiwk.github.io/VirtRig/` via `docs/portal/google<token>.html` and submit `sitemap.xml`.
