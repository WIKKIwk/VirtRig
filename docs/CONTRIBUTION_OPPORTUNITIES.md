# Contribution Opportunities

> **Last audited:** 2026-12-07 against `v0.5.0` (`main`, Milestone 11).  
> Every task below is grounded in verified developer issues or primary protocol/OS specifications. **Maintainers preserve these opportunities for external contributors**—you do not need to modify VirtRig's simulation core to make a high-impact contribution.

All contributions must follow VirtRig's engineering principles: **verify real problems first, reuse maintained Apache-2.0-compatible libraries before writing custom code, keep core dependencies minimal, never weaken OS security (Secure Boot / HVCI / SIP), and validate against real OS endpoints and independent clients.**

---

## Completed External Contributions

- **B1. Modbus V1.1b3 Quantity & Bit-Packing Boundary Conformance Tests** — Completed by [@qorud02](https://github.com/qorud02) in [PR #9](https://github.com/WIKKIwk/VirtRig/pull/9) (closing [Issue #1](https://github.com/WIKKIwk/VirtRig/issues/1)).
- **B2. MT-SICS Precision, Unit & Negative-Weight Edge Tests** — Completed by [@suirindo](https://github.com/suirindo) in [PR #8](https://github.com/WIKKIwk/VirtRig/pull/8) (closing [Issue #2](https://github.com/WIKKIwk/VirtRig/issues/2)).

---

## Currently Open on GitHub (`#3`–`#7`)

You can start working on any of these live GitHub issues right away—leave a quick comment on the issue to coordinate with maintainers:

| Issue | Difficulty | Skills | Summary & Spec |
| :--- | :--- | :--- | :--- |
| **[#3](https://github.com/WIKKIwk/VirtRig/issues/3)** | Beginner | Python, YAML, CLI | Add `virtrig init modbus_rtu` starter YAML profile template ([spec](issues/03-good-first-init-modbus-rtu-template.md)) |
| **[#4](https://github.com/WIKKIwk/VirtRig/issues/4)** | Beginner | YAML, Modbus, Testing | Add synthetic Modbus energy meter YAML device profile (`CDAB` `FLOAT32`) ([spec](issues/04-good-first-energy-meter-yaml-profile.md)) |
| **[#5](https://github.com/WIKKIwk/VirtRig/issues/5)** | Intermediate | Python, HTTP/ASGI, Cross-Language | Implement optional localhost HTTP/JSON Control API (`virtrig[api]`) ([spec](issues/05-intermediate-control-api-optional-extra.md)) |
| **[#6](https://github.com/WIKKIwk/VirtRig/issues/6)** | Intermediate | Python stdlib, Serial/TCP | Add zero-dependency `socat -v -x` hexadecimal capture importer ([spec](issues/06-intermediate-socat-hex-capture-importer.md)) |
| **[#7](https://github.com/WIKKIwk/VirtRig/issues/7)** | Intermediate | Python, Lab Automation | Add SCPI-1999 / IEEE 488.2 virtual instrument protocol adapter plugin ([spec](issues/07-intermediate-scpi-adapter-plugin.md)) |

---

## Reviewed Local Contribution Drafts (`08`–`19`, Staged for Maintainer Publishing)

> **Note:** These 12 fully specified drafts live under [`docs/issues/`](issues/README.md) awaiting maintainer approval to be opened on GitHub. They span Python, C/C++, Rust, Go, JavaScript/TypeScript, C#, Java, Linux, Windows, Embedded, Industrial Automation, QA, and Technical Documentation.

### Beginner Opportunities (`08`–`11`)
- **08 — RS-232 / TCP Industrial Barcode Scanner YAML Profile & Tests:** Declarative `generic_tcp` profile with trigger/status/no-read paths and real loopback tests. ([Full spec](issues/08-beginner-serial-barcode-scanner-yaml-profile.md))
- **09 — Zebra ZPL TCP Port-9100 Host-Status Label Printer Profile:** Clean-room `~HI`/`~HS`/`^XA...^XZ` status responder with state-driven paper-out/head-up faults (non-rendering). ([Full spec](issues/09-beginner-zpl-label-printer-status-profile.md))
- **10 — Strict Config Validation & CLI Diagnostic Tests:** Parametrized negative/boundary tests covering `extra="forbid"`, `serial`/`socketcan` options, `FaultRuleConfig`, and `virtrig hardware` CLI diagnostics. ([Full spec](issues/10-beginner-config-validation-and-error-diagnostics-tests.md))
- **11 — Verified Hardware Catalog Entries & Compatibility Recipes:** Add 2–4 verified schema `2.0` external tools (`escpresso`, `pyllrp`, `cantools`, `canopen`) to `src/virtrig/hardware/catalog.json` and `docs/hardware/`. ([Full spec](issues/11-beginner-hardware-catalog-and-compatibility-recipes.md))

### Intermediate Opportunities (`12`–`16`)
- **12 — SocketCAN CAN FD (64-Byte) & `vxcan` Interoperability Tests:** Live Linux `vcan0` CAN FD (`BRS`/`ESI`) round-trips against `can-utils` and `python-can`, plus optional `vxcan` namespace verification. ([Full spec](issues/12-intermediate-socketcan-can-fd-and-vxcan-tests.md))
- **13 — Declarative Virtual CAN ECU Profile & `cantools` DBC Example:** Synthetic DBC + `transport.type: socketcan` YAML profile + independent `cantools`/`python-can` client with fault injection. ([Full spec](issues/13-intermediate-can-dbc-signal-device-profile.md))
- **14 — Zero-Dependency `candump -l` Capture Importer:** Pure-Python stdlib importer turning authorized `candump -l` logs into redacted VirtRig JSONL traces (`virtrig import-trace --format candump`). ([Full spec](issues/14-intermediate-candump-log-capture-importer.md))
- **15 — Independent C++17 / Qt `QSerialPort` Transparent Serial Example:** Standalone zero-VirtRig-import `QSerialPort` client verifying POSIX PTY round-trip and documenting `QSerialPortInfo::availablePorts()`. ([Full spec](issues/15-intermediate-cpp-qt-qserialport-interop-example.md))
- **16 — Expand Read-Only `virtrig hardware doctor` Diagnostics:** Add safe, zero-privilege detection probes for `can-utils`, `ser2net`, `ippserver`, `/dev/uhid`, `/dev/vhci`, and optional Python packages. ([Full spec](issues/16-intermediate-hardware-doctor-provider-diagnostics.md))

### Advanced Opportunities (`17`–`19`)
- **17 — Windows 11 Secure Boot + HVCI Signed Virtual COM Verification:** Independent bench verification of Microsoft-signed VCOM providers (`SerialLoom` / WHQL VSP) with `transport.type: serial` across `pyserial`, `.NET`, and `Node.js` (zero driver bundling; Secure Boot/HVCI kept enabled). ([Full spec](issues/17-advanced-windows11-signed-vcom-verification.md))
- **18 — Linux `dummy_hcd` Level 3 USB CDC ACM Discovery & Hotplug:** Reproduce `/dev/ttyGS0` ↔ `/dev/ttyACM0` + `/dev/serial/by-id/*` automatic discovery and `UDC` unbind/rebind hotplug across `pyserial`, `serialport-rs`, `Node.js`, and `jSerialComm`. ([Full spec](issues/18-advanced-linux-dummy-hcd-usb-cdc-acm-discovery.md))
- **19 — Optional BLE GATT Virtualization Plugin (`virtrig[bluetooth]` + Google Bumble):** Zero-core-dependency optional plugin using Apache-2.0 `google/bumble` + RootCanal/virtual HCI verified against unmodified `bleak` clients without physical Bluetooth hardware. ([Full spec](issues/19-advanced-ble-gatt-virtualization-bumble-prototype.md))

---

## Ways to Contribute Without Modifying Core Python Code

| Contribution Type | Where to Start | Guide |
| :--- | :--- | :--- |
| Declarative YAML device profiles | `examples/profiles/` | [`docs/CONTRIBUTING_PROFILES.md`](CONTRIBUTING_PROFILES.md) |
| Audited hardware virtualization catalog entries | `src/virtrig/hardware/catalog.json` | [`CONTRIBUTING.md`](../CONTRIBUTING.md#contributing-to-the-hardware-catalog) |
| Platform verification & compatibility evidence | `docs/audits/` & `docs/hardware/` | [`docs/hardware/SECURITY_AND_PRIVILEGES.md`](hardware/SECURITY_AND_PRIVILEGES.md) |
| Cross-language independent client examples | `scripts/interop/` | [`docs/audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md`](audits/TRANSPARENT_SERIAL_AND_SOCKETCAN_INTEROP.md) |
| Protocol adapter plugins | `virtrig.protocols` entry points | [`docs/TUTORIAL_FIRST_ADAPTER.md`](TUTORIAL_FIRST_ADAPTER.md) |
