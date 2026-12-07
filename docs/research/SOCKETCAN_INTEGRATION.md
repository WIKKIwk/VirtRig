# Linux SocketCAN (`vcan` / `vxcan`) Integration Analysis (`docs/research/SOCKETCAN_INTEGRATION.md`)

**Date:** `2026-12-07`  
**Scope:** Milestone 10 (P1) — Official Linux kernel SocketCAN architecture, `vcan`/`vxcan` virtual interfaces, `AF_CAN` frame semantics (Classical CAN & CAN FD), filtering, lifecycle, interoperability with `can-utils` and `python-can`, and VirtRig's minimal zero-dependency `SocketCanTransport` design.

---

## 1. Official Linux Kernel SocketCAN Architecture

Linux SocketCAN (official kernel docs: <https://docs.kernel.org/networking/can.html>, mainline drivers `drivers/net/can/vcan.c` and `drivers/net/can/vxcan.c`) models CAN controllers as standard Linux network interfaces (`ARPHRD_CAN = 280` / `0x118` in `<linux/if_arp.h>`), accessed through standard Berkeley sockets (`AF_CAN = 29`, `SOCK_RAW`, `CAN_RAW = 1`).

### 1.1 Key SocketCAN Capabilities

| Capability | Kernel Mechanism | Notes for VirtRig |
| :--- | :--- | :--- |
| **Native `AF_CAN` sockets** | Python stdlib `socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW)` | **Zero external runtime dependencies** on Linux (Python 3.11–3.13 stdlib). |
| **Classical CAN 2.0 frames** | `struct can_frame` (`CAN_MTU = 16` bytes, struct format `=IB3x8s`): 32-bit `can_id` (11-bit SFF or 29-bit EFF with `CAN_EFF_FLAG = 0x80000000`, `CAN_RTR_FLAG = 0x40000000`, `CAN_ERR_FLAG = 0x20000000`), `can_dlc` (0–8), 3 pad bytes, 8-byte payload. | Native wire layout preserved across every `recv()` / `send()`. |
| **CAN FD frames** | `setsockopt(SOL_CAN_RAW, CAN_RAW_FD_FRAMES, 1)` + `struct canfd_frame` (`CANFD_MTU = 72` bytes, struct format `=IBB2x64s`): `can_id`, `len` (0–64 valid CAN FD DLC lengths), `flags` (`CANFD_BRS=0x01`, `CANFD_ESI=0x02`, `CANFD_FDF=0x04`), 2 reserved bytes, 64-byte payload. | Enabled optionally when `can_fd: true` and the interface supports `mtu >= 72` (`vcan` defaults to `mtu 72` on modern Linux kernels). |
| **Virtual interface discovery** | `/sys/class/net/<iface>/type == "280"` (`ARPHRD_CAN`), `/sys/class/net/<iface>/operstate` & `/sys/class/net/<iface>/flags` (`IFF_UP = 0x1`), `/sys/class/net/<iface>/mtu`, and `/sys/devices/virtual/net/<iface>` (distinguishing virtual `vcan`/`vxcan` from physical PCI/USB CAN adapters!). | Read-only discovery — never touches physical `can0` interfaces unless explicitly opted in. |
| **Kernel-level frame filtering** | `setsockopt(SOL_CAN_RAW, CAN_RAW_FILTER, struct.pack("=II...", can_id, can_mask))` (`SOL_CAN_RAW = 101`, `CAN_RAW_FILTER = 1`). | Offloads CAN ID filtering directly to the Linux kernel, preventing unnecessary Python wake-ups on busy virtual buses. |
| **Multiple virtual nodes** | `vcan` broadcasts every transmitted frame to all other `AF_CAN` sockets bound to the same `vcan0` interface (with `CAN_RAW_LOOPBACK = 1` default and `CAN_RAW_RECV_OWN_MSGS = 0` default so a node does not echo its own frames). | Multiple independent clients (`candump`, `cansend`, `python-can`, Rust `socketcan`, C `AF_CAN`) and multiple VirtRig virtual ECUs can share one `vcan0` bus simultaneously! |
| **Cross-namespace isolation** | `vxcan` pairs (`ip link add vxcan0 type vxcan peer name vxcan1 netns ...`) | Allows containerized CI jobs to connect virtual ECUs across isolated Linux network namespaces. |

---

## 2. Evaluation of Existing Implementations (`can-utils` & `python-can`)

1. **`linux-can/can-utils`** (<https://github.com/linux-can/can-utils>, `v2025.01`, `GPL-2.0` / `BSD-3-Clause`):
   - Standard Linux CLI toolkit (`candump`, `cansend`, `cangen`, `canplayer`).
   - Ideal as an **independent unmodified external client** to verify VirtRig's `SocketCanTransport` without importing any Python or VirtRig code.
2. **`hardbyte/python-can`** (<https://github.com/hardbyte/python-can>, `v4.6.1`, `LGPL-3.0`):
   - Inspected `can/interfaces/socketcan/socketcan.py` and `constants.py` directly on `2026-12-07`.
   - Uses the exact same Linux `AF_CAN`/`SOCK_RAW`/`CAN_RAW` constants (`PF_CAN=29`, `SOL_CAN_RAW=101`, `CAN_RAW_FILTER=1`, `CAN_RAW_FD_FRAMES=5`, `CAN_MTU=16`, `CANFD_MTU=72`).
   - Because `python-can` is **`LGPL-3.0`** and VirtRig core is **`Apache-2.0`** with minimal dependencies, VirtRig **does NOT add `python-can` as a core runtime dependency**; instead, VirtRig uses Python's built-in `socket.AF_CAN` directly (`PSF-2.0`, zero deps) and uses `python-can` strictly as an independent external test client.

---

## 3. Communication Simulation vs. Physical CAN Bus Electrical Behavior

VirtRig explicitly distinguishes **SocketCAN frame-level communication simulation** from **physical CAN bus electrical behavior**:

| Aspect | Linux SocketCAN `vcan` (Simulated) | Physical CAN Bus (`can0` + Transceiver) |
| :--- | :--- | :--- |
| Standard/Extended IDs (11-bit / 29-bit), RTR, DLC, 8B & 64B CAN FD payloads | **Faithfully preserved** | Native |
| Multi-node broadcast & `CAN_RAW_FILTER` acceptance filtering | **Faithfully preserved** | Native |
| Unmodified `AF_CAN`, `can-utils`, `python-can`, Rust `socketcan`, Go, C clients | **100% transparent** (only interface name changes `can0` → `vcan0`) | Native |
| Differential bus voltage (CAN_H / CAN_L), bit-timing / sample-point / SJW | **Not emulated** | Physical silicon |
| Non-destructive bitwise arbitration latency under simultaneous TX | **Not emulated** (kernel software queue ordering) | Physical transceiver |
| Bit stuffing errors, ACK slot absence, TEC/REC hardware error counters, silicon bus-off | **Not emulated** *(software error frames can be injected explicitly if configured)* | Physical controller |

---

## 4. Safe VirtRig `SocketCanTransport` Design (`transport.type: socketcan`)

Following VirtRig's security boundaries and `ADR-0005`, `SocketCanTransport` (`src/virtrig/transport/socketcan.py`) enforces four strict invariants:

1. **Zero privilege escalation & zero host mutation:** VirtRig **never** runs `modprobe vcan`, `ip link add`, or `ip link set up`. Users or CI pipelines explicitly create `vcan0` beforehand:
   ```bash
   sudo modprobe vcan
   sudo ip link add dev vcan0 type vcan
   sudo ip link set up vcan0
   ```
2. **Physical hardware protection by default (`allow_physical: false`):** Before binding `AF_CAN`, `SocketCanTransport` inspects `/sys/class/net/<interface>/type` (must be `280` / `ARPHRD_CAN`), verifies the interface is `UP`, and verifies `/sys/devices/virtual/net/<interface>` exists. Attempting to bind a physical `can0` bus without explicitly setting `allow_physical: true` raises a clear `PermissionError` / `ValueError`, preventing accidental frame injection onto real automotive or industrial hardware.
3. **Exact message-boundary preservation:** Unlike byte streams (TCP/PTY), `SOCK_RAW` `AF_CAN` delivers discrete 16-byte (`can_frame`) or 72-byte (`canfd_frame`) frames per `recv()`. `SocketCanTransport` queues each received frame intact via `loop.add_reader()`, avoiding frame fragmentation or coalescing, and integrates seamlessly with VirtRig's `SimulationEngine`, `FaultInjectionEngine` (latency, drop, unavailable), `TrafficRecorder`, and `ReplayProtocolAdapter`.
4. **Honest CI & Platform Diagnostics:**
   - On macOS and Windows, `SocketCanTransport` raises a clear `RuntimeError` explaining that `AF_CAN` is Linux-only.
   - On Linux, `virtrig hardware doctor` performs a safe read-only check of `/sys/class/net/*/type == 280`, verifies interface `UP` state, and verifies `socket(AF_CAN, SOCK_RAW, CAN_RAW)` bindability on an active virtual CAN interface before reporting `verified_in_environment` (never marking `linux-vcan` operational merely because a `DOWN` interface directory exists).
   - Note on cloud CI runners: GitHub-hosted `ubuntu-latest` kernels (`linux-image-azure`) may omit `vcan.ko` unless `linux-modules-extra-$(uname -r)` is available; CI workflows must handle this honestly rather than fabricating results.
