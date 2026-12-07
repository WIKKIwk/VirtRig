# Network Interface Virtualization (`docs/hardware/NETWORK.md`)

**Category:** Loopback TCP, Virtual NICs, Namespaces & Network Fault Injection  
**Last Verified:** `2026-12-07`  
**VirtRig Built-in Support:** `AsyncioTcpTransport` (`127.0.0.1:<port>` loopback sockets + transport/protocol fault injection on Linux, macOS, Windows)

---

## 1. Application-Level TCP Simulation vs. OS-Level Network Virtualization

| Dimension | Application-Level Loopback TCP (VirtRig `tcp`) | OS-Level Network Virtualization (`veth`/`netns`/TUN/TAP/`tc netem`) |
| :--- | :--- | :--- |
| **Privileges** | **Unprivileged** (all OSes, CI, containers) | **`root` / `CAP_NET_ADMIN`** (Linux); Administrator / `utun` / Wintun (macOS/Windows) |
| **Virtual IPs & Subnets** | `127.0.0.1` (or `127.0.0.2+` on Linux; alias needed on macOS) | Arbitrary RFC 1918/RFC 5737 subnets (`10.x.x.x`, `192.0.2.x`), separate routing tables, ARP, VLANs |
| **Protocols** | TCP stream framing + application protocol state | Raw L2 Ethernet frames (TAP), L3 IP/ICMP/UDP/TCP packets (TUN/`veth`), multicast/broadcast discovery |
| **Fault Fidelity** | Deterministic `delay`, `timeout`, `drop_response`, `partial_response`, `disconnect` (RST), `connection_refused` (`ECONNREFUSED`) | Packet-level loss, reordering, duplication, MTU fragmentation, bandwidth shaping, link-down carrier events |
| **Best Use Case** | Fast deterministic unit/integration tests in `pytest` & cross-platform CI | Multi-subnet OT/ICS lab topologies, L2/L3 discovery protocols (mDNS, ARP, PROFINET, DHCP), kernel TCP stack testing |

---

## 2. Candidate Solutions Evaluated

### 2.1 Loopback TCP Sockets (`AsyncioTcpTransport`) — **`VERIFIED`**
- **Source:** Python stdlib `asyncio` / OS TCP stack (built into VirtRig).
- **Platforms:** Linux, macOS, Windows.
- **Privileges:** Unprivileged (ephemeral `port: 0` or any unprivileged port `>= 1024`).
- **Verified Evidence:** Passing `50/100/250/500`-client stress ramps, 60-minute soaks, and 5 independent cross-language clients across Linux, macOS, and Windows.

### 2.2 Linux Network Namespaces (`ip netns`), `veth` Pairs & Bridges — **`PARTIALLY VERIFIED`**
- **Source:** Mainline Linux kernel + `iproute2` (`GPL-2.0`, standard on Linux).
- **Platforms:** Linux only.
- **Privileges:** `CAP_NET_ADMIN` (or unprivileged user namespaces `unshare -Urn` for isolated process-local virtual networks without modifying host networking!).
- **Capabilities:** Creates genuine virtual Ethernet interfaces (`veth0`↔`veth1`), software L2 bridges, distinct IP addresses, and isolated routing/ARP tables so unmodified industrial scanners can bind identical ports (e.g., port `502`) across multiple virtual PLC IPs (`192.0.2.10:502`, `192.0.2.11:502`).
- **Limitations:** Linux-only; modifying host network namespaces requires `CAP_NET_ADMIN` and careful cleanup.

### 2.3 TUN/TAP Virtual Network Interfaces — **`PARTIALLY VERIFIED`**
- **Source:** Linux `/dev/net/tun` (mainline kernel), macOS `utun` (L3 TUN built-in, requires `root`), Windows **Wintun** (<https://www.wintun.net/>, `GPL-2.0`/prebuilt signed MSI by WireGuard project, requires Administrator).
- **Capabilities:** Injects raw L3 IP packets (TUN) or L2 Ethernet frames (TAP) into the host OS TCP/IP stack.
- **Limitations:** Privileged; VirtRig does not modify host routing tables or firewall rules automatically.

### 2.4 Linux `tc netem` (Kernel Packet-Level Fault Injection) — **`PARTIALLY VERIFIED`**
- **Source:** Mainline Linux kernel (`sch_netem`) + `iproute2`.
- **Platforms:** Linux only.
- **Privileges:** `CAP_NET_ADMIN` (safe inside an isolated network namespace or container).
- **Capabilities:** True packet loss, latency distributions, packet corruption, reordering, and rate limiting at the OS qdisc layer—complements VirtRig's protocol-aware fault injection.

### 2.5 `Shopify/toxiproxy` — **`VERIFIED` (Reference & Complementary Tool)**
- **Source:** <https://github.com/Shopify/toxiproxy> (`v2.13.0`, `2026-10-14`, `12,577` stars, `MIT`).
- **Platforms:** Linux, macOS, Windows.
- **Privileges:** Unprivileged.
- **Comparison:** Excellent Layer-4 TCP chaos proxy in front of *existing* TCP servers, but cannot simulate stateful device protocols or protocol-layer exceptions (`0x06 Server Device Busy`, MT-SICS `ET`).

### 2.6 `srl-labs/containerlab` — **`PARTIALLY VERIFIED` (Topology Orchestrator)**
- **Source:** <https://github.com/srl-labs/containerlab> (`v0.83.0`, `2026-11-07`, `3,000` stars, `BSD-3-Clause`).
- **Platforms:** Linux (Docker/Podman containers wired with `veth` point-to-point links).
- **Role:** Ideal external topology orchestrator for running multiple VirtRig Docker containers on distinct virtual Ethernet links and IP addresses (e.g., multiple PLCs all listening on TCP port `502`) without changing host firewall rules.

---

## 3. Reproducible Unprivileged Linux `unshare` Recipe (Reference)

On Linux systems supporting unprivileged user namespaces, developers can test isolated virtual interfaces without root or host network changes:

```bash
# Creates an isolated user+network namespace with its own loopback and dummy IP (no host changes):
unshare --user --map-root-user --net bash -c '
  ip link set lo up
  ip link add vplc0 type dummy
  ip addr add 192.0.2.10/24 dev vplc0
  ip link set vplc0 up
  ip -brief addr
'
```
