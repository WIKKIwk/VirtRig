"""Reproducible Prometheus Modbus Exporter (RichiH/modbus_exporter v0.5.0) compatibility suite.

Execution mode:
    Full unmodified Apache-2.0 Go ``modbus_exporter`` HTTP server binary
    (``modbus_exporter --config.file=<yml> --web.listen-address=127.0.0.1:<port>``)
    scraping real VirtRig ``modbus_tcp`` endpoints via ``GET /modbus?target=...&module=...``.

Verified scenarios:
    1. Typed registers across all four Modbus function codes and endiannesses:
       ``FC3`` holding registers (``uint16``, signed ``int16``, ``float32`` in
       ``big``/ABCD, ``mixed``/CDAB, ``yolo``/BADC, ``little``/DCBA, ``factor`` scaling,
       and ``specialValues`` -> ``modbus_special_value_caught``), ``FC4`` input registers,
       ``FC1`` coils, and ``FC2`` discrete inputs, plus live VirtRig state mutations.
    2. Multi-unit routing via ``sub_target`` (Unit ID 1 vs Unit ID 2) through one exporter.
    3. Fault injection: ``drop_response`` timeout (HTTP 500 scrape failure) + automatic
       recovery, and ``connection_refused`` outage (HTTP 500) + automatic reconnect.
    4. Concurrent HTTP scrapes (8 parallel Prometheus scrapes) against one VirtRig endpoint
       with clean process teardown.
"""

from __future__ import annotations

