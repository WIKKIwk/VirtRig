# Contributor GitHub Issues (`docs/issues/`)

These specifications are aligned with [`docs/CONTRIBUTION_OPPORTUNITIES.md`](../CONTRIBUTION_OPPORTUNITIES.md) and published on GitHub for external contributors (verified unimplemented as of `v0.5.0-rc.1`).

| Issue | Draft File | Difficulty | Labels | Focus |
| :--- | :--- | :--- | :--- | :--- |
| [#1](https://github.com/WIKKIwk/VirtRig/issues/1) *(Closed via [PR #9](https://github.com/WIKKIwk/VirtRig/pull/9) by [@qorud02](https://github.com/qorud02))* | [`01-good-first-modbus-boundary-conformance.md`](01-good-first-modbus-boundary-conformance.md) | Beginner | `good first issue`, `help wanted`, `testing`, `modbus` | Modbus V1.1b3 quantity & bit-packing boundaries |
| [#2](https://github.com/WIKKIwk/VirtRig/issues/2) *(Closed via [PR #8](https://github.com/WIKKIwk/VirtRig/pull/8) by [@suirindo](https://github.com/suirindo))* | [`02-good-first-mt-sics-edge-formatting.md`](02-good-first-mt-sics-edge-formatting.md) | Beginner | `good first issue`, `help wanted`, `testing`, `mt-sics` | MT-SICS precision `0`/`4`, negative net weights, units |
| [#3](https://github.com/WIKKIwk/VirtRig/issues/3) | [`03-good-first-init-modbus-rtu-template.md`](03-good-first-init-modbus-rtu-template.md) | Beginner | `good first issue`, `help wanted`, `enhancement`, `cli` | `virtrig init modbus_rtu` starter YAML template |
| [#4](https://github.com/WIKKIwk/VirtRig/issues/4) | [`04-good-first-energy-meter-yaml-profile.md`](04-good-first-energy-meter-yaml-profile.md) | Beginner | `good first issue`, `help wanted`, `enhancement`, `device-profile` | Realistic Modbus energy meter YAML profile (`CDAB` float32) |
| [#5](https://github.com/WIKKIwk/VirtRig/issues/5) | [`05-intermediate-control-api-optional-extra.md`](05-intermediate-control-api-optional-extra.md) | Intermediate | `enhancement`, `help wanted`, `architecture` | Optional localhost-only HTTP/JSON Control API (`virtrig[api]`) |
| [#6](https://github.com/WIKKIwk/VirtRig/issues/6) | [`06-intermediate-socat-hex-capture-importer.md`](06-intermediate-socat-hex-capture-importer.md) | Intermediate | `enhancement`, `help wanted`, `recording` | Authorized `socat -v -x` hex log importer (`stdlib` only) |
| [#7](https://github.com/WIKKIwk/VirtRig/issues/7) | [`07-intermediate-scpi-adapter-plugin.md`](07-intermediate-scpi-adapter-plugin.md) | Intermediate | `enhancement`, `help wanted`, `protocol` | SCPI-1999 / IEEE 488.2 instrument adapter plugin |

> **Milestone 10 Staged Drafts:** Four additional evidence-backed hardware ecosystem opportunities (`D1`–`D4`: Windows 11 Secure Boot COM bench testing, Linux `dummy_hcd` Level 3 CDC ACM recipe, SocketCAN CAN FD/`vxcan` tests, and independent serial client/catalog additions) are documented in [`docs/CONTRIBUTION_OPPORTUNITIES.md`](../CONTRIBUTION_OPPORTUNITIES.md) and are **not** yet opened on GitHub pending maintainer approval.
