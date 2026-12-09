"""Reproducible FUXA v1.3.6-3098 SCADA compatibility suite against published VirtRig v0.6.0.

Execution mode:
    Full unmodified FUXA Web SCADA/HMI server process (``node main.js --port <port>
    --userDir <dir>``) with FUXA's pinned ``modbus-serial@8.0.19`` driver, configured
    strictly through FUXA's native REST API (``/api/project``, ``/api/getTagValue``,
    ``/api/setTagValue``).

Verified scenarios:
    1. Published ``virtrig==0.6.0`` verification & FUXA HTTP readiness.
    2. Concurrent initial connection & reads across BOTH Modbus TCP (``Float32`` ABCD,
       ``UInt16``, Coil) and Modbus RTU over real POSIX PTY (``UInt16``).
    3. Live VirtRig state changes on both TCP and RTU PTY endpoints.
    4. Bidirectional SCADA writes (``POST /api/setTagValue`` -> TCP ``FC6`` + ``FC5``
       and RTU PTY ``FC6``) verified in both VirtRig state stores and FUXA readback.
    5. Communication timeout (``drop_response``): timeout logged (``ETIMEDOUT``),
       stale-value detection (cached value & frozen ``ts``), and automatic recovery.
    6. Connection failure (forced disconnect + ``connection_refused``): error logged,
       stale-value behavior checked, and automatic reconnection verified.
    7. Clean shutdown of FUXA process and VirtRig PTY symlink teardown.
"""

from __future__ import annotations

import json
import struct
import sys
import tempfile
import urllib.parse
from pathlib import Path
from typing import Any

