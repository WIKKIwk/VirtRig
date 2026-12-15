"""Reproducible InfluxData Telegraf v1.41.0 compatibility suite against VirtRig.

Execution mode:
    Full unmodified InfluxData Telegraf binary (``telegraf --config <file>``) using
    the official ``inputs.modbus`` plugin and ``outputs.file`` (JSON format) over real
    local Modbus TCP (``127.0.0.1:<ephemeral>``) and POSIX PTY Modbus RTU endpoints.

Verified scenarios:
    1. Published/target VirtRig package verification & ``inputs.modbus`` typed registers:
       ``UINT16``, signed ``INT16``, ``FLOAT32`` across all four byte/word orders
       (``ABCD``, ``CDAB``, ``BADC``, ``DCBA``), Coils, Discrete Inputs, and live
       VirtRig register updates.
    2. Request coalescing (``optimization = "max_insert"`` vs ``"none"``) against
       VirtRig's default strict ``allow_unmapped_reads: false`` sparse map vs
       contiguous ``holding_register_count`` bank.
    3. Communication timeout (``delay`` exceeding Telegraf's timeout + ``drop_response``)
       and Transaction-ID recovery on a persistent Modbus TCP connection: verifies
       responses remain accurately mapped to their registers after late/dropped frames.
    4. Forced connection failure (``disconnect_mid_frame`` + ``connection_refused``)
       and automatic reconnection with fresh post-outage values.
    5. Concurrent polling from two independent unmodified Telegraf processes against
       a single VirtRig ``modbus_tcp`` simulator.
    6. Modbus RTU over a real POSIX PTY (``controller = "file://<symlink>"``) with
       live state change and clean teardown.
"""

from __future__ import annotations

import json
import math
import struct
import sys
import tempfile
from pathlib import Path
from typing import Any

import pytest
from scripts.app_compat.common import (
    ManagedProcess,
    assert_published_virtrig,
    clean_subprocess_env,
    get_cache_root,
    poll_until,
    write_sanitized_artifact,
)

from virtrig import (
    DeviceConfig,
    EngineConfig,
    FaultRuleConfig,
    SyncSimulationHarness,
    TransportConfig,
)


def _telegraf_bin() -> Path:
    bin_path = get_cache_root() / "telegraf-1.41.0" / "telegraf"
    if not bin_path.is_file():
        pytest.fail(
            f"Telegraf v1.41.0 binary not provisioned at {bin_path}. "
            "Run: python3 scripts/app_compat/run.py telegraf"
        )
    return bin_path


def _encode_float32_words(value: float, order: str) -> tuple[int, int]:
    raw = struct.pack(">f", value)
    a, b, c, d = raw[0], raw[1], raw[2], raw[3]
    mapping = {
        "ABCD": bytes([a, b, c, d]),
        "CDAB": bytes([c, d, a, b]),
        "BADC": bytes([b, a, d, c]),
        "DCBA": bytes([d, c, b, a]),
    }
    ordered = mapping[order]
    return int.from_bytes(ordered[0:2], "big"), int.from_bytes(ordered[2:4], "big")