import concurrent.futures
import math
import re
import struct
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest
from scripts.app_compat.common import (
    ManagedProcess,
    assert_published_virtrig,
    clean_subprocess_env,
    get_cache_root,
    pick_free_port,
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

_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_METRIC_LINE_RE = re.compile(
    r"^([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{([^}]*)\})?\s+([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?|NaN|[+-]?Inf)$"
)


def _exporter_bin() -> Path:
    bin_path = get_cache_root() / "prometheus-modbus-0.5.0" / "modbus_exporter"
    if not bin_path.is_file():
        pytest.fail(
            f"Prometheus modbus_exporter v0.5.0 not provisioned at {bin_path}. "
            "Run: python3 scripts/app_compat/run.py prometheus_modbus"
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


def _http_get_text(url: str, *, timeout: float = 5.0) -> tuple[int, str]:
    req = urllib.request.Request(url, method="GET")
    try:
        with _LOCAL_OPENER.open(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return exc.code, body


def _parse_prometheus_metrics(text: str) -> dict[str, float]:
    metrics: dict[str, float] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        match = _METRIC_LINE_RE.match(line)
        if match:
            metrics[match.group(1)] = float(match.group(3))
    return metrics


def _start_exporter(conf_path: Path, listen_port: int, name: str) -> ManagedProcess:
    proc = ManagedProcess(
        [
            str(_exporter_bin()),
            f"--config.file={conf_path}",
            f"--web.listen-address=127.0.0.1:{listen_port}",
            "--log.level=info",
        ],
        env=clean_subprocess_env(),
        name=name,
    )
    proc.start()
    poll_until(
        lambda: _http_get_text(f"http://127.0.0.1:{listen_port}/metrics", timeout=2.0)[0] == 200,
        timeout=10.0,
        interval=0.1,
        description=f"modbus_exporter HTTP /metrics readiness on port {listen_port}",
    )
    return proc


def test_prometheus_modbus_typed_registers_endianness_and_live_update() -> None:
    """Verify FC1/FC2/FC3/FC4, all 4 float32 endiannesses, factor, specialValues & live update."""
    assert_published_virtrig()
    exporter_port = pick_free_port()

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="prom_plc",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "unit_ids": [1],
                    "holding_register_count": 32,
                    "holding_registers": {
                        0: 1234,  # uint16
                        1: 65411,  # int16 -> -125
                        10: 65535,  # int16 -> -1 (specialValue sentinel)
                    },
                    "typed_holding_registers": [
                        {"address": 2, "data_type": "float32", "value": 23.75, "order": "ABCD"},
                        {"address": 4, "data_type": "float32", "value": 415.25, "order": "CDAB"},
                        {"address": 6, "data_type": "float32", "value": -12.5, "order": "BADC"},
                        {"address": 8, "data_type": "float32", "value": 98.75, "order": "DCBA"},
                    ],
                    "input_registers": {0: 250},
                    "coils": {0: True, 1: False},
                    "discrete_inputs": {0: True},
                },
            )
        ]
    )

    with (
        SyncSimulationHarness(cfg) as sim,
        tempfile.TemporaryDirectory(prefix="virtrig-prom-modbus-") as tmp_str,
    ):
        _, mb_port = sim.get_address("prom_plc")
        conf_path = Path(tmp_str) / "modbus.yml"
        # Note: RichiH/modbus_exporter encodes the Modbus Function Code in the first digit
        # and the 0-based wire offset in the remaining digits (1=FC1, 2=FC2, 3=FC3, 4=FC4).
        conf_path.write_text(
            """
modules:
  - name: "virtrig_plc"
    protocol: "tcp/ip"
    timeout: 1500
    metrics:
      - name: "plc_batch_count"
        help: "Batch counter (FC3 uint16)"
        address: 300000
        dataType: uint16
        metricType: gauge
      - name: "plc_delta_temp"
        help: "Signed temperature delta scaled by 0.1 (FC3 int16)"
        address: 300001
        dataType: int16
        factor: 0.1
        metricType: gauge
      - name: "plc_temp_abcd"
        help: "Float32 big-endian ABCD"
        address: 300002
        dataType: float32
        endianness: big
        metricType: gauge
      - name: "plc_voltage_cdab"
        help: "Float32 word-swapped CDAB (yolo)"
        address: 300004
        dataType: float32
        endianness: yolo
        metricType: gauge
      - name: "plc_offset_badc"
        help: "Float32 byte-swapped BADC (mixed)"
        address: 300006
        dataType: float32
        endianness: mixed
        metricType: gauge
      - name: "plc_pressure_dcba"
        help: "Float32 little-endian DCBA"
        address: 300008
        dataType: float32
        endianness: little
        metricType: gauge
      - name: "plc_sensor_probe"
        help: "Sensor probe with specialValue sentinel"
        address: 300010
        dataType: int16
        metricType: gauge
        specialValues:
          - value: -1
            meaning: "sensor not ready"
      - name: "plc_input_rpm"
        help: "Input register RPM (FC4)"
        address: 400000
        dataType: uint16
        metricType: gauge
      - name: "plc_valve_open"
        help: "Coil 0 state (FC1)"
        address: 100000
        dataType: bool
        bitOffset: 0
        metricType: gauge
      - name: "plc_door_closed"
        help: "Discrete input 0 state (FC2)"
        address: 200000
        dataType: bool
        bitOffset: 0
        metricType: gauge
""",
            encoding="utf-8",
        )

        proc = _start_exporter(conf_path, exporter_port, "modbus-exporter-typed")
        try:
            query = urllib.parse.urlencode(
                {"target": f"127.0.0.1:{mb_port}", "module": "virtrig_plc", "sub_target": "1"}
            )
            url = f"http://127.0.0.1:{exporter_port}/modbus?{query}"

            status, body = _http_get_text(url)
            assert status == 200, f"Unexpected scrape HTTP {status}:\n{body}\n{proc.logs()}"
            metrics = _parse_prometheus_metrics(body)

            assert metrics["plc_batch_count"] == 1234.0
            assert math.isclose(metrics["plc_delta_temp"], -12.5, abs_tol=1e-4)
            assert math.isclose(metrics["plc_temp_abcd"], 23.75, abs_tol=1e-4)
            assert math.isclose(metrics["plc_voltage_cdab"], 415.25, abs_tol=1e-4)
            assert math.isclose(metrics["plc_offset_badc"], -12.5, abs_tol=1e-4)
            assert math.isclose(metrics["plc_pressure_dcba"], 98.75, abs_tol=1e-4)
            assert "plc_sensor_probe" not in metrics
            assert metrics["modbus_special_value_caught"] == -1.0
            assert 'meaning="sensor not ready"' in body
            assert metrics["plc_input_rpm"] == 250.0
            assert metrics["plc_valve_open"] == 1.0
            assert metrics["plc_door_closed"] == 1.0

            # Live VirtRig state mutation across holding, input, coil, and specialValue clearing
            w_abcd_hi, w_abcd_lo = _encode_float32_words(31.5, "ABCD")
            w_cdab_hi, w_cdab_lo = _encode_float32_words(420.5, "CDAB")
            sim.set_state(
                "prom_plc",
                {
                    "holding_register.0": 5678,
                    "holding_register.1": 42,
                    "holding_register.2": w_abcd_hi,
                    "holding_register.3": w_abcd_lo,
                    "holding_register.4": w_cdab_hi,
                    "holding_register.5": w_cdab_lo,
                    "holding_register.10": 77,
                    "input_register.0": 1500,
                    "coil.0": False,
                },
            )

            status2, body2 = _http_get_text(url)
            assert status2 == 200, f"Updated scrape failed HTTP {status2}:\n{body2}"
            updated = _parse_prometheus_metrics(body2)
            assert updated["plc_batch_count"] == 5678.0
            assert math.isclose(updated["plc_delta_temp"], 4.2, abs_tol=1e-4)
            assert math.isclose(updated["plc_temp_abcd"], 31.5, abs_tol=1e-4)
            assert math.isclose(updated["plc_voltage_cdab"], 420.5, abs_tol=1e-4)
            assert updated["plc_sensor_probe"] == 77.0
            assert updated["plc_input_rpm"] == 1500.0
            assert updated["plc_valve_open"] == 0.0
        finally:
            write_sanitized_artifact("prometheus_modbus_typed.log", proc.logs())
            proc.stop()
            assert not proc.is_running()


