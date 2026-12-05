# Unsolved Problems & Documented Engineering Boundaries

VirtRig strictly refuses to fabricate capabilities where operating system, kernel, or protocol constraints prevent reliable open-source implementation.

---

## 1. Unprivileged Virtual COM Ports on Windows 10/11 (`UNSOLVED` in Open Source)

- **Constraint:** Creating virtual `COMx` serial ports on Windows requires a kernel-mode driver signed through Microsoft's WHQL Hardware Dev Center (mandatory since Windows 10 1607 and Windows 11).
- **Evidence:** The classic open-source `com0com` driver lacks modern WHQL signatures and is blocked by default unless users disable Driver Signature Enforcement / enable Test Signing Mode (an unacceptable security degradation for developer machines and hosted CI runners).
- **VirtRig Position:**
  - VirtRig's `pty` transport explicitly supports **Linux and macOS only** and raises a clear `UnsupportedTransportError` on Windows.
  - Windows developers testing Modbus RTU or serial protocols should use **Modbus RTU-over-TCP** (fully cross-platform in VirtRig), WSL2/Linux containers, or a commercially signed virtual COM driver outside VirtRig.

---

## 2. Electrical RS-485 & Hardware UART Physical Layer Simulation (`UNSOLVED` in User-Space)

- **Constraint:** User-space TCP sockets and kernel PTYs cannot emulate:
  - Physical RS-485 differential bus contention / half-duplex transceiver turnaround delays,
  - Exact hardware UART 3.5-character inter-frame silence timers (`t3.5` in Modbus Serial Line V1.02) at arbitrary baud rates,
  - Framing errors, parity bit corruption, stop-bit mismatches, or electrical noise on RS-232/RS-485 lines,
  - Multipoint RS-485 bus arbitration (also documented as unsupported in PyModbus `#2597`).
- **VirtRig Position:** Explicitly documented as out of scope. Teams needing electrical or silicon-level validation must pair VirtRig's fast protocol CI layer with physical hardware-in-the-loop (HIL) benches or dedicated firmware emulators (e.g., Renode).

---

## 3. Complete Generic Emulation of Undocumented Stateful Binary Devices via Replay (`UNSOLVED` / Fundamentally Limited)

- **Constraint:** Recording raw TCP traffic from an undocumented proprietary device and replaying it byte-for-byte fails whenever the protocol uses:
  - Session-unique **Transaction IDs**, sequence counters, or **nonces**,
  - Dynamic **timestamps** or freshness windows,
  - Cryptographic MACs or **checksums** covering modified fields,
  - Hidden internal **state machines** where the same request produces different responses depending on earlier writes or physical conditions.
- **VirtRig Position:** VirtRig's JSONL `TrafficRecorder` and `ReplayProtocolAdapter` are explicitly positioned for **diagnostics, redaction, and deterministic replay of synthetic/authorized framed exchanges** — never advertised as automatic emulation of unknown stateful hardware.

---

## 4. Experimental RFC 2217 Serial-over-TCP Server Interoperability (`PARTIALLY VERIFIED` — Deferred)

- **Constraint:** `pyserial`'s RFC 2217 handler is documented as experimental, last released in November 2020 (`pyserial 3.5`), and has recurring option-negotiation and socket-lifecycle issues with PyModbus (`#2307`).
- **VirtRig Position:** Deferred rather than shipping a fragile server implementation. Native POSIX PTY (`Linux`/`macOS`) and Modbus RTU-over-TCP (`Linux`/`macOS`/`Windows`) cover the majority of verified testing needs cleanly without adding `pyserial` as a runtime dependency.