def _read_json_metrics(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    metrics: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        text = line.strip()
        if not text:
            continue
        try:
            obj = json.loads(text)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and isinstance(obj.get("fields"), dict):
            metrics.append(obj)
    return metrics


def _merged_latest_fields(path: Path, *, min_timestamp: int = 0) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for metric in _read_json_metrics(path):
        ts = int(metric.get("timestamp", 0))
        if ts < min_timestamp:
            continue
        for key, val in metric["fields"].items():
            merged[key] = val
    return merged


def _latest_timestamp(path: Path) -> int:
    metrics = _read_json_metrics(path)
    if not metrics:
        return 0
    return max(int(m.get("timestamp", 0)) for m in metrics)


def _run_telegraf_once(conf_path: Path, *, timeout: float = 15.0) -> tuple[int, str]:
    proc = ManagedProcess(
        [str(_telegraf_bin()), "--config", str(conf_path), "--once"],
        env=clean_subprocess_env(),
        name="telegraf-once",
    )
    proc.start()
    try:
        poll_until(
            lambda: proc.returncode is not None,
            timeout=timeout,
            interval=0.05,
            description="telegraf --once exit",
        )
        rc = proc.returncode
        assert rc is not None
        return rc, proc.logs()
    finally:
        proc.stop()


def test_telegraf_typed_registers_byte_orders_and_live_update() -> None:
    """Verify UINT16, INT16, FLOAT32 (ABCD/CDAB/BADC/DCBA), Coils, Discrete Inputs, and updates."""
    assert_published_virtrig()

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="telegraf_plc",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "unit_ids": [1],
                    "holding_register_count": 32,
                    "holding_registers": {
                        0: 1234,  # UINT16
                        1: 65411,  # INT16 -> -125 (two's complement)
                    },
                    "typed_holding_registers": [
                        {"address": 2, "data_type": "float32", "value": 23.75, "order": "ABCD"},
                        {"address": 4, "data_type": "float32", "value": 415.25, "order": "CDAB"},
                        {"address": 6, "data_type": "float32", "value": -12.5, "order": "BADC"},
                        {"address": 8, "data_type": "float32", "value": 98.75, "order": "DCBA"},
                    ],
                    "coils": {0: True, 1: False},
                    "discrete_inputs": {0: True},
                },
            )
        ]
    )

    with (
        SyncSimulationHarness(cfg) as sim,
        tempfile.TemporaryDirectory(prefix="virtrig-telegraf-typed-") as tmp_str,
    ):
        _, port = sim.get_address("telegraf_plc")
        tmp = Path(tmp_str)
        out_file = tmp / "metrics.jsonl"
        conf_file = tmp / "telegraf.conf"
        conf_file.write_text(
            f"""
[agent]
  interval = "250ms"
  round_interval = false
  flush_interval = "200ms"
  precision = "1ms"
  omit_hostname = true

[[outputs.file]]
  files = ["{out_file.as_posix()}"]
  data_format = "json"
  json_timestamp_units = "1ms"

[[inputs.modbus]]
  name = "virtrig_plc"
  slave_id = 1
  timeout = "1s"
  controller = "tcp://127.0.0.1:{port}"
  configuration_type = "request"

  [[inputs.modbus.request]]
    slave_id = 1
    byte_order = "ABCD"
    register = "holding"
    fields = [
      {{ address = 0, name = "batch_count", type = "UINT16" }},
      {{ address = 1, name = "delta_temp", type = "INT16" }},
      {{ address = 2, name = "temp_abcd", type = "FLOAT32" }},
    ]

  [[inputs.modbus.request]]
    slave_id = 1
    byte_order = "CDAB"
    register = "holding"
    fields = [
      {{ address = 4, name = "voltage_cdab", type = "FLOAT32" }},
    ]

  [[inputs.modbus.request]]
    slave_id = 1
    byte_order = "BADC"
    register = "holding"
    fields = [
      {{ address = 6, name = "offset_badc", type = "FLOAT32" }},
    ]

  [[inputs.modbus.request]]
    slave_id = 1
    byte_order = "DCBA"
    register = "holding"
    fields = [
      {{ address = 8, name = "pressure_dcba", type = "FLOAT32" }},
    ]

  [[inputs.modbus.request]]
    slave_id = 1
    register = "coil"
    fields = [
      {{ address = 0, name = "valve_open", output = "BOOL" }},
      {{ address = 1, name = "alarm_latch", output = "BOOL" }},
    ]

  [[inputs.modbus.request]]
    slave_id = 1
    register = "discrete"
    fields = [
      {{ address = 0, name = "door_closed", output = "BOOL" }},
    ]
""",
            encoding="utf-8",
        )

        proc = ManagedProcess(
            [str(_telegraf_bin()), "--config", str(conf_file)],
            env=clean_subprocess_env(),
            name="telegraf-typed",
        )
        proc.start()
        try:
            initial = poll_until(
                lambda: (
                    f
                    if {
                        "batch_count",
                        "delta_temp",
                        "temp_abcd",
                        "voltage_cdab",
                        "offset_badc",
                        "pressure_dcba",
                        "valve_open",
                        "alarm_latch",
                        "door_closed",
                    }.issubset((f := _merged_latest_fields(out_file)).keys())
                    else None
                ),
                timeout=12.0,
                interval=0.1,
                description="initial Telegraf typed Modbus TCP metrics",
            )
            assert initial["batch_count"] == 1234
            assert initial["delta_temp"] == -125
            assert math.isclose(float(initial["temp_abcd"]), 23.75, abs_tol=1e-4)
            assert math.isclose(float(initial["voltage_cdab"]), 415.25, abs_tol=1e-4)
            assert math.isclose(float(initial["offset_badc"]), -12.5, abs_tol=1e-4)
            assert math.isclose(float(initial["pressure_dcba"]), 98.75, abs_tol=1e-4)
            assert initial["valve_open"] is True
            assert initial["alarm_latch"] is False
            assert initial["door_closed"] is True

            # Live VirtRig state mutation across UINT16, INT16, FLOAT32 ABCD/CDAB, Coil
            w_abcd_hi, w_abcd_lo = _encode_float32_words(31.5, "ABCD")
            w_cdab_hi, w_cdab_lo = _encode_float32_words(420.5, "CDAB")
            marker_ts = _latest_timestamp(out_file) + 1
            sim.set_state(
                "telegraf_plc",
                {
                    "holding_register.0": 5678,
                    "holding_register.1": 42,
                    "holding_register.2": w_abcd_hi,
                    "holding_register.3": w_abcd_lo,
                    "holding_register.4": w_cdab_hi,
                    "holding_register.5": w_cdab_lo,
                    "coil.0": False,
                },
            )

            updated = poll_until(
                lambda: (
                    f
                    if (f := _merged_latest_fields(out_file, min_timestamp=marker_ts)).get(
                        "batch_count"
                    )
                    == 5678
                    and f.get("delta_temp") == 42
                    and math.isclose(float(f.get("temp_abcd", 0.0)), 31.5, abs_tol=1e-4)
                    and math.isclose(float(f.get("voltage_cdab", 0.0)), 420.5, abs_tol=1e-4)
                    and f.get("valve_open") is False
                    else None
                ),
                timeout=10.0,
                interval=0.1,
                description="live-updated Telegraf Modbus TCP metrics",
            )
            assert updated["batch_count"] == 5678
            assert updated["delta_temp"] == 42
            assert updated["valve_open"] is False
        finally:
            write_sanitized_artifact("telegraf_typed.log", proc.logs())
            proc.stop()
            assert not proc.is_running()