def test_prometheus_modbus_multi_target_and_sub_target_routing() -> None:
    """Verify multi-target and sub_target (Unit ID) routing through a single exporter."""
    assert_published_virtrig()
    exporter_port = pick_free_port()

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="unit1_plc",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"unit_ids": [1], "holding_registers": {0: 101}},
            ),
            DeviceConfig(
                id="unit2_plc",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"unit_ids": [2], "holding_registers": {0: 202}},
            ),
        ]
    )

    with (
        SyncSimulationHarness(cfg) as sim,
        tempfile.TemporaryDirectory(prefix="virtrig-prom-multi-") as tmp_str,
    ):
        _, port1 = sim.get_address("unit1_plc")
        _, port2 = sim.get_address("unit2_plc")
        conf_path = Path(tmp_str) / "modbus.yml"
        conf_path.write_text(
            """
modules:
  - name: "unit_probe"
    protocol: "tcp/ip"
    timeout: 1000
    metrics:
      - name: "unit_register_val"
        help: "Unit register 0"
        address: 300000
        dataType: uint16
        metricType: gauge
""",
            encoding="utf-8",
        )

        proc = _start_exporter(conf_path, exporter_port, "modbus-exporter-multi")
        try:
            url1 = f"http://127.0.0.1:{exporter_port}/modbus?" + urllib.parse.urlencode(
                {"target": f"127.0.0.1:{port1}", "module": "unit_probe", "sub_target": "1"}
            )
            url2 = f"http://127.0.0.1:{exporter_port}/modbus?" + urllib.parse.urlencode(
                {"target": f"127.0.0.1:{port2}", "module": "unit_probe", "sub_target": "2"}
            )
            s1, b1 = _http_get_text(url1)
            s2, b2 = _http_get_text(url2)
            assert s1 == 200 and _parse_prometheus_metrics(b1)["unit_register_val"] == 101.0
            assert s2 == 200 and _parse_prometheus_metrics(b2)["unit_register_val"] == 202.0
        finally:
            write_sanitized_artifact("prometheus_modbus_multi.log", proc.logs())
            proc.stop()
            assert not proc.is_running()


