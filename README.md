# VirtRig

**Real protocols. Virtual devices.**

[![CI](https://github.com/WIKKIwk/VirtRig/actions/workflows/ci.yml/badge.svg)](https://github.com/WIKKIwk/VirtRig/actions/workflows/ci.yml)
[![Docs & Hardware Hub](https://img.shields.io/badge/Docs-Hardware_Hub-teal.svg)](https://wikkiwk.github.io/VirtRig/)
[![PyPI](https://img.shields.io/pypi/v/virtrig)](https://pypi.org/project/virtrig/)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%20%7C%203.12%20%7C%203.13-blue.svg)](pyproject.toml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)

[Documentation](https://wikkiwk.github.io/VirtRig/) · [Hardware Hub](https://wikkiwk.github.io/VirtRig/hardware-hub/) · [Examples](examples/) · [Contribute](CONTRIBUTING.md) · [PyPI](https://pypi.org/project/virtrig/)

VirtRig is an open-source, headless hardware simulation and integration testing platform for Python 3.11+. Define stateful virtual PLCs, weighing scales, serial devices, and Linux virtual CAN nodes in YAML or Python, expose them over real operating-system endpoints, and inject reproducible wire-level failures in local development and CI—without physical hardware.

```bash
pip install virtrig                                       # Stable v0.6.0 (core: 3 runtime deps)
pip install --pre "virtrig[printing]==0.7.0rc4"           # Pre-release: ZPL II, ESC/POS & TSPL/TSPL2 Virtual Printing Lab
pip install --pre "virtrig[printing-ipp]==0.7.0rc4"       # Pre-release: Driverless IPP & PDF/PWG Raster rendering
```

## Why VirtRig?

Testing software that talks to physical hardware usually stalls between two extremes. Physical test benches cannot scale across parallel CI runners and make rare failures—abrupt disconnects, partial frames, connection refusals, CRC errors, or unstable scale readings—hard to reproduce on demand. In-process mocks run fast, but hide real framing, byte-order, and socket-recovery bugs.

VirtRig closes that gap by running stateful virtual devices behind real local OS endpoints (`127.0.0.1:<port>`, Linux/macOS POSIX PTYs, user-provisioned OS serial ports, and Linux SocketCAN `vcan`) with deterministic, seeded fault injection. Unmodified client applications connect as they would to real hardware and exercise full retry, timeout, and recovery paths.

## Key Features

- **Hardware testing without physical devices:** Run deterministic multi-device integration suites locally and in CI with zero kernel-driver installation or elevated privileges.
- **Real OS communication endpoints:** Create local TCP listeners on Linux, macOS, and Windows; create POSIX PTY serial endpoints on Linux and macOS (explicit path; not auto-enumerated by `list_ports`); attach to externally provisioned OS serial/COM ports (`transport.type: serial`); or bind unprivileged to Linux SocketCAN `vcan` interfaces.
- **Industrial protocol simulation:** Built-in stateful adapters for verified subsets of Modbus TCP, Modbus RTU (CRC-16 over TCP or PTY), METTLER TOLEDO MT-SICS weighing scales (Level 0/1), Generic TCP, and bounded trace replay.
- **Deterministic fault injection:** Inject reproducible transport, protocol, and state faults (`delay`, `timeout`, `drop_response`, `partial_response`, `malformed_payload`, `protocol_error`, `disconnect`, `unavailable`, and OS-level `connection_refused`) using an explicit RNG seed.
- **Traffic recording and replay:** Record simulated-device traffic to bounded, regex-redacted JSON Lines (`--record` / `--redact`), or import authorized external `tshark -T json` TCP captures (`virtrig import-trace`) for deterministic replay.
- **Optional Virtual Printing Lab (`v0.7.0-rc.4` pre-release):** Offline ZPL II, Epson ESC/POS & TSC TSPL/TSPL2 virtual printers (`virtrig[printing]`, `virtrig printing thermal|render`) with exact physical media & native `dpmm` rendering, `zxing-cpp` barcode decoding, read-only local Print Job Inspector, and loopback-only driverless IPP printing (`virtrig[printing-ipp]` via upstream CUPS `ippeveprinter`, `virtrig printing doctor|ipp`, Linux/macOS CUPS L2, and process-isolated PDFium rendering; PDF/document rendering cross-platform). Zero new core runtime dependencies.
- **Cross-language integration testing:** Independently verified with zero-VirtRig-import clients across Python, C, Rust, Go, Node.js, C#, and Java, plus auto-registered `pytest` fixtures (`virtrig_sync`, `virtrig_harness`, `virtrig_modbus_plc`, `virtrig_mt_sics_scale`).

## Quick Start

Install stable `v0.6.0` (`pip install virtrig`), scaffold a virtual sensor profile, validate it, and start listening on `127.0.0.1:9100`:

```bash
virtrig --version            # virtrig 0.6.0
virtrig hardware doctor      # read-only OS virtual hardware capability check
virtrig init generic_tcp -o sensor.yaml
virtrig validate sensor.yaml
virtrig run sensor.yaml
```

In a second terminal, connect from any unmodified client (for example, standard library Python):

```python
import socket

with socket.create_connection(("127.0.0.1", 9100), timeout=2.0) as sock:
    sock.sendall(b"READ?\r\n")
    print(sock.recv(128).decode().strip())  # TEMP=22.5 STATUS=OK READS=1
```

For Python SDK harnesses (`SyncSimulationHarness`), `pytest` fixtures, fault injection, Docker, and Modbus/MT-SICS/SocketCAN workflows, see [Getting Started](https://wikkiwk.github.io/VirtRig/getting-started/) and [Device Recipes](https://wikkiwk.github.io/VirtRig/recipes/).

## Supported Hardware & Protocols

VirtRig strictly separates built-in transports from external OS providers and audited ecosystem research. The [Hardware Hub](https://wikkiwk.github.io/VirtRig/hardware-hub/) catalogs 35 providers across these tiers—only the first tier is built into VirtRig itself.

| Tier | Coverage & Boundaries | Platforms |
| :--- | :--- | :--- |
| **Built-in & Verified** | Transports: `tcp`, `pty` (explicit path; not auto-enumerated by `list_ports`), Linux `socketcan` (`vcan0` verified; refuses physical `can0` by default).<br>Protocols (verified subsets): `generic_tcp`, `modbus_tcp`, `modbus_rtu`, `mt_sics` (Level 0/1), `replay`.<br>Optional `v0.7.0-rc.4` printing extras: `zpl_printer` (ZPL II subset), `escpos_printer` (ESC/POS subset), `tspl_printer` (TSPL/TSPL2 subset), offline PDF/PWG Raster rendering (`pypdfium2`), `virtrig printing doctor\|ipp\|thermal\|render`.<br>Diagnostics: `virtrig hardware list\|doctor\|show`. | Linux, macOS, Windows<br>(`pty`: Linux/macOS; `socketcan`: Linux) |
| **External Provider Integrations** | Connect `transport.type: serial` unprivileged to user-provisioned OS serial/COM ports, compose with `vcan`/`vxcan`, `ser2net`, `toxiproxy`, or wrap upstream CUPS `ippeveprinter` (`VirtualIppPrinter`, Linux/macOS L1 loopback IPP; not native Windows). Live Windows 11 signed COM and `dummy_hcd` benches are open community tasks ([#19](https://github.com/WIKKIwk/VirtRig/issues/19), [#20](https://github.com/WIKKIwk/VirtRig/issues/20)). | Depends on external provider |
| **Research-Only (Cataloged)** | Audited upstream projects documented in the Hardware Hub without built-in VirtRig adapters yet: Google `Bumble` / `RootCanal` BLE ([#21](https://github.com/WIKKIwk/VirtRig/issues/21)), Linux `USB/IP` & `/dev/uhid`, `gpio-sim`, `i2c-stub`, `open62541`, and `pyllrp`. | Per provider in Hardware Hub |
| **Unsupported** | Native Windows virtual COM driver creation and unsigned kernel drivers (`com0com` fails Windows 11 Secure Boot/HVCI Code 52), macOS arbitrary synthetic USB via DriverKit, electrical RS-232/RS-485/CAN physics, physical-wire MITM proxying, Modbus ASCII/file/FIFO/MEI, and MT-SICS Level 2/3. | — |

## Documentation

- [Getting Started](https://wikkiwk.github.io/VirtRig/getting-started/) — Installation (`pip`, `uv`, Docker), version upgrades, and first test run
- [Hardware Hub](https://wikkiwk.github.io/VirtRig/hardware-hub/) — Searchable 35-provider virtual hardware catalog filtered by OS, capability level, and privileges
- [Device Recipes](https://wikkiwk.github.io/VirtRig/recipes/) — Executable guides for Modbus TCP/RTU, MT-SICS scales, External Serial, Linux SocketCAN, Fault Injection, and Replay
- [CLI Reference](https://wikkiwk.github.io/VirtRig/reference/cli/) & [Python SDK Reference](https://wikkiwk.github.io/VirtRig/reference/python-sdk/) — Commands, typed APIs, `pytest` fixtures, [Protocols](https://wikkiwk.github.io/VirtRig/reference/protocols/), and [Architecture](https://wikkiwk.github.io/VirtRig/project/architecture/)
- [Platform Compatibility](https://wikkiwk.github.io/VirtRig/getting-started/platform-compatibility/) — Verified OS matrix, cross-language interoperability, and reliability benchmarks
- [Troubleshooting](https://wikkiwk.github.io/VirtRig/getting-started/troubleshooting/) — Fixes for common schema, port, PTY, Windows, and Linux `vcan` issues

## Contributing

Contributions are welcome across testing, documentation, hardware compatibility verification, declarative YAML device profiles, and protocol integration—many tasks require no changes to VirtRig's core engine.

- [Good first issues](https://github.com/WIKKIwk/VirtRig/labels/good%20first%20issue) — Scoped starter tasks with clear acceptance criteria
- [Help wanted issues](https://github.com/WIKKIwk/VirtRig/labels/help%20wanted) — Open community issues across Python, C/C++, Rust, Go, JS/TS, Linux, Windows, and docs
- [Contributor guide](CONTRIBUTING.md) — Local setup, tests, linting, and pull request workflow
- [Hardware catalog contribution guide](https://wikkiwk.github.io/VirtRig/contributing/hardware-hub/) — Add verified providers or submit OS compatibility evidence

Thank you to our external contributors:

- [@suirindo](https://github.com/suirindo) — MT-SICS wire-format edge-case conformance tests ([#8](https://github.com/WIKKIwk/VirtRig/pull/8))
- [@qorud02](https://github.com/qorud02) — Modbus V1.1b3 quantity and bit-packing boundary tests ([#9](https://github.com/WIKKIwk/VirtRig/pull/9))
- [@Tarun160706](https://github.com/Tarun160706) — CLI configuration validation diagnostics and regression tests ([#22](https://github.com/WIKKIwk/VirtRig/pull/22))
- [@exitliqllm](https://github.com/exitliqllm) — Zero-dependency `candump` Classical CAN & CAN FD log importer ([#26](https://github.com/WIKKIwk/VirtRig/pull/26))
- [@flaviomartil](https://github.com/flaviomartil) — Expanded Virtual Printing Lab media presets, ZPL II / ESC/POS commands, and TSC TSPL/TSPL2 backend ([#33](https://github.com/WIKKIwk/VirtRig/pull/33), [#35](https://github.com/WIKKIwk/VirtRig/pull/35))
- [@Abolfazlrwm](https://github.com/Abolfazlrwm) — `virtrig init modbus_rtu` Modbus RTU-over-TCP starter profile template ([#36](https://github.com/WIKKIwk/VirtRig/pull/36))
- [@yousseffaouzi](https://github.com/yousseffaouzi) — Synthetic single-phase Modbus TCP energy meter profile and loopback interoperability tests ([#25](https://github.com/WIKKIwk/VirtRig/pull/25))

See all [GitHub Contributors](https://github.com/WIKKIwk/VirtRig/graphs/contributors) and project status in [`STATUS.md`](STATUS.md).

## License

Licensed under the Apache License, Version 2.0. See [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE).
