# Prototype an optional BLE GATT virtualization plugin (`virtrig[bluetooth]`) using Google Bumble

**Difficulty:** Advanced  
**Target Expertise:** Python (`asyncio`), Bluetooth LE / GATT, Embedded Systems, Plugin Architecture  
**Recommended GitHub Labels:** `help wanted`, `enhancement`, `architecture`, `protocol`

---

## Actual Developer Problem
Developers building Bluetooth Low Energy (BLE) client applications with libraries such as Python's `bleak` (`2,588+` stars) struggle to run automated integration tests in CI without physical BLE peripherals or privileged Linux BlueZ HCI dongles. In `hbldh/bleak#207` (*"Unit Testing w/ Devices"*) and subsequent PRs, the `bleak` community converged on **Google Bumble** (`google/bumble`, Apache-2.0) and **RootCanal** / Linux `vhci` as the primary software virtual BLE stack. However, developers still lack a declarative YAML-driven virtual BLE GATT device profile runner with deterministic fault injection (disconnects, delayed notifications, malformed characteristic values) integrated into VirtRig's plugin ecosystem.

## Evidence and Verified Source URLs
- [`hbldh/bleak#207`](https://github.com/hbldh/bleak/issues/207) — Long-running community discussion on hardware-free BLE unit and integration testing.
- [`google/bumble`](https://github.com/google/bumble) (`Apache-2.0`, `599+` stars, actively maintained) — Pure-Python BLE host/controller stack supporting virtual HCI links, TCP HCI transport, RootCanal, and Linux `vhci`.
- [`google/bumble#476`](https://github.com/google/bumble/issues/476) — Real-world teardown/re-creation lifecycle edge case (`Duplicate HCI Reset`) to guard against during test cleanup.
- [`docs/hardware/BLUETOOTH.md`](../hardware/BLUETOOTH.md) & [`docs/decisions/ADR-0005-virtual-hardware-provider-architecture.md`](../decisions/ADR-0005-virtual-hardware-provider-architecture.md) — VirtRig's audited BLE strategy designating `google/bumble` as the top optional extra (`virtrig[bluetooth]`).

## Why This Task Matters
BLE sensors (environmental monitors, medical/fitness peripherals, industrial beacons, smart scales) represent one of the highest-friction hardware-testing domains in CI. A clean, zero-core-dependency optional plugin reusing Apache-2.0 `google/bumble` brings declarative GATT simulation and fault injection to BLE teams without bloating `virtrig`'s minimal core.

## Current VirtRig Behavior
`google-bumble`, `google-rootcanal`, and `bluez-vhci-btvirt` are audited and cataloged as `PARTIALLY VERIFIED` in `src/virtrig/hardware/catalog.json` and `docs/hardware/BLUETOOTH.md`. VirtRig has no built-in BLE transport or GATT adapter yet.

## Relevant Files and Architecture
- `docs/decisions/ADR-0005-virtual-hardware-provider-architecture.md` — Two-layer provider architecture (core remains zero-extra-dependency; external stacks integrate via optional extras or entry-point plugins).
- `docs/PLUGIN_DEVELOPMENT.md` — Entry-point plugin architecture (`virtrig.protocols` / optional extras).
- Proposed optional design (open a short design comment on this issue before implementing):
  - Optional extra `virtrig[bluetooth]` in `pyproject.toml` (or standalone external plugin package `virtrig-bluetooth` during prototype phase) depending on `bumble` (Apache-2.0).
  - Declarative GATT service/characteristic profile (e.g., Battery Service `0x180F` + custom sensor characteristic with Read/Write/Notify backed by `DeviceStateStore`).
  - Support for unprivileged software HCI transport (e.g., Bumble `link` / TCP HCI / RootCanal) so tests run in CI without root or physical Bluetooth adapters, plus optional Linux `/dev/vhci` attachment when provisioned by the user.

## Suggested Proven Solution or Reference Implementation
Follow a two-step approach (propose the concise interface design in the issue thread first):
1. **Unprivileged loopback prototype:** Spin up a Bumble GATT peripheral backed by VirtRig `DeviceStateStore` and `FaultInjectionEngine` (supporting `delay`, `disconnect`, and `state_change` on characteristic reads/notifications) over Bumble's unprivileged virtual HCI link or RootCanal TCP transport.
2. **Independent client verification:** Connect an unmodified BLE client (e.g., `bleak` via `bleak-bumble` or a separate Bumble central client process) to scan/connect, read/write a GATT characteristic, subscribe to notifications, observe an injected disconnect/error, and verify zero leaked tasks/sockets across repeated start/stop cycles (explicitly testing teardown hygiene per `google/bumble#476`).

## Explicit Scope and Non-Goals
- **In scope:** Architecture design proposal, strictly optional Apache-2.0-compatible `bumble` integration (zero impact on base `pip install virtrig`), minimal declarative GATT service/characteristic example, and unprivileged CI-runnable tests.
- **Non-goals:** Do **not** add `bumble` to core `[project.dependencies]`; do **not** implement Bluetooth Classic audio/HFP/A2DP profiles; do **not** require privileged BlueZ/root access for default tests; do **not** claim macOS CoreBluetooth or Windows WinRT OS-level BLE radio emulation (those OS stacks do not expose a software virtual HCI injection path like Linux `vhci`).

## Required Environment and Dependencies
- Python 3.11+ with `uv sync --dev`.
- Optional `bumble` (Apache-2.0) installed strictly in the optional extra or isolated plugin environment.

## Measurable Acceptance Criteria
1. Base `pip install virtrig` installs zero Bluetooth dependencies and passes all existing tests unchanged when `bumble` is absent.
2. When the optional plugin/extra is installed, a declarative virtual GATT peripheral serves Read, Write, and Notify operations backed by `DeviceStateStore` and supports deterministic fault injection (`delay`, `disconnect`).
3. Independent client integration test passes cleanly in unprivileged Linux CI (and skips cleanly when optional BLE dependencies are absent).
4. Repeated start/stop lifecycle test (`>= 5` cycles) completes with zero leaked asyncio tasks or sockets.
5. `scripts/audit_licenses.py` and `scripts/audit_security.py` pass cleanly.

## Required Tests
- Isolated unit + real virtual-HCI GATT integration tests (skipped cleanly when optional extra is not installed).
- `uv run pytest -v`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src tests`, `uv run python scripts/audit_licenses.py`.

## Platform Limitations
- Unprivileged Bumble virtual-link / RootCanal testing works on Linux and macOS (and potentially Windows for TCP HCI); OS-level native Bluetooth stack discovery via `/dev/vhci` is Linux-only and requires host permissions on `/dev/vhci`.

## Security and Privilege Restrictions
- Default CI path must run strictly unprivileged without touching host BlueZ daemons or physical Bluetooth radios.
- Never load kernel modules or modify host Bluetooth permissions from VirtRig code.
- Any new optional dependency must pass `scripts/audit_licenses.py` (Apache-2.0 compatible) and `scripts/audit_security.py`.