def test_telegraf_optimization_max_insert_vs_none() -> None:
    """Verify Telegraf max_insert coalescing against strict sparse vs contiguous VirtRig maps."""
    assert_published_virtrig()

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="sparse_plc",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "unit_ids": [1],
                    "allow_unmapped_reads": False,
                    "holding_registers": {0: 100, 10: 200},
                },
            ),
            DeviceConfig(
                id="contig_plc",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "unit_ids": [1],
                    "holding_register_count": 16,
                    "holding_registers": {0: 100, 10: 200},
                },
            ),
        ]
    )

    def _write_conf(
        path: Path, out_file: Path, port: int, optimization: str, fill: int = 16
    ) -> None:
        opt_block = (
            f'optimization = "{optimization}"\n    optimization_max_register_fill = {fill}'
            if optimization == "max_insert"
            else 'optimization = "none"'
        )
        # Note: configuration_type = "request" with two separate addresses (0 and 10)
        # in one request block coalesces across 1..9 under max_insert, while separate
        # request blocks with optimization = "none" issue two exact single-register reads.
        if optimization == "max_insert":
            req_section = f"""
  [[inputs.modbus.request]]
    slave_id = 1
    byte_order = "ABCD"
    register = "holding"
    {opt_block}
    fields = [
      {{ address = 0, name = "reg_a", type = "UINT16" }},
      {{ address = 10, name = "reg_b", type = "UINT16" }},
    ]
"""
        else:
            req_section = """
  [[inputs.modbus.request]]
    slave_id = 1
    byte_order = "ABCD"
    register = "holding"
    optimization = "none"
    fields = [
      { address = 0, name = "reg_a", type = "UINT16" },
    ]

  [[inputs.modbus.request]]
    slave_id = 1
    byte_order = "ABCD"
    register = "holding"
    optimization = "none"
    fields = [
      { address = 10, name = "reg_b", type = "UINT16" },
    ]
"""
        path.write_text(
            f"""
[agent]
  interval = "1s"
  round_interval = false
  flush_interval = "500ms"
  omit_hostname = true

[[outputs.file]]
  files = ["{out_file.as_posix()}"]
  data_format = "json"

[[inputs.modbus]]
  name = "opt_plc"
  slave_id = 1
  timeout = "1s"
  controller = "tcp://127.0.0.1:{port}"
  configuration_type = "request"
{req_section}
""",
            encoding="utf-8",
        )

    with (
        SyncSimulationHarness(cfg) as sim,
        tempfile.TemporaryDirectory(prefix="virtrig-telegraf-opt-") as tmp_str,
    ):
        _, sparse_port = sim.get_address("sparse_plc")
        _, contig_port = sim.get_address("contig_plc")
        tmp = Path(tmp_str)

        # 1. Sparse strict map + max_insert -> coalesced read across 1..9 hits Modbus Exception 0x02
        out_sparse_coalesced = tmp / "sparse_coalesced.jsonl"
        conf_sparse_coalesced = tmp / "sparse_coalesced.conf"
        _write_conf(conf_sparse_coalesced, out_sparse_coalesced, sparse_port, "max_insert")
        _, logs_sparse_coalesced = _run_telegraf_once(conf_sparse_coalesced)
        assert "illegal data address" in logs_sparse_coalesced.lower() or "exception" in (
            logs_sparse_coalesced.lower()
        ), f"Expected Modbus 0x02 exception for coalesced sparse read:\n{logs_sparse_coalesced}"
        assert _read_json_metrics(out_sparse_coalesced) == []

        # 2. Sparse strict map + optimization="none" (separate requests) -> succeeds cleanly
        out_sparse_none = tmp / "sparse_none.jsonl"
        conf_sparse_none = tmp / "sparse_none.conf"
        _write_conf(conf_sparse_none, out_sparse_none, sparse_port, "none")
        rc_none, logs_none = _run_telegraf_once(conf_sparse_none)
        assert rc_none == 0, f"Telegraf failed on sparse optimization=none:\n{logs_none}"
        fields_none = _merged_latest_fields(out_sparse_none)
        assert fields_none["reg_a"] == 100
        assert fields_none["reg_b"] == 200

        # 3. Contiguous holding_register_count=16 + max_insert -> single coalesced read succeeds
        out_contig = tmp / "contig_coalesced.jsonl"
        conf_contig = tmp / "contig_coalesced.conf"
        _write_conf(conf_contig, out_contig, contig_port, "max_insert")
        rc_contig, logs_contig = _run_telegraf_once(conf_contig)
        assert rc_contig == 0, f"Telegraf failed on contiguous max_insert:\n{logs_contig}"
        fields_contig = _merged_latest_fields(out_contig)
        assert fields_contig["reg_a"] == 100
        assert fields_contig["reg_b"] == 200