def test_prometheus_modbus_timeout_outage_and_concurrent_scrapes() -> None:
    """Verify drop_response timeout, connection_refused outage, recovery, and concurrent scrapes."""
    assert_published_virtrig()
    exporter_port = pick_free_port()

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="fault_plc",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={"unit_ids": [1], "holding_registers": {0: 500, 1: 600}},
            )
        ]
    )

    with (
        SyncSimulationHarness(cfg) as sim,
        tempfile.TemporaryDirectory(prefix="virtrig-prom-fault-") as tmp_str,
    ):
        _, mb_port = sim.get_address("fault_plc")
        conf_path = Path(tmp_str) / "modbus.yml"
        conf_path.write_text(
            """
modules:
  - name: "fault_probe"
    protocol: "tcp/ip"
    timeout: 300
    metrics:
      - name: "probe_r0"
        help: "Holding register 0"
        address: 300000
        dataType: uint16
        metricType: gauge
      - name: "probe_r1"
        help: "Holding register 1"
        address: 300001
        dataType: uint16
        metricType: gauge
""",
            encoding="utf-8",
        )

        proc = _start_exporter(conf_path, exporter_port, "modbus-exporter-fault")
        try:
            url = f"http://127.0.0.1:{exporter_port}/modbus?" + urllib.parse.urlencode(
                {"target": f"127.0.0.1:{mb_port}", "module": "fault_probe", "sub_target": "1"}
            )

            # 1. Baseline scrape
            s0, b0 = _http_get_text(url)
            assert s0 == 200
            m0 = _parse_prometheus_metrics(b0)
            assert m0["probe_r0"] == 500.0 and m0["probe_r1"] == 600.0

            # 2. drop_response timeout -> non-200 scrape error, then recovery
            sim.inject_fault(
                FaultRuleConfig(
                    id="prom_drop",
                    device_id="fault_plc",
                    kind="drop_response",
                )
            )
            s_to, _ = _http_get_text(url, timeout=5.0)
            assert s_to != 200, "Expected non-200 HTTP error during drop_response timeout"

            sim.clear_faults(device_id="fault_plc")
            sim.set_state("fault_plc", {"holding_register.0": 700, "holding_register.1": 800})
            s_rec, b_rec = _http_get_text(url)
            assert s_rec == 200
            m_rec = _parse_prometheus_metrics(b_rec)
            assert m_rec["probe_r0"] == 700.0 and m_rec["probe_r1"] == 800.0

            # 3. connection_refused outage -> non-200 error, then automatic recovery
            sim.set_refusing_connections("fault_plc", True)
            sim.disconnect_clients("fault_plc")
            s_ref, _ = _http_get_text(url, timeout=5.0)
            assert s_ref != 200, "Expected non-200 HTTP error during connection_refused outage"

            sim.set_refusing_connections("fault_plc", False)
            sim.set_state("fault_plc", {"holding_register.0": 900, "holding_register.1": 901})
            s_rec2, b_rec2 = _http_get_text(url)
            assert s_rec2 == 200
            m_rec2 = _parse_prometheus_metrics(b_rec2)
            assert m_rec2["probe_r0"] == 900.0 and m_rec2["probe_r1"] == 901.0

            # 4. Concurrent HTTP scrapes (8 parallel requests against the same VirtRig endpoint)
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(lambda _: _http_get_text(url, timeout=5.0), range(8)))
            for code, body in results:
                assert code == 200, f"Concurrent scrape failed HTTP {code}: {body}"
                parsed = _parse_prometheus_metrics(body)
                assert parsed["probe_r0"] == 900.0
                assert parsed["probe_r1"] == 901.0
        finally:
            write_sanitized_artifact("prometheus_modbus_fault.log", proc.logs())
            proc.stop()
            assert not proc.is_running()
