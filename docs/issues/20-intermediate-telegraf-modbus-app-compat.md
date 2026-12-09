# Draft Issue 20: Verify InfluxData Telegraf `inputs.modbus` Compatibility with VirtRig `v0.6.0` (Timeout, Optimization & Transaction-ID Recovery)

> **Status:** Local draft — awaiting maintainer review before opening remotely on GitHub.

## Problem Statement

Industrial telemetry pipelines widely deploy [InfluxData Telegraf](https://github.com/influxdata/telegraf) (`inputs.modbus`) to poll PLCs, inverters, and meters over Modbus TCP and Modbus RTU. Upstream Telegraf issue history documents real-world failure modes—including Modbus TCP transaction-ID desynchronization after timeouts and coalesced register-optimization edge cases—that are difficult to reproduce reliably without physical hardware.

VirtRig `v0.6.0` has already been verified against unmodified Node-RED `5.0.10`, Home Assistant Core `2026.12.1`, and FUXA `v1.3.6`, but Go-based telemetry agents (`telegraf`, `prometheus/modbus_exporter`) have not yet been independently executed and documented.

## Evidence & Upstream References

- InfluxData Telegraf repository (MIT): <https://github.com/influxdata/telegraf>
- Official `inputs.modbus` plugin documentation: <https://github.com/influxdata/telegraf/tree/master/plugins/inputs/modbus>
- Upstream transaction-ID & timeout recovery discussions:
  - <https://github.com/influxdata/telegraf/issues/14317>
  - <https://github.com/influxdata/telegraf/issues/20091>
- VirtRig Milestone 15 verification report & format reference:
  - `docs/audits/APPLICATION_COMPATIBILITY_REPORT.md`
  - `docs/portal/hardware-hub/applications.md`

## Why This Task Matters

- Expands VirtRig's verified real-world application matrix into the **Go / observability / time-series telemetry** ecosystem without adding any runtime dependencies to VirtRig.
- Gives Telegraf operators a reproducible local recipe to test `configuration_type = "request"`, `optimization = "max_insert"` vs. `"none"`, byte-order decoding (`ABCD`/`CDAB`/`BADC`/`DCBA`), and deterministic timeout/reconnect behavior before deploying to plant-floor PLCs.

## Current VirtRig Behavior

VirtRig `v0.6.0` supports `modbus_tcp` (`tcp`) and `modbus_rtu` (`tcp`, POSIX `pty`, `serial`), typed multi-register encoding (`ABCD`/`CDAB`/`BADC`/`DCBA`), strict vs. permissive unmapped reads (`allow_unmapped_reads`, `holding_register_count`), and deterministic faults (`drop_response`, `delay`, `disconnect_mid_frame`, `connection_refused`). Telegraf has **not** yet been executed against `virtrig==0.6.0`.

## Relevant Files & Architecture

- `docs/portal/hardware-hub/applications.md` — Hardware Hub Application Compatibility page.
- `docs/audits/APPLICATION_COMPATIBILITY_REPORT.md` — Verification methodology and reporting template.
- `examples/` — Optional standalone Telegraf `.conf` + VirtRig `.yaml` example (zero VirtRig imports in Telegraf).

## Scope & Non-Goals

**In scope:**
- Install unmodified upstream `telegraf` and published PyPI `virtrig==0.6.0` in an isolated environment (Linux, macOS, or Windows).
- Verify `inputs.modbus` (`--once` and continuous polling with `outputs.file` JSON/line-protocol) against VirtRig `modbus_tcp` (and optionally `modbus_rtu` over POSIX PTY on Linux/macOS):
  1. Initial read of `UINT16`, `INT16`, and `FLOAT32` (`ABCD` and `CDAB`).
  2. Live VirtRig register state change reflected in subsequent Telegraf output.
  3. Behavior under `optimization = "max_insert"` against sparse vs. contiguous (`holding_register_count`) VirtRig register maps.
  4. Behavior under VirtRig `drop_response` timeout and forced disconnect / `connection_refused`, plus automatic recovery once faults clear.
- Document exact versions, commands, Telegraf `.conf`, VirtRig `.yaml`, observed outputs, and any confirmed upstream or VirtRig nuances in `docs/portal/hardware-hub/applications.md`.

**Non-goals:**
- Do not modify Telegraf source code or fork `inputs.modbus`.
- Do not add Go or Telegraf as required dependencies of VirtRig's core pytest suite.
- Do not install privileged kernel drivers or test against production PLCs.

## Required Environment & Dependencies

- Published `virtrig>=0.6.0` (`pip install virtrig`).
- Official `telegraf` binary (Linux/macOS/Windows) or container.
- No elevated privileges required for `tcp` or POSIX `pty`.

## Difficulty Level

**Intermediate** (no changes to VirtRig core required unless a genuine VirtRig Modbus defect is reproduced).

## Measurable Acceptance Criteria

1. Unmodified `telegraf` connects to published `virtrig>=0.6.0` over a real local TCP endpoint (`127.0.0.1:<port>`) and emits expected line-protocol/JSON metrics for `UINT16` and `FLOAT32` registers.
2. Live register update, `drop_response` timeout, `connection_refused` outage, and post-fault recovery are executed and recorded with actual outputs.
3. Coalescing (`optimization = "max_insert"` vs. `"none"`) behavior against VirtRig's default `allow_unmapped_reads: false` is verified and documented honestly.
4. `docs/portal/hardware-hub/applications.md` is updated with a reproducible recipe and exact tested versions, passing `uv run zensical build --clean --strict` and `uv run python scripts/verify_docs_site.py`.

## Security & Privilege Restrictions

- Synthetic register values only.
- Loopback (`127.0.0.1`) or user-owned POSIX PTY endpoints only.
- No production network targets, credentials, or privileged drivers.

## Recommended GitHub Labels

`help wanted`, `testing`, `documentation`, `modbus`
