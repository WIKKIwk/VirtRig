# Contribution Opportunities

> **Last audited:** 2026-12-12 (`v0.7.0-rc.2` / `main`).  
> All **22 open community issues** below (`#3`–`#7`, `#10`–`#11`, `#13`–`#21`, `#27`–`#32`) are live on GitHub and reserved for external contributors—you do not need to modify VirtRig's simulation core to make a high-impact contribution.

All contributions must follow VirtRig's engineering principles: **verify real problems first, reuse maintained Apache-2.0-compatible libraries before writing custom code, keep core dependencies minimal, never weaken OS security (Secure Boot / HVCI / SIP), and validate against real OS endpoints and independent clients.**

---

## Completed External Contributions

- **Strict Configuration Validation & CLI Error Diagnostic Tests** — Completed by [@Tarun160706](https://github.com/Tarun160706) in [PR #22](https://github.com/WIKKIwk/VirtRig/pull/22) (closing [Issue #12](https://github.com/WIKKIwk/VirtRig/issues/12)).
- **Modbus V1.1b3 Quantity & Bit-Packing Boundary Conformance Tests** — Completed by [@qorud02](https://github.com/qorud02) in [PR #9](https://github.com/WIKKIwk/VirtRig/pull/9) (closing [Issue #1](https://github.com/WIKKIwk/VirtRig/issues/1)).
- **MT-SICS Precision, Unit & Negative-Weight Edge Tests** — Completed by [@suirindo](https://github.com/suirindo) in [PR #8](https://github.com/WIKKIwk/VirtRig/pull/8) (closing [Issue #2](https://github.com/WIKKIwk/VirtRig/issues/2)).

---

## Open Beginner Issues (`good first issue` — 6 Live on GitHub)

| Issue | Skills | Summary & Local Spec |
| :--- | :--- | :--- |
| **[#3](https://github.com/WIKKIwk/VirtRig/issues/3)** | Python, YAML, CLI | Add `virtrig init modbus_rtu` starter YAML profile template ([spec](issues/03-good-first-init-modbus-rtu-template.md)) |
| **[#4](https://github.com/WIKKIwk/VirtRig/issues/4)** | YAML, Modbus, Testing | Add synthetic Modbus energy meter YAML device profile (`CDAB` `FLOAT32`) ([spec](issues/04-good-first-energy-meter-yaml-profile.md)) |
| **[#10](https://github.com/WIKKIwk/VirtRig/issues/10)** | YAML, Python, QA, Industrial | Add RS-232 / TCP industrial barcode scanner YAML profile & tests ([spec](issues/08-beginner-serial-barcode-scanner-yaml-profile.md)) |
| **[#11](https://github.com/WIKKIwk/VirtRig/issues/11)** | YAML, Python, QA, Logistics | Add Zebra ZPL TCP port-9100 host-status (`~HI`/`~HS`) YAML profile ([spec](issues/09-beginner-zpl-label-printer-status-profile.md)) |
| **[#13](https://github.com/WIKKIwk/VirtRig/issues/13)** | Tech Docs, JSON, Research | Add verified schema `2.0` hardware catalog entries & recipes ([spec](issues/11-beginner-hardware-catalog-and-compatibility-recipes.md)) |
| **[#30](https://github.com/WIKKIwk/VirtRig/issues/30)** | Python, Thermal Printing, QA | Expand Virtual Printing Lab media presets & ZPL/ESC/POS command coverage ([spec](issues/23-beginner-printing-media-presets-and-epl2-profile.md)) |

---

## Open Intermediate Issues (`help wanted` — 13 Live on GitHub)

| Issue | Skills | Summary & Local Spec |
| :--- | :--- | :--- |
| **[#5](https://github.com/WIKKIwk/VirtRig/issues/5)** | Python, HTTP/ASGI, Cross-Language | Implement optional localhost HTTP/JSON Control API (`virtrig[api]`) ([spec](issues/05-intermediate-control-api-optional-extra.md)) |
| **[#6](https://github.com/WIKKIwk/VirtRig/issues/6)** | Python stdlib, Serial/TCP | Add zero-dependency `socat -v -x` hexadecimal capture importer ([spec](issues/06-intermediate-socat-hex-capture-importer.md)) |
| **[#7](https://github.com/WIKKIwk/VirtRig/issues/7)** | Python, Lab Automation | Add SCPI-1999 / IEEE 488.2 virtual instrument protocol adapter plugin ([spec](issues/07-intermediate-scpi-adapter-plugin.md)) |
| **[#14](https://github.com/WIKKIwk/VirtRig/issues/14)** | Linux, Automotive, Python, C | Add live SocketCAN CAN FD (64-byte) & `vxcan` interoperability tests ([spec](issues/12-intermediate-socketcan-can-fd-and-vxcan-tests.md)) |
| **[#15](https://github.com/WIKKIwk/VirtRig/issues/15)** | Embedded, CAN, Python | Add virtual CAN ECU profile & `cantools` DBC integration example ([spec](issues/13-intermediate-can-dbc-signal-device-profile.md)) |
| **[#16](https://github.com/WIKKIwk/VirtRig/issues/16)** | Python, Linux CAN, Replay | Add zero-dependency `candump -l` capture importer (`import-trace`) ([spec](issues/14-intermediate-candump-log-capture-importer.md)) |
| **[#17](https://github.com/WIKKIwk/VirtRig/issues/17)** | C++, Qt (`QSerialPort`) | Add independent C++17 / Qt `QSerialPort` transparent serial example ([spec](issues/15-intermediate-cpp-qt-qserialport-interop-example.md)) |
| **[#18](https://github.com/WIKKIwk/VirtRig/issues/18)** | Python, Linux/macOS/Windows | Expand read-only `virtrig hardware doctor` probes for external providers ([spec](issues/16-intermediate-hardware-doctor-provider-diagnostics.md)) |
| **[#27](https://github.com/WIKKIwk/VirtRig/issues/27)** | Go, Telegraf, Modbus, Testing | Verify InfluxData Telegraf `inputs.modbus` compatibility with VirtRig ([spec](issues/20-intermediate-telegraf-modbus-app-compat.md)) |
| **[#28](https://github.com/WIKKIwk/VirtRig/issues/28)** | Python, TSPL2, Pillow | Add TSC TSPL / TSPL2 virtual label printer backend (`tspl_printer`) ([spec](issues/21-intermediate-tspl2-label-printer-backend.md)) |
| **[#29](https://github.com/WIKKIwk/VirtRig/issues/29)** | C#, .NET, Python, ZPL | Add optional external `BinaryKits.Zpl` (.NET) reference renderer backend ([spec](issues/22-intermediate-binarykits-zpl-reference-backend.md)) |
| **[#31](https://github.com/WIKKIwk/VirtRig/issues/31)** | Windows, PowerShell, WSL2, IPP | Verify Windows 10/11 Microsoft IPP Class Driver & WPP compatibility ([spec](issues/24-intermediate-windows-ipp-class-driver-verification.md)) |
| **[#32](https://github.com/WIKKIwk/VirtRig/issues/32)** | Node.js, Java, Go, IPP, mDNS | Add cross-language IPP client interop & controlled AirPrint/mDNS tests ([spec](issues/25-intermediate-cross-platform-printer-clients-and-discovery.md)) |

---

## Open Advanced Issues (`help wanted` — 3 Live on GitHub)

| Issue | Skills | Summary & Local Spec |
| :--- | :--- | :--- |
| **[#19](https://github.com/WIKKIwk/VirtRig/issues/19)** | Windows, C#, Node.js, Python | Verify Windows 11 Secure Boot + HVCI signed virtual COM providers ([spec](issues/17-advanced-windows11-signed-vcom-verification.md)) |
| **[#20](https://github.com/WIKKIwk/VirtRig/issues/20)** | Linux Kernel, Rust, Java, Go | Verify Linux `dummy_hcd` Level 3 USB CDC ACM discovery & hotplug ([spec](issues/18-advanced-linux-dummy-hcd-usb-cdc-acm-discovery.md)) |
| **[#21](https://github.com/WIKKIwk/VirtRig/issues/21)** | Python, BLE, Asyncio | Prototype optional BLE GATT virtualization plugin (`virtrig[bluetooth]` + Google Bumble) ([spec](issues/19-advanced-ble-gatt-virtualization-bumble-prototype.md)) |

---

## Ways to Contribute Without Modifying Core Python Code

| Contribution Type | Where to Start | Guide |
| :--- | :--- | :--- |
| Declarative YAML device profiles | `examples/profiles/` | [`docs/CONTRIBUTING_PROFILES.md`](CONTRIBUTING_PROFILES.md) |
| Audited hardware virtualization catalog entries | `src/virtrig/hardware/catalog.json` | [`CONTRIBUTING.md`](../CONTRIBUTING.md#contributing-to-the-hardware-catalog) |
| Platform verification & compatibility evidence | `docs/audits/` & `docs/hardware/` | [`docs/hardware/SECURITY_AND_PRIVILEGES.md`](hardware/SECURITY_AND_PRIVILEGES.md) |
| Cross-language independent client examples | `scripts/interop/` | [`docs/audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md`](audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md) |
| Protocol adapter plugins | `virtrig.protocols` entry points | [`docs/TUTORIAL_FIRST_ADAPTER.md`](TUTORIAL_FIRST_ADAPTER.md) |