def test_telegraf_timeout_and_transaction_id_recovery() -> None:
    """Verify timeout (late delayed response + drop_response) and Transaction-ID integrity."""
    assert_published_virtrig()

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="txid_plc",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "unit_ids": [1],
                    "holding_registers": {0: 1111, 20: 2222, 40: 3333},
                },
            )
        ]
    )

    with (
        SyncSimulationHarness(cfg) as sim,
        tempfile.TemporaryDirectory(prefix="virtrig-telegraf-txid-") as tmp_str,
    ):
        _, port = sim.get_address("txid_plc")
        tmp = Path(tmp_str)
        out_file = tmp / "txid_metrics.jsonl"
        conf_file = tmp / "telegraf_txid.conf"
        conf_file.write_text(
            f"""
[agent]
  interval = "300ms"
  round_interval = false
  flush_interval = "200ms"
  precision = "1ms"
  omit_hostname = true

[[outputs.file]]
  files = ["{out_file.as_posix()}"]
  data_format = "json"
  json_timestamp_units = "1ms"

[[inputs.modbus]]
  name = "txid_plc"
  slave_id = 1
  timeout = "250ms"
  controller = "tcp://127.0.0.1:{port}"
  configuration_type = "request"

  [[inputs.modbus.request]]
    slave_id = 1
    byte_order = "ABCD"
    register = "holding"
    optimization = "none"
    fields = [{{ address = 0, name = "reg_a", type = "UINT16" }}]

  [[inputs.modbus.request]]
    slave_id = 1
    byte_order = "ABCD"
    register = "holding"
    optimization = "none"
    fields = [{{ address = 20, name = "reg_b", type = "UINT16" }}]

  [[inputs.modbus.request]]
    slave_id = 1
    byte_order = "ABCD"
    register = "holding"
    optimization = "none"
    fields = [{{ address = 40, name = "reg_c", type = "UINT16" }}]

  [inputs.modbus.workarounds]
    close_connection_after_gather = false
""",
            encoding="utf-8",
        )

        proc = ManagedProcess(
            [str(_telegraf_bin()), "--config", str(conf_file)],
            env=clean_subprocess_env(),
            name="telegraf-txid",
        )
        proc.start()
        try:
            # 1. Confirm healthy baseline with 3 distinct registers
            baseline = poll_until(
                lambda: (
                    f
                    if (f := _merged_latest_fields(out_file)).get("reg_a") == 1111
                    and f.get("reg_b") == 2222
                    and f.get("reg_c") == 3333
                    else None
                ),
                timeout=10.0,
                interval=0.1,
                description="baseline 3-request Telegraf metrics",
            )
            assert baseline == {"reg_a": 1111, "reg_b": 2222, "reg_c": 3333}

            # 2. Inject late response (450ms delay > 250ms timeout) to stress TXID handling
            sim.inject_fault(
                FaultRuleConfig(
                    id="telegraf_txid_delay",
                    device_id="txid_plc",
                    kind="delay",
                    delay_ms=450,
                )
            )
            poll_until(
                lambda: proc.has_log_matching(r"(i/o timeout|timeout|transaction id)"),
                timeout=8.0,
                interval=0.1,
                description="Telegraf timeout log under delayed late response",
            )

            # 3. Also exercise complete drop_response
            sim.clear_faults(device_id="txid_plc")
            sim.inject_fault(
                FaultRuleConfig(
                    id="telegraf_txid_drop",
                    device_id="txid_plc",
                    kind="drop_response",
                )
            )
            prev_log_len = len(proc.log_lines())
            poll_until(
                lambda: any("timeout" in line.lower() for line in proc.log_lines()[prev_log_len:]),
                timeout=8.0,
                interval=0.1,
                description="Telegraf timeout log under drop_response",
            )

            # 4. Clear faults, assign new distinct sentinel values, and verify zero register shift!
            sim.clear_faults(device_id="txid_plc")
            sim.set_state(
                "txid_plc",
                {
                    "holding_register.0": 4444,
                    "holding_register.20": 5555,
                    "holding_register.40": 6666,
                },
            )
            recovery_ts = _latest_timestamp(out_file) + 1

            recovered = poll_until(
                lambda: (
                    f
                    if (f := _merged_latest_fields(out_file, min_timestamp=recovery_ts)).get(
                        "reg_a"
                    )
                    == 4444
                    and f.get("reg_b") == 5555
                    and f.get("reg_c") == 6666
                    else None
                ),
                timeout=12.0,
                interval=0.1,
                description="post-timeout Transaction-ID recovery with exact register alignment",
            )
            assert recovered["reg_a"] == 4444
            assert recovered["reg_b"] == 5555
            assert recovered["reg_c"] == 6666

            # Confirm consecutive recovered metrics remain aligned (no lingering TXID shift)
            aligned_samples = poll_until(
                lambda: (
                    samples
                    if len(
                        samples := [
                            m
                            for m in _read_json_metrics(out_file)
                            if int(m.get("timestamp", 0)) >= recovery_ts
                            and m["fields"].get("reg_a") == 4444
                        ]
                    )
                    >= 2
                    else None
                ),
                timeout=8.0,
                interval=0.1,
                description="multiple aligned post-recovery samples",
            )
            assert len(aligned_samples) >= 2
        finally:
            write_sanitized_artifact("telegraf_txid.log", proc.logs())
            proc.stop()
            assert not proc.is_running()


