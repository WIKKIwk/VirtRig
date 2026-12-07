# Contributor GitHub Issues (`docs/issues/`)

These specifications are aligned with [`docs/CONTRIBUTION_OPPORTUNITIES.md`](../CONTRIBUTION_OPPORTUNITIES.md).

- **Live GitHub Issues (`#1`–`#7`):** `#1` and `#2` were completed by external contributors (`@qorud02` and `@suirindo`); **`#3`–`#7` remain open on GitHub** and reserved for external contributors.
- **Reviewed Local Issue Drafts (`08`–`19`):** 12 new evidence-backed contribution drafts prepared in Milestone 11 across Beginner, Intermediate, and Advanced levels (incorporating and expanding Milestone 10's staged drafts `D1`–`D4`). These are **staged locally awaiting maintainer approval** before opening on GitHub.

---

## Live & Completed GitHub Issues (`#1`–`#7`)

| Issue | Draft File | Difficulty | Labels | Focus |
| :--- | :--- | :--- | :--- | :--- |
| [#1](https://github.com/WIKKIwk/VirtRig/issues/1) *(Closed via [PR #9](https://github.com/WIKKIwk/VirtRig/pull/9) by [@qorud02](https://github.com/qorud02))* | [`01-good-first-modbus-boundary-conformance.md`](01-good-first-modbus-boundary-conformance.md) | Beginner | `good first issue`, `help wanted`, `testing`, `modbus` | Modbus V1.1b3 quantity & bit-packing boundaries |
| [#2](https://github.com/WIKKIwk/VirtRig/issues/2) *(Closed via [PR #8](https://github.com/WIKKIwk/VirtRig/pull/8) by [@suirindo](https://github.com/suirindo))* | [`02-good-first-mt-sics-edge-formatting.md`](02-good-first-mt-sics-edge-formatting.md) | Beginner | `good first issue`, `help wanted`, `testing`, `mt-sics` | MT-SICS precision `0`/`4`, negative net weights, units |
| [#3](https://github.com/WIKKIwk/VirtRig/issues/3) *(Open)* | [`03-good-first-init-modbus-rtu-template.md`](03-good-first-init-modbus-rtu-template.md) | Beginner | `good first issue`, `help wanted`, `enhancement`, `cli` | `virtrig init modbus_rtu` starter YAML template |
| [#4](https://github.com/WIKKIwk/VirtRig/issues/4) *(Open)* | [`04-good-first-energy-meter-yaml-profile.md`](04-good-first-energy-meter-yaml-profile.md) | Beginner | `good first issue`, `help wanted`, `enhancement`, `device-profile` | Realistic Modbus energy meter YAML profile (`CDAB` float32) |
| [#5](https://github.com/WIKKIwk/VirtRig/issues/5) *(Open)* | [`05-intermediate-control-api-optional-extra.md`](05-intermediate-control-api-optional-extra.md) | Intermediate | `enhancement`, `help wanted`, `architecture` | Optional localhost-only HTTP/JSON Control API (`virtrig[api]`) |
| [#6](https://github.com/WIKKIwk/VirtRig/issues/6) *(Open)* | [`06-intermediate-socat-hex-capture-importer.md`](06-intermediate-socat-hex-capture-importer.md) | Intermediate | `enhancement`, `help wanted`, `recording` | Authorized `socat -v -x` hex log importer (`stdlib` only) |
| [#7](https://github.com/WIKKIwk/VirtRig/issues/7) *(Open)* | [`07-intermediate-scpi-adapter-plugin.md`](07-intermediate-scpi-adapter-plugin.md) | Intermediate | `enhancement`, `help wanted`, `protocol` | SCPI-1999 / IEEE 488.2 instrument adapter plugin |

---

## Staged Local Issue Drafts (`08`–`19` — Pending Maintainer Approval to Open on GitHub)

| Draft | Draft File | Difficulty | Target Skills | Recommended Labels | Focus |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `08` | [`08-beginner-serial-barcode-scanner-yaml-profile.md`](08-beginner-serial-barcode-scanner-yaml-profile.md) | Beginner | YAML, Python, QA, Industrial | `good first issue`, `help wanted`, `enhancement`, `device-profile` | RS-232 / TCP industrial barcode scanner YAML profile & tests |
| `09` | [`09-beginner-zpl-label-printer-status-profile.md`](09-beginner-zpl-label-printer-status-profile.md) | Beginner | YAML, Python, QA, Logistics | `good first issue`, `help wanted`, `enhancement`, `device-profile` | Zebra ZPL TCP port-9100 host-status (`~HI`/`~HS`) YAML profile |
| `10` | [`10-beginner-config-validation-and-error-diagnostics-tests.md`](10-beginner-config-validation-and-error-diagnostics-tests.md) | Beginner | Python, QA, Pydantic | `good first issue`, `help wanted`, `testing`, `cli` | Strict config validation (`extra="forbid"`) & CLI diagnostic tests |
| `11` | [`11-beginner-hardware-catalog-and-compatibility-recipes.md`](11-beginner-hardware-catalog-and-compatibility-recipes.md) | Beginner | Tech Docs, JSON, Research | `good first issue`, `help wanted`, `documentation` | Verified schema 2.0 hardware catalog additions & recipes |
| `12` | [`12-intermediate-socketcan-can-fd-and-vxcan-tests.md`](12-intermediate-socketcan-can-fd-and-vxcan-tests.md) | Intermediate | Linux, Automotive, Python, C | `help wanted`, `enhancement`, `testing` | Live SocketCAN CAN FD (64-byte) & `vxcan` interop tests *(M10 D3)* |
| `13` | [`13-intermediate-can-dbc-signal-device-profile.md`](13-intermediate-can-dbc-signal-device-profile.md) | Intermediate | Embedded, CAN, Python | `help wanted`, `enhancement`, `device-profile` | Virtual CAN ECU profile & `cantools` DBC integration example |
| `14` | [`14-intermediate-candump-log-capture-importer.md`](14-intermediate-candump-log-capture-importer.md) | Intermediate | Python, Linux CAN, Replay | `help wanted`, `enhancement`, `recording` | Zero-dependency `candump -l` capture importer (`import-trace`) |
| `15` | [`15-intermediate-cpp-qt-qserialport-interop-example.md`](15-intermediate-cpp-qt-qserialport-interop-example.md) | Intermediate | C++, Qt (`QSerialPort`) | `help wanted`, `enhancement`, `testing` | Independent C++17 / Qt `QSerialPort` transparent serial example *(M10 D4)* |
| `16` | [`16-intermediate-hardware-doctor-provider-diagnostics.md`](16-intermediate-hardware-doctor-provider-diagnostics.md) | Intermediate | Python, Linux/macOS/Windows | `help wanted`, `enhancement`, `cli` | Read-only `virtrig hardware doctor` probes for external providers |
| `17` | [`17-advanced-windows11-signed-vcom-verification.md`](17-advanced-windows11-signed-vcom-verification.md) | Advanced | Windows, C#, Node.js, Python | `help wanted`, `testing`, `documentation` | Windows 11 Secure Boot + HVCI signed VCOM verification *(M10 D1)* |
| `18` | [`18-advanced-linux-dummy-hcd-usb-cdc-acm-discovery.md`](18-advanced-linux-dummy-hcd-usb-cdc-acm-discovery.md) | Advanced | Linux Kernel, Rust, Java, Go | `help wanted`, `testing`, `documentation` | Linux `dummy_hcd` Level 3 USB CDC ACM discovery & hotplug *(M10 D2)* |
| `19` | [`19-advanced-ble-gatt-virtualization-bumble-prototype.md`](19-advanced-ble-gatt-virtualization-bumble-prototype.md) | Advanced | Python, BLE, Asyncio | `help wanted`, `enhancement`, `architecture`, `protocol` | Optional BLE GATT virtualization plugin (`virtrig[bluetooth]` + Bumble) |
