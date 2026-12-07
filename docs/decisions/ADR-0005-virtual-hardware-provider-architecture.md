# ADR-0005: Virtual Hardware Provider Architecture & Machine-Readable Catalog

- **Status:** Accepted (Minimal Discovery & Diagnostics in Milestone 9; Provider Expansion Phased in `v0.6.0+`)
- **Date:** `2026-12-07`
- **Related:** `ADR-0002` (Headless `asyncio` Core), `ADR-0003` (Transport/Protocol/State/Fault Separation), `docs/hardware/`

---

## 1. Context

VirtRig `v0.5.0` cleanly separates **Transport** (`AsyncioTcpTransport`, `PosixPtyTransport`) from **Framing**, **FaultInjectionEngine**, **ProtocolAdapter**, and **DeviceStateStore**, with component factories registered in `ComponentRegistry` (`virtrig.transports` entry points).

As VirtRig expands from a virtual device simulator into a broader **Virtual Hardware Ecosystem** (`docs/hardware/`), developers need to:
1. Discover which OS-level virtual hardware mechanisms actually work on their current OS (Linux, macOS, Windows) without hitting silent dead ends (e.g., unsigned Windows `COMx` drivers or missing Linux `vcan0`/`/dev/uhid`).
2. Inspect verified upstream solutions, licenses, privilege requirements, and reproducible setup commands.
3. Extend VirtRig cleanly with optional OS-native providers (such as Linux SocketCAN `vcan`) without bloating the core package, adding mandatory dependencies, or introducing premature abstractions.

---

## 2. Architecture Evaluation

### 2.1 Reuse `Transport` + `ComponentRegistry` Instead of Creating a Parallel Runtime
VirtRig's existing `Transport` ABC (`start`, `stop`, `address`, `available`, `active_connection_count`, `set_available`, `disconnect_all`, `metadata`) and `ComponentRegistry` (`virtrig.transports` entry points) **already** model endpoint lifecycle, connection handling, and pluggable transport registration cleanly.

Creating a second competing runtime hierarchy would fragment fault injection, recording, and `SimulationEngine` lifecycle management. Instead, **hardware virtualization providers compose cleanly into two distinct layers**:

1. **Discovery & Capability Diagnostics Layer (`virtrig.hardware`, implemented in Milestone 9 — strictly read-only & zero-dependency):**
   - **Bundled Machine-Readable Catalog (`src/virtrig/hardware/catalog.json`):** Stores structured `HardwareSolutionEntry` records (ID, category, platforms, license, privileges, verification status, upstream URL, capabilities, limitations, test procedure).
   - **Why JSON over YAML for the bundled catalog:** `json` + `importlib.resources` loads in `< 1 ms` with zero third-party parsing overhead, validates cleanly via VirtRig's existing Pydantic v2 dependency, and is trivially consumable by external scripts, CI, and non-Python tools—while human-readable narrative guides remain in `docs/hardware/*.md`.
   - **Read-Only Host Capability Probes (`HardwareProviderProbe` / `diagnose_host()`):** Inspects the live host OS (`sys.platform`, `shutil.which`, read-only `/dev/*` and `/sys/*` existence checks) and reports status (`ready`, `missing_prerequisite`, `unsupported`) plus exact safe setup guidance—**never** elevating privileges, loading kernel modules, or downloading binaries.
2. **Executable Provider / Transport Layer (Phased via existing `Transport` ABC & `virtrig.transports` entry points):**
   - Built-in Tier-0 unprivileged transports (`tcp`, `pty`) remain directly inside `virtrig.transport`.
   - Future OS-specific providers (e.g., Linux SocketCAN `vcan`, optional `uhid`, optional `Bumble` BLE) will implement `Transport` (or a thin `HardwareProvider` mixin adding `check_prerequisites()` and `owned_resources()`) as isolated platform modules or optional extras (`virtrig[bluetooth]`), preserving strict separation from `SimulationEngine`.

### 2.2 Resource Ownership Contract (Enforced Immediately in `PosixPtyTransport`)
Every transport/provider that allocates OS resources (sockets, PTY FDs, symlinks, future kernel handles) MUST satisfy four invariants:
1. **Never overwrite non-owned endpoints** (e.g., refuse to unlink an existing non-symlink file or physical `/dev/*` node).
2. **Atomic rollback on startup failure** (if symlink creation or binding fails, immediately close already-opened FDs/sockets).
3. **Idempotent `stop()`** releasing only resources created and owned by this instance.
4. **Clear unsupported-OS diagnostics** rather than `ImportError` or raw tracebacks.

---

## 3. CLI Developer Experience Evaluation

Of the proposed CLI commands (`list`, `doctor`, `capabilities`, `providers`, `inspect`, `create`), **three provide immediate, non-redundant value today** without inventing speculative commands for unimplemented providers:

| Command | Value Today | Status |
| :--- | :--- | :---: |
| `virtrig hardware list [--category ...] [--json]` | Discover all verified/cataloged virtual hardware solutions across Serial, USB, Network, Bluetooth, HID, CAN, GPIO/I2C/SPI, and Industrial categories | **Implemented (Milestone 9)** |
| `virtrig hardware doctor [--json]` | Probe the developer's current OS (read-only) to show which built-in and optional external hardware providers are `ready`, `missing_prerequisite`, or `unsupported` with exact safe next steps | **Implemented (Milestone 9)** |
| `virtrig hardware show <id> [--json]` | Inspect full verified metadata, source URL, license, privileges, limitations, and reproducible test procedure for any cataloged solution | **Implemented (Milestone 9)** |
| `virtrig hardware create` | Deferred until at least one additional executable provider beyond `tcp`/`pty` exists (today `virtrig init` + `virtrig run` already handles device creation) | **Deferred (`v0.6.0+`)** |

---

## 4. Prioritized Implementation Roadmap

| Priority | Scope | Justification & Evidence | Target |
| :---: | :--- | :--- | :--- |
| **P0 (Now)** | Virtual Hardware Knowledge Base (`docs/hardware/`), `catalog.json`, read-only `virtrig hardware list/doctor/show`, `PosixPtyTransport` ownership/FD-rollback hardening, and cross-language C11 `termios` + `pyserial`/`pymodbus` transparent serial verification | Solves immediate developer discovery friction and hardens VirtRig's existing transparent serial path with zero new dependencies | **Milestone 9 (Done)** |
| **P1** | Linux SocketCAN `vcan` transport (`socket.AF_CAN`, zero external deps, unprivileged attachment to user-created `vcan0`) + real `vcan` Linux CI verification | Mainline Linux kernel support, zero dependencies, unmodified `AF_CAN`/`python-can`/`can-utils` interop | **`v0.6.0`** |
| **P2** | Optional external recipes & opt-in Linux providers: `google/bumble` (`Apache-2.0`) BLE GATT extra, opt-in Linux `/dev/uhid` HID-POS (excluding security-token Usage Pages), Linux `USB/IP` user-space virtual device server, `gpio-sim` helper | High real-world value for embedded/IoT teams while keeping core minimal and unprivileged | **`v0.6.0`–`v0.7.0`** |
| **Out of Scope** | Custom Windows kernel drivers (`com0com`/UDE/VHF), custom macOS DriverKit `dext`s, automatic privileged host networking/firewall mutation, security-token impersonation | Blocked by WHQL/Secure Boot/DriverKit entitlements and VirtRig's security boundaries | **Explicitly Deferred** |