def test_telegraf_disconnect_and_connection_refused_recovery() -> None:
    """Verify forced disconnect + connection_refused outage handling and automatic reconnect."""
    assert_published_virtrig()

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="outage_plc",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "unit_ids": [1],
                    "holding_registers": {0: 777},
                },
            )
        ]
    )

    with (
        SyncSimulationHarness(cfg) as sim,
        tempfile.TemporaryDirectory(prefix="virtrig-telegraf-outage-") as tmp_str,
    ):
        _, port = sim.get_address("outage_plc")
        tmp = Path(tmp_str)
        out_file = tmp / "outage_metrics.jsonl"
        conf_file = tmp / "telegraf_outage.conf"
        conf_file.write_text(
            f"""
[agent]
  interval = "250ms"
  round_interval = false
  flush_interval = "200ms"
  precision = "1ms"
  omit_hostname = true

[[outputs.file]]
  files = ["{out_file.as_posix()}"]
  data_format = "json"
  json_timestamp_units = "1ms"

[[inputs.modbus]]
  name = "outage_plc"
  slave_id = 1
  timeout = "400ms"
  controller = "tcp://127.0.0.1:{port}"
  configuration_type = "request"

  [[inputs.modbus.request]]
    slave_id = 1
    byte_order = "ABCD"
    register = "holding"
    fields = [{{ address = 0, name = "status_code", type = "UINT16" }}]
""",
            encoding="utf-8",
        )

        proc = ManagedProcess(
            [str(_telegraf_bin()), "--config", str(conf_file)],
            env=clean_subprocess_env(),
            name="telegraf-outage",
        )
        proc.start()
        try:
            poll_until(
                lambda: _merged_latest_fields(out_file).get("status_code") == 777,
                timeout=10.0,
                interval=0.1,
                description="initial Telegraf status_code=777",
            )

            # Inject forced disconnect followed by connection_refused outage
            log_before_outage = len(proc.log_lines())
            sim.set_refusing_connections("outage_plc", True)
            sim.disconnect_clients("outage_plc")
            poll_until(
                lambda: any(
                    any(
                        tok in line.lower()
                        for tok in (
                            "eof",
                            "connection reset",
                            "connection refused",
                            "broken pipe",
                            "closed",
                        )
                    )
                    for line in proc.log_lines()[log_before_outage:]
                ),
                timeout=8.0,
                interval=0.1,
                description="Telegraf connection error log during outage",
            )

            # Clear outage, mutate register, and confirm automatic reconnect delivers 888
            sim.set_refusing_connections("outage_plc", False)
            sim.set_state("outage_plc", {"holding_register.0": 888})
            recovery_ts = _latest_timestamp(out_file) + 1
            poll_until(
                lambda: (
                    _merged_latest_fields(out_file, min_timestamp=recovery_ts).get("status_code")
                    == 888
                ),
                timeout=12.0,
                interval=0.1,
                description="automatic reconnect delivering updated status_code=888",
            )
        finally:
            write_sanitized_artifact("telegraf_outage.log", proc.logs())
            proc.stop()
            assert not proc.is_running()


