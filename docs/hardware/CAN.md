# CAN Bus Virtualization (`docs/hardware/CAN.md`)

**Category:** Controller Area Network (Automotive, Robotics & Industrial CAN / CAN FD)  
**Last Verified:** `2026-12-07`  
**VirtRig Built-in Support:** `SocketCanTransport` (`transport.type: socketcan`, Linux-only zero-dependency `socket.AF_CAN` transport attaching strictly to existing user-configured `vcan`/`vxcan` interfaces)  
**Deep Research Report:** [`SOCKETCAN_INTEGRATION.md`](../research/SOCKETCAN_INTEGRATION.md)

---

## 1. Platform Comparison

| Platform | Native OS Virtual CAN Interface? | Standard Unmodified Client Interop? | Privileges |
| :--- | :---: | :---: | :--- |
| **Linux (SocketCAN)** | **Yes — `vcan` & `vxcan`** (mainline kernel) | **Yes** — standard BSD `AF_CAN` sockets work identically on `can0` (physical) and `vcan0` (virtual) | `CAP_NET_ADMIN` once to create `vcan0`; **completely unprivileged** for all apps opening `vcan0` afterward! |
| **macOS** | **No** native OS CAN stack | Only library-level virtual buses (`python-can` `virtual` / `udp_multicast`) | Unprivileged (in-process / UDP only) |
| **Windows** | **No** native OS CAN stack (vendor APIs: PCAN, Vector, Kvaser) | Vendor-specific virtual channels (e.g., Vector Virtual CAN / PCAN-LAN) or `python-can` `udp_multicast` | Vendor driver install or unprivileged UDP |

---

## 2. Candidate Solutions Evaluated

### 2.1 Linux SocketCAN `vcan` / `vxcan` — **`PARTIALLY VERIFIED`**
- **Source:** Mainline Linux kernel (`drivers/net/can/vcan.c`, `vxcan.c`), docs at <https://docs.kernel.org/networking/can.html>.
- **Platforms:** Linux only.
- **License:** `GPL-2.0` kernel subsystem; user-space `AF_CAN` sockets use Python's stdlib `socket.AF_CAN` (`PSF-2.0`, zero external dependencies!).
- **Capabilities:**
  - Supports classic CAN 2.0 (8-byte payload, 11-bit & 29-bit IDs) and **CAN FD** (64-byte payload, `mtu 72`).
  - Completely transparent to unmodified C, C++, Rust (`socketcan`), Go, and Python (`python-can` `interface="socketcan"`) applications—only the interface name (`can0` → `vcan0`) changes.
  - `vxcan` creates cross-namespace virtual CAN tunnels for container-isolated CI testing!
- **Setup (explicit user/CI step — VirtRig never elevates privileges silently):**
  ```bash
  sudo modprobe vcan
  sudo ip link add dev vcan0 type vcan
  sudo ip link set up vcan0
  ```
- **Limitations:** Linux-only; does not emulate physical CAN bus arbitration voltage levels, bit-timing errors, or bus-off transceiver hardware states (though error frames can be injected in software).

### 2.2 `linux-can/can-utils` — **`PARTIALLY VERIFIED`**
- **Source:** <https://github.com/linux-can/can-utils> (`v2025.01`, pushed `2026-12-03`, `2,985` stars, `GPL-2.0` / `BSD-3-Clause`).
- **Role:** Standard CLI utilities (`candump`, `cansend`, `cangen`, `canplayer`) for inspecting, replaying, and independently verifying `vcan0` traffic.

### 2.3 `hardbyte/python-can` — **`PARTIALLY VERIFIED`**
- **Example:** [Decode a synthetic battery with cantools and python-can](../../examples/can_ecu/README.md) and check a dropped reply followed by recovery.
- **Source:** <https://github.com/hardbyte/python-can> (`v4.6.1`, `2025-08-12`, `1,632` stars, `LGPL-3.0`).
- **Platforms:** Linux, macOS, Windows.
- **Capabilities:** Standard Python CAN library supporting `socketcan` (`vcan0`), in-process `virtual`, and cross-process `udp_multicast` buses. Note `LGPL-3.0` license—use as an independent test client or optional extra, never as a mandatory core dependency.

---

## 3. VirtRig Integration Priority (`P1` — High Value, Minimal Complexity)

Linux SocketCAN `vcan` is one of the **cleanest OS-native virtual hardware interfaces in existence**:
- Python's standard library (`socket.AF_CAN`, `socket.SOCK_RAW`, `socket.CAN_RAW`) speaks SocketCAN natively with **zero external dependencies**.
- Once a developer or CI step brings up `vcan0`, VirtRig can run completely **unprivileged**, attaching a `SocketCanTransport` to `vcan0` for stateful CANopen / J1939 / custom ECU simulation and deterministic frame-drop/delay/corruption fault injection.
- `virtrig hardware doctor` already detects whether Linux `vcan` interfaces exist on the host and prints the exact safe setup commands when absent.
