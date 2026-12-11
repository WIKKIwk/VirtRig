# Contributor GitHub Issues (`docs/issues/`)

These specifications are aligned with [`docs/CONTRIBUTION_OPPORTUNITIES.md`](../CONTRIBUTION_OPPORTUNITIES.md).

- **Completed External Contributions (`#1`, `#2`, `#12`):** Closed via merged external PRs from [@qorud02](https://github.com/qorud02) ([PR #9](https://github.com/WIKKIwk/VirtRig/pull/9)), [@suirindo](https://github.com/suirindo) ([PR #8](https://github.com/WIKKIwk/VirtRig/pull/8)), and [@Tarun160706](https://github.com/Tarun160706) ([PR #22](https://github.com/WIKKIwk/VirtRig/pull/22)).
- **Live Open Community Issues (`16` total — `#3`–`#7`, `#10`–`#11`, `#13`–`#21`):** All published on GitHub and reserved for external contributors (`5` Beginner / `good first issue`, `8` Intermediate, `3` Advanced).

---

## Published GitHub Issues (`#1`–`#7`, `#10`–`#21`)

| GitHub Issue | Spec File | Difficulty | Labels | Focus |
| :--- | :--- | :--- | :--- | :--- |
| [#1](https://github.com/WIKKIwk/VirtRig/issues/1) *(Closed via [PR #9](https://github.com/WIKKIwk/VirtRig/pull/9) by [@qorud02](https://github.com/qorud02))* | [`01-good-first-modbus-boundary-conformance.md`](01-good-first-modbus-boundary-conformance.md) | Beginner | `good first issue`, `help wanted`, `testing`, `modbus` | Modbus V1.1b3 quantity & bit-packing boundaries |
| [#2](https://github.com/WIKKIwk/VirtRig/issues/2) *(Closed via [PR #8](https://github.com/WIKKIwk/VirtRig/pull/8) by [@suirindo](https://github.com/suirindo))* | [`02-good-first-mt-sics-edge-formatting.md`](02-good-first-mt-sics-edge-formatting.md) | Beginner | `good first issue`, `help wanted`, `testing`, `mt-sics` | MT-SICS precision `0`/`4`, negative net weights, units |
| [#3](https://github.com/WIKKIwk/VirtRig/issues/3) *(Open)* | [`03-good-first-init-modbus-rtu-template.md`](03-good-first-init-modbus-rtu-template.md) | Beginner | `good first issue`, `help wanted`, `enhancement`, `cli` | `virtrig init modbus_rtu` starter YAML template |
| [#4](https://github.com/WIKKIwk/VirtRig/issues/4) *(Open)* | [`04-good-first-energy-meter-yaml-profile.md`](04-good-first-energy-meter-yaml-profile.md) | Beginner | `good first issue`, `help wanted`, `enhancement`, `device-profile` | Realistic Modbus energy meter YAML profile (`CDAB` float32) |
| [#5](https://github.com/WIKKIwk/VirtRig/issues/5) *(Open)* | [`05-intermediate-control-api-optional-extra.md`](05-intermediate-control-api-optional-extra.md) | Intermediate | `enhancement`, `help wanted`, `architecture` | Optional localhost-only HTTP/JSON Control API (`virtrig[api]`) |
| [#6](https://github.com/WIKKIwk/VirtRig/issues/6) *(Open)* | [`06-intermediate-socat-hex-capture-importer.md`](06-intermediate-socat-hex-capture-importer.md) | Intermediate | `enhancement`, `help wanted`, `recording` | Authorized `socat -v -x` hex log importer (`stdlib` only) |
| [#7](https://github.com/WIKKIwk/VirtRig/issues/7) *(Open)* | [`07-intermediate-scpi-adapter-plugin.md`](07-intermediate-scpi-adapter-plugin.md) | Intermediate | `enhancement`, `help wanted`, `protocol` | SCPI-1999 / IEEE 488.2 instrument adapter plugin |
| [#10](https://github.com/WIKKIwk/VirtRig/issues/10) *(Open)* | [`08-beginner-serial-barcode-scanner-yaml-profile.md`](08-beginner-serial-barcode-scanner-yaml-profile.md) | Beginner | `good first issue`, `help wanted`, `enhancement`, `device-profile` | RS-232 / TCP industrial barcode scanner YAML profile & tests |
| [#11](https://github.com/WIKKIwk/VirtRig/issues/11) *(Open)* | [`09-beginner-zpl-label-printer-status-profile.md`](09-beginner-zpl-label-printer-status-profile.md) | Beginner | `good first issue`, `help wanted`, `enhancement`, `device-profile` | Zebra ZPL TCP port-9100 host-status (`~HI`/`~HS`) YAML profile |
| [#12](https://github.com/WIKKIwk/VirtRig/issues/12) *(Closed via [PR #22](https://github.com/WIKKIwk/VirtRig/pull/22) by [@Tarun160706](https://github.com/Tarun160706))* | [`10-beginner-config-validation-and-error-diagnostics-tests.md`](10-beginner-config-validation-and-error-diagnostics-tests.md) | Beginner | `good first issue`, `help wanted`, `testing`, `cli` | Strict config validation (`extra="forbid"`) & CLI diagnostic tests |
| [#13](https://github.com/WIKKIwk/VirtRig/issues/13) *(Open)* | [`11-beginner-hardware-catalog-and-compatibility-recipes.md`](11-beginner-hardware-catalog-and-compatibility-recipes.md) | Beginner | `good first issue`, `help wanted`, `documentation` | Verified schema 2.0 hardware catalog additions & recipes |
| [#14](https://github.com/WIKKIwk/VirtRig/issues/14) *(Open)* | [`12-intermediate-socketcan-can-fd-and-vxcan-tests.md`](12-intermediate-socketcan-can-fd-and-vxcan-tests.md) | Intermediate | `help wanted`, `enhancement`, `testing` | Live SocketCAN CAN FD (64-byte) & `vxcan` interop tests |
| [#15](https://github.com/WIKKIwk/VirtRig/issues/15) *(Open)* | [`13-intermediate-can-dbc-signal-device-profile.md`](13-intermediate-can-dbc-signal-device-profile.md) | Intermediate | `help wanted`, `enhancement`, `device-profile` | Virtual CAN ECU profile & `cantools` DBC integration example |
| [#16](https://github.com/WIKKIwk/VirtRig/issues/16) *(Open)* | [`14-intermediate-candump-log-capture-importer.md`](14-intermediate-candump-log-capture-importer.md) | Intermediate | `help wanted`, `enhancement`, `recording` | Zero-dependency `candump -l` capture importer (`import-trace`) |
| [#17](https://github.com/WIKKIwk/VirtRig/issues/17) *(Open)* | [`15-intermediate-cpp-qt-qserialport-interop-example.md`](15-intermediate-cpp-qt-qserialport-interop-example.md) | Intermediate | `help wanted`, `enhancement`, `testing` | Independent C++17 / Qt `QSerialPort` transparent serial example |
| [#18](https://github.com/WIKKIwk/VirtRig/issues/18) *(Open)* | [`16-intermediate-hardware-doctor-provider-diagnostics.md`](16-intermediate-hardware-doctor-provider-diagnostics.md) | Intermediate | `help wanted`, `enhancement`, `cli` | Read-only `virtrig hardware doctor` probes for external providers |
| [#19](https://github.com/WIKKIwk/VirtRig/issues/19) *(Open)* | [`17-advanced-windows11-signed-vcom-verification.md`](17-advanced-windows11-signed-vcom-verification.md) | Advanced | `help wanted`, `testing`, `documentation` | Windows 11 Secure Boot + HVCI signed VCOM verification |
| [#20](https://github.com/WIKKIwk/VirtRig/issues/20) *(Open)* | [`18-advanced-linux-dummy-hcd-usb-cdc-acm-discovery.md`](18-advanced-linux-dummy-hcd-usb-cdc-acm-discovery.md) | Advanced | `help wanted`, `testing`, `documentation` | Linux `dummy_hcd` Level 3 USB CDC ACM discovery & hotplug |
| [#21](https://github.com/WIKKIwk/VirtRig/issues/21) *(Open)* | [`19-advanced-ble-gatt-virtualization-bumble-prototype.md`](19-advanced-ble-gatt-virtualization-bumble-prototype.md) | Advanced | `help wanted`, `enhancement`, `architecture`, `protocol` | Optional BLE GATT virtualization plugin (`virtrig[bluetooth]` + Bumble) |

---

## Local Staged Drafts (Awaiting Maintainer Review — Not Yet Published on GitHub)

| Draft | Spec File | Difficulty | Recommended Labels | Focus |
| :--- | :--- | :--- | :--- | :--- |
| Draft 20 | [`20-intermediate-telegraf-modbus-app-compat.md`](20-intermediate-telegraf-modbus-app-compat.md) | Intermediate | `help wanted`, `testing`, `documentation`, `modbus` | Unmodified InfluxData Telegraf `inputs.modbus` compatibility, coalescing & timeout recovery against `v0.6.0` |
| Draft 21 | [`21-intermediate-tspl2-label-printer-backend.md`](21-intermediate-tspl2-label-printer-backend.md) | Intermediate | `help wanted`, `enhancement`, `protocol`, `printing` | TSC TSPL / TSPL2 parser & Pillow rendering backend (`tspl_printer`) |
| Draft 22 | [`22-intermediate-binarykits-zpl-reference-backend.md`](22-intermediate-binarykits-zpl-reference-backend.md) | Intermediate | `help wanted`, `enhancement`, `testing`, `printing` | Optional `.NET` `BinaryKits.Zpl` external subprocess reference renderer & diff suite |
| Draft 23 | [`23-beginner-printing-media-presets-and-epl2-profile.md`](23-beginner-printing-media-presets-and-epl2-profile.md) | Beginner | `good first issue`, `help wanted`, `enhancement`, `printing` | Additional industrial media presets and ZPL/ESC-POS command coverage tests |
| Draft 24 | [`24-intermediate-windows-ipp-class-driver-verification.md`](24-intermediate-windows-ipp-class-driver-verification.md) | Intermediate | `help wanted`, `testing`, `documentation`, `windows`, `printing` | Live Windows 10/11 Microsoft IPP Class Driver & WPP verification against Linux/WSL2 VirtRig IPP |
| Draft 25 | [`25-intermediate-cross-platform-printer-clients-and-discovery.md`](25-intermediate-cross-platform-printer-clients-and-discovery.md) | Intermediate | `help wanted`, `testing`, `printing`, `interop` | Non-Python IPP client interop (Node.js/Java/Go) & controlled `_universal` AirPrint/mDNS TXT testing |