import pytest
from scripts.app_compat.common import (
    ManagedProcess,
    assert_published_virtrig,
    clean_subprocess_env,
    get_cache_root,
    get_modbus_coil,
    get_modbus_hr,
    http_json,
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


def _fuxa_server_dir() -> Path:
    srv_dir = get_cache_root() / "fuxa-v1.3.6" / "server"
    has_main = (srv_dir / "main.js").exists()
    has_driver = (srv_dir / "node_modules" / "modbus-serial").exists()
    if not has_main or not has_driver:
        pytest.fail(
            f"FUXA v1.3.6 environment not provisioned at {srv_dir}. "
            "Run: python3 scripts/app_compat/run.py fuxa"
        )
    return srv_dir


def _encode_float32_abcd(value: float) -> tuple[int, int]:
    """Encode an IEEE-754 float32 into big-endian ABCD 16-bit holding registers."""
    hi, lo = struct.unpack(">HH", struct.pack(">f", value))
    return hi, lo


def _get_tags(base_url: str, tag_ids: list[str]) -> dict[str, dict[str, Any]]:
    query = urllib.parse.urlencode({"ids": json.dumps(tag_ids)})
    code, body = http_json("GET", f"{base_url}/api/getTagValue?{query}", timeout=5.0)
    assert code == 200
    assert isinstance(body, list)
    return {item["id"]: item for item in body}


def _tag_values(tags: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {tid: item.get("value") for tid, item in tags.items()}


def _build_fuxa_devices(mb_host: str, mb_port: int, rtu_pty_path: str) -> dict[str, Any]:
    """Build unmodified FUXA device definitions for ModbusTCP + ModbusRTU over POSIX PTY."""
    return {
        "d_tcp": {
            "id": "d_tcp",
            "name": "VirtRig_TCP_PLC",
            "enabled": True,
            "type": "ModbusTCP",
            "polling": 400,
            "property": {
                "address": f"{mb_host}:{mb_port}",
                "slaveid": 1,
                "connectionOption": "TcpPort",
                "timeout": 700,
                "options": False,
            },
            "tags": {
                "t_temp": {
                    "id": "t_temp",
                    "name": "TempFloat32",
                    "type": "Float32",
                    "memaddress": "400000",
                    "address": "1",
                },
                "t_cnt": {
                    "id": "t_cnt",
                    "name": "BatchCounter",
                    "type": "UInt16",
                    "memaddress": "400000",
                    "address": "11",
                },
                "t_valve": {
                    "id": "t_valve",
                    "name": "MixerValve",
                    "type": "Bool",
                    "memaddress": "000000",
                    "address": "1",
                },
            },
        },
        "d_rtu": {
            "id": "d_rtu",
            "name": "VirtRig_RTU_PLC",
            "enabled": True,
            "type": "ModbusRTU",
            "polling": 400,
            "property": {
                "address": rtu_pty_path,
                "slaveid": 1,
                "connectionOption": "RTUBufferedPort",
                "baudrate": 9600,
                "databits": 8,
                "stopbits": 1,
                "parity": "None",
                "timeout": 700,
                "options": False,
            },
            "tags": {
                "t_rtu_0": {
                    "id": "t_rtu_0",
                    "name": "RtuReg0",
                    "type": "UInt16",
                    "memaddress": "400000",
                    "address": "1",
                },
                "t_rtu_1": {
                    "id": "t_rtu_1",
                    "name": "RtuReg1",
                    "type": "UInt16",
                    "memaddress": "400000",
                    "address": "2",
                },
            },
        },
    }


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX PTY requires Linux or macOS")
def test_fuxa_modbus_tcp_and_rtu_pty_full_lifecycle() -> None:
    """End-to-end verification of unmodified FUXA v1.3.6-3098 against VirtRig v0.6.0."""
    assert_published_virtrig()
    fuxa_srv = _fuxa_server_dir()

    with tempfile.TemporaryDirectory(prefix="virtrig-fuxa-") as tmp:
        tmp_dir = Path(tmp)
        user_dir = tmp_dir / "user"
        user_dir.mkdir()
        rtu_symlink = tmp_dir / "fuxa_rtu_plc.tty"
        fuxa_port = pick_free_port()
        base_url = f"http://127.0.0.1:{fuxa_port}"

        cfg = EngineConfig(
            seed=42,
            devices=[
                DeviceConfig(
                    id="fuxa_tcp_plc",
                    protocol="modbus_tcp",
                    transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                    protocol_options={
                        "unit_ids": [1],
                        "holding_register_count": 16,
                        "holding_registers": {10: 123},
                        "typed_holding_registers": [
                            {
                                "address": 0,
                                "data_type": "float32",
                                "value": 42.75,
                                "order": "ABCD",
                            }
                        ],
                        "coils": {0: True},
                    },
                ),
                DeviceConfig(
                    id="fuxa_rtu_plc",
                    protocol="modbus_rtu",
                    transport=TransportConfig(type="pty", options={"symlink": str(rtu_symlink)}),
                    protocol_options={
                        "unit_ids": [1],
                        "holding_registers": {0: 512, 1: 1024},
                    },
                ),
            ],
        )

        with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
            mb_host, mb_port = sim.get_address("fuxa_tcp_plc")
            rtu_path, _ = sim.get_address("fuxa_rtu_plc")
            assert rtu_path == str(rtu_symlink)
            assert rtu_symlink.is_symlink()

            fuxa_proc = ManagedProcess(
                ["node", "main.js", "--port", str(fuxa_port), "--userDir", str(user_dir)],
                cwd=fuxa_srv,
                env=clean_subprocess_env({"NODE_ENV": "production"}),
                name="fuxa",
            )

            try:
                fuxa_proc.start()

                # 1. Startup readiness check via native FUXA REST API
                project = poll_until(
                    lambda: (
                        body
                        if fuxa_proc.is_running()
                        and (res := http_json("GET", f"{base_url}/api/project", timeout=2.0))[0]
                        == 200
                        and isinstance(body := res[1], dict)
                        else None
                    ),
                    timeout=30.0,
                    interval=0.25,
                    description="FUXA HTTP /api/project readiness",
                )

                # Configure FUXA project strictly via REST API
                devices = dict(project.get("devices", {}))
                devices.update(_build_fuxa_devices(mb_host, mb_port, rtu_path))
                project["devices"] = devices
                code, _ = http_json("POST", f"{base_url}/api/project", project, timeout=10.0)
                assert code == 200

                all_tags = ["t_temp", "t_cnt", "t_valve", "t_rtu_0", "t_rtu_1"]

                # 2. Initial concurrent SCADA poll across BOTH TCP and POSIX PTY RTU
                poll_until(
                    lambda: (
                        vals
                        if (vals := _tag_values(_get_tags(base_url, all_tags)))
                        == {
                            "t_temp": 42.75,
                            "t_cnt": 123,
                            "t_valve": 1,
                            "t_rtu_0": 512,
                            "t_rtu_1": 1024,
                        }
                        else None
                    ),
                    timeout=20.0,
                    interval=0.2,
                    description="initial FUXA TCP + RTU PTY tag poll",
                )

                # 3. Live VirtRig state updates on both TCP and RTU PTY
                w0, w1 = _encode_float32_abcd(89.5)
                sim.set_state(
                    "fuxa_tcp_plc",
                    {
                        "holding_register.0": w0,
                        "holding_register.1": w1,
                        "holding_register.10": 456,
                    },
                )
                sim.set_state("fuxa_rtu_plc", {"holding_register.0": 2048})
                poll_until(
                    lambda: (
                        vals
                        if (
                            vals := _tag_values(_get_tags(base_url, ["t_temp", "t_cnt", "t_rtu_0"]))
                        )
                        == {"t_temp": 89.5, "t_cnt": 456, "t_rtu_0": 2048}
                        else None
                    ),
                    timeout=15.0,
                    interval=0.2,
                    description="FUXA live state update propagation (TCP + RTU PTY)",
                )

                # 4. Bidirectional SCADA writes (TCP FC6 + FC5, RTU PTY FC6)
                code, _ = http_json(
                    "POST",
                    f"{base_url}/api/setTagValue",
                    {
                        "tags": [
                            {"id": "t_cnt", "value": 789},
                            {"id": "t_valve", "value": 0},
                            {"id": "t_rtu_1", "value": 3333},
                        ]
                    },
                    timeout=10.0,
                )
                assert code == 200
                poll_until(
                    lambda: (
                        get_modbus_hr(sim, "fuxa_tcp_plc", 10) == 789
                        and get_modbus_coil(sim, "fuxa_tcp_plc", 0) is False
                        and get_modbus_hr(sim, "fuxa_rtu_plc", 1) == 3333
                    ),
                    timeout=10.0,
                    interval=0.15,
                    description="VirtRig state stores updated by FUXA setTagValue",
                )
                poll_until(
                    lambda: (
                        vals
                        if (
                            vals := _tag_values(
                                _get_tags(base_url, ["t_cnt", "t_valve", "t_rtu_1"])
                            )
                        )
                        == {"t_cnt": 789, "t_valve": 0, "t_rtu_1": 3333}
                        else None
                    ),
                    timeout=15.0,
                    interval=0.2,
                    description="FUXA readback after bidirectional writes",
                )

                # 5. Communication timeout (drop_response), stale-value detection, & recovery
                pre_timeout_cnt = _get_tags(base_url, ["t_cnt"])["t_cnt"]
                log_count_before = len(fuxa_proc.log_lines())

                sim.inject_fault(
                    FaultRuleConfig(
                        id="fuxa_tcp_timeout",
                        device_id="fuxa_tcp_plc",
                        kind="drop_response",
                    )
                )
                sim.set_state("fuxa_tcp_plc", {"holding_register.10": 900})

                # Wait for FUXA to log at least two timeout errors
                def _timeout_log_count() -> int:
                    lines = fuxa_proc.log_lines()[log_count_before:]
                    return sum(
                        1
                        for line in lines
                        if "ETIMEDOUT" in line
                        or "Timed out" in line
                        or "TransactionTimedOutError" in line
                    )

                poll_until(
                    lambda: _timeout_log_count() >= 2,
                    timeout=20.0,
                    interval=0.2,
                    description="FUXA ETIMEDOUT / TransactionTimedOutError logs",
                )
                stale_during_timeout = _get_tags(base_url, ["t_cnt"])["t_cnt"]
                assert stale_during_timeout["value"] == 789, (
                    f"Expected stale cached value 789 during drop_response, "
                    f"got {stale_during_timeout}"
                )
                # Confirm frozen timestamp on a subsequent read while fault remains active
                stale_ts = stale_during_timeout.get("ts")
                poll_until(
                    lambda: _timeout_log_count() >= 3,
                    timeout=15.0,
                    interval=0.2,
                    description="subsequent timeout log confirming frozen FUXA tag ts",
                )
                stale_again = _get_tags(base_url, ["t_cnt"])["t_cnt"]
                assert stale_again["value"] == 789
                if stale_ts is not None:
                    assert stale_again.get("ts") == stale_ts
                _ = pre_timeout_cnt

                # Clear drop_response and verify automatic recovery to 900
                sim.clear_faults(device_id="fuxa_tcp_plc")
                recovered = poll_until(
                    lambda: (
                        item
                        if (item := _get_tags(base_url, ["t_cnt"])["t_cnt"]).get("value") == 900
                        else None
                    ),
                    timeout=20.0,
                    interval=0.2,
                    description="FUXA automatic recovery to t_cnt == 900",
                )
                if stale_ts is not None and recovered.get("ts") is not None:
                    assert recovered["ts"] > stale_ts

                # 6. Connection failure (disconnect + connection_refused) & automatic reconnect
                log_count_outage = len(fuxa_proc.log_lines())
                sim.set_refusing_connections("fuxa_tcp_plc", True)
                sim.disconnect_clients("fuxa_tcp_plc")
                sim.set_state("fuxa_tcp_plc", {"holding_register.10": 999})

                poll_until(
                    lambda: any(
                        "ECONNREFUSED" in line
                        or "PortNotOpenError" in line
                        or "connect failed" in line
                        for line in fuxa_proc.log_lines()[log_count_outage:]
                    ),
                    timeout=20.0,
                    interval=0.2,
                    description="FUXA ECONNREFUSED / PortNotOpenError log during outage",
                )
                outage_cnt = _get_tags(base_url, ["t_cnt"])["t_cnt"]
                assert outage_cnt["value"] in (900, None), (
                    f"Expected stale cached value 900 (or cleared None) during outage, "
                    f"got {outage_cnt}"
                )

                # Clear outage and verify automatic reconnection to 999
                sim.set_refusing_connections("fuxa_tcp_plc", False)
                poll_until(
                    lambda: (
                        vals
                        if (vals := _tag_values(_get_tags(base_url, ["t_cnt", "t_temp"])))
                        == {"t_cnt": 999, "t_temp": 89.5}
                        else None
                    ),
                    timeout=25.0,
                    interval=0.2,
                    description="FUXA automatic reconnection to t_cnt == 999 and t_temp == 89.5",
                )
            finally:
                rc = fuxa_proc.stop(timeout=10.0)
                write_sanitized_artifact("fuxa.log", fuxa_proc.logs())
                assert not fuxa_proc.is_running(), f"FUXA process did not exit cleanly (rc={rc})"

        # 7. Clean VirtRig PTY symlink teardown
        assert not rtu_symlink.exists() and not rtu_symlink.is_symlink(), (
            f"Leaked PTY symlink after shutdown: {rtu_symlink}"
        )