def test_telegraf_concurrent_polling_multiple_instances() -> None:
    """Verify two independent Telegraf instances polling the same VirtRig Modbus TCP endpoint."""
    assert_published_virtrig()

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="shared_plc",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "unit_ids": [1],
                    "holding_registers": {0: 100, 1: 300},
                },
            )
        ]
    )

    with (
        SyncSimulationHarness(cfg) as sim,
        tempfile.TemporaryDirectory(prefix="virtrig-telegraf-concurrent-") as tmp_str,
    ):
        _, port = sim.get_address("shared_plc")
        tmp = Path(tmp_str)
        out1 = tmp / "agent1.jsonl"
        out2 = tmp / "agent2.jsonl"
        conf1 = tmp / "agent1.conf"
        conf2 = tmp / "agent2.conf"

        for conf_path, out_path, interval, label in (
            (conf1, out1, "200ms", "agent1"),
            (conf2, out2, "250ms", "agent2"),
        ):
            conf_path.write_text(
                f"""
[agent]
  interval = "{interval}"
  round_interval = false
  flush_interval = "200ms"
  precision = "1ms"
  omit_hostname = true

[[outputs.file]]
  files = ["{out_path.as_posix()}"]
  data_format = "json"
  json_timestamp_units = "1ms"

[[inputs.modbus]]
  name = "{label}"
  slave_id = 1
  timeout = "1s"
  controller = "tcp://127.0.0.1:{port}"
  configuration_type = "request"

  [[inputs.modbus.request]]
    slave_id = 1
    byte_order = "ABCD"
    register = "holding"
    fields = [
      {{ address = 0, name = "ch0", type = "UINT16" }},
      {{ address = 1, name = "ch1", type = "UINT16" }},
    ]
""",
                encoding="utf-8",
            )

        p1 = ManagedProcess(
            [str(_telegraf_bin()), "--config", str(conf1)],
            env=clean_subprocess_env(),
            name="telegraf-c1",
        )
        p2 = ManagedProcess(
            [str(_telegraf_bin()), "--config", str(conf2)],
            env=clean_subprocess_env(),
            name="telegraf-c2",
        )
        p1.start()
        p2.start()
        try:
            poll_until(
                lambda: (
                    _merged_latest_fields(out1).get("ch0") == 100
                    and _merged_latest_fields(out1).get("ch1") == 300
                    and _merged_latest_fields(out2).get("ch0") == 100
                    and _merged_latest_fields(out2).get("ch1") == 300
                ),
                timeout=12.0,
                interval=0.1,
                description="both concurrent Telegraf instances reading initial values",
            )

            ts1 = _latest_timestamp(out1) + 1
            ts2 = _latest_timestamp(out2) + 1
            sim.set_state("shared_plc", {"holding_register.0": 250, "holding_register.1": 450})

            poll_until(
                lambda: (
                    _merged_latest_fields(out1, min_timestamp=ts1).get("ch0") == 250
                    and _merged_latest_fields(out1, min_timestamp=ts1).get("ch1") == 450
                    and _merged_latest_fields(out2, min_timestamp=ts2).get("ch0") == 250
                    and _merged_latest_fields(out2, min_timestamp=ts2).get("ch1") == 450
                ),
                timeout=12.0,
                interval=0.1,
                description="both concurrent Telegraf instances observing live register updates",
            )
        finally:
            write_sanitized_artifact("telegraf_concurrent_1.log", p1.logs())
            write_sanitized_artifact("telegraf_concurrent_2.log", p2.logs())
            p1.stop()
            p2.stop()
            assert not p1.is_running()
            assert not p2.is_running()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX PTY required for Modbus RTU serial test")
def test_telegraf_modbus_rtu_over_posix_pty() -> None:
    """Verify unmodified Telegraf Modbus RTU serial polling over a real VirtRig POSIX PTY."""
    assert_published_virtrig()

    with tempfile.TemporaryDirectory(prefix="virtrig-telegraf-rtu-") as tmp_str:
        tmp = Path(tmp_str)
        pty_link = tmp / "virtrig_rtu.tty"
        out_file = tmp / "rtu_metrics.jsonl"
        conf_file = tmp / "telegraf_rtu.conf"

        cfg = EngineConfig(
            devices=[
                DeviceConfig(
                    id="rtu_meter",
                    protocol="modbus_rtu",
                    transport=TransportConfig(
                        type="pty",
                        options={"symlink": str(pty_link)},
                    ),
                    protocol_options={
                        "unit_ids": [1],
                        "holding_registers": {0: 512, 1: 1024},
                    },
                )
            ]
        )

        with SyncSimulationHarness(cfg) as sim:
            poll_until(
                lambda: pty_link.exists(),
                timeout=5.0,
                interval=0.05,
                description="VirtRig POSIX PTY symlink creation",
            )
            conf_file.write_text(
                f"""
[agent]
  interval = "300ms"
  round_interval = false
  flush_interval = "200ms"
  precision = "1ms"
  omit_hostname = true

[[outputs.file]]
  files = ["{out_file.as_posix()}"]
  data_format = "json"
  json_timestamp_units = "1ms"

[[inputs.modbus]]
  name = "rtu_meter"
  slave_id = 1
  timeout = "1s"
  controller = "file://{pty_link.as_posix()}"
  baud_rate = 9600
  data_bits = 8
  parity = "N"
  stop_bits = 1
  transmission_mode = "RTU"
  configuration_type = "request"

  [[inputs.modbus.request]]
    slave_id = 1
    byte_order = "ABCD"
    register = "holding"
    fields = [
      {{ address = 0, name = "rtu_reg0", type = "UINT16" }},
      {{ address = 1, name = "rtu_reg1", type = "UINT16" }},
    ]
""",
                encoding="utf-8",
            )

            proc = ManagedProcess(
                [str(_telegraf_bin()), "--config", str(conf_file)],
                env=clean_subprocess_env(),
                name="telegraf-rtu",
            )
            proc.start()
            try:
                poll_until(
                    lambda: (
                        _merged_latest_fields(out_file).get("rtu_reg0") == 512
                        and _merged_latest_fields(out_file).get("rtu_reg1") == 1024
                    ),
                    timeout=12.0,
                    interval=0.1,
                    description="Telegraf Modbus RTU initial read over POSIX PTY",
                )

                marker_ts = _latest_timestamp(out_file) + 1
                sim.set_state("rtu_meter", {"holding_register.0": 2048})
                poll_until(
                    lambda: (
                        _merged_latest_fields(out_file, min_timestamp=marker_ts).get("rtu_reg0")
                        == 2048
                    ),
                    timeout=10.0,
                    interval=0.1,
                    description="Telegraf Modbus RTU updated read over POSIX PTY",
                )
            finally:
                write_sanitized_artifact("telegraf_rtu.log", proc.logs())
                proc.stop()
                assert not proc.is_running()

        assert not pty_link.exists(), "POSIX PTY symlink was not cleaned up on shutdown"
