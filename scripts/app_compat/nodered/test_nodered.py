"""Reproducible Node-RED 5.0.10 compatibility suite against published VirtRig v0.6.0.

Execution mode:
    Full unmodified Node-RED server process (``node-red`` CLI + HTTP runtime)
    using ``node-red-contrib-modbus@5.62.1`` and ``node-red-node-serialport@2.1.1``.

Verified scenarios:
    1. Published ``virtrig==0.6.0`` verification & Node-RED startup readiness.
    2. Initial Modbus TCP connection & FC3 register read (``[100, 2500, 42]``).
    3. Live VirtRig state change propagation (``HR[1] -> 3125``).
    4. Bidirectional Modbus write (``FC6`` ``HR[0] = 777``) verified in both VirtRig & Node-RED.
    5. Timeout fault (``drop_response``), stale-value detection, & automatic recovery.
    6. Outage fault (forced disconnect + ``connection_refused``), stale-value detection,
       & automatic reconnection.
    7. MT-SICS weighing scale over real POSIX PTY with ``newline: "\\n"`` framing:
       initial read (``42.50 g``), live state update (``88.25 g``), consecutive framing
       consistency (zero leftover ``\\n`` bleed-over), ``drop_response`` timeout
       (``ERR_TIMEOUT`` with no leftover byte), and automatic recovery (``91.75 g``).
    8. Clean shutdown of Node-RED process and VirtRig PTY symlink teardown.
"""

from __future__ import annotations

import json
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

SUITE_DIR = Path(__file__).resolve().parent


def _nodered_bin() -> Path:
    bin_path = get_cache_root() / "nodered-5.0.10" / "node_modules" / ".bin" / "node-red"
    if not bin_path.exists():
        pytest.fail(
            f"Node-RED environment not provisioned at {bin_path}. "
            "Run: python3 scripts/app_compat/run.py nodered"
        )
    return bin_path


def _build_flows(mb_host: str, mb_port: int, pty_path: str) -> list[dict[str, Any]]:
    """Build standard Node-RED flows JSON exercising Modbus TCP and MT-SICS PTY."""
    tab_id = "tab_virtrig"
    mb_client_id = "cfg_mb_client"
    serial_cfg_id = "cfg_serial_scale"
    return [
        {"id": tab_id, "type": "tab", "label": "VirtRig Compat", "disabled": False},
        # --- Modbus TCP Client Config ---
        {
            "id": mb_client_id,
            "type": "modbus-client",
            "name": "VirtRig PLC",
            "clienttype": "tcp",
            "bufferCommands": True,
            "stateLogEnabled": False,
            "queueLogEnabled": False,
            "failureLogEnabled": True,
            "tcpHost": mb_host,
            "tcpPort": str(mb_port),
            "tcpType": "DEFAULT",
            "serialPort": "",
            "serialType": "RTU-BUFFERD",
            "serialBaudrate": "9600",
            "serialDatabits": "8",
            "serialStopbits": "1",
            "serialParity": "none",
            "serialConnectionDelay": "100",
            "serialAsciiResponseStartDelimiter": "0x3A",
            "unit_id": "1",
            "commandDelay": "10",
            "clientTimeout": "450",
            "reconnectOnTimeout": True,
            "reconnectTimeout": "500",
            "parallelUnitIdsAllowed": True,
            "showErrors": True,
            "showWarnings": True,
            "showLogs": True,
        },
        # --- Modbus FC3 Poller ---
        {
            "id": "mb_read",
            "type": "modbus-read",
            "z": tab_id,
            "name": "Poll HR 0..2",
            "topic": "",
            "showStatusActivities": True,
            "logIOActivities": False,
            "showErrors": True,
            "showWarnings": True,
            "unitid": "1",
            "dataType": "HoldingRegister",
            "adr": "0",
            "quantity": "3",
            "rate": "250",
            "rateUnit": "ms",
            "delayOnStart": False,
            "startDelayTime": "",
            "server": mb_client_id,
            "useIOFile": False,
            "ioFile": "",
            "useIOForPayload": False,
            "emptyMsgOnFail": False,
            "wires": [["fn_store_mb"], []],
        },
        {
            "id": "fn_store_mb",
            "type": "function",
            "z": tab_id,
            "name": "Store Modbus Poll",
            "func": (
                "if (Array.isArray(msg.payload)) {"
                "  flow.set('mb_values', msg.payload);"
                "  flow.set('mb_count', (flow.get('mb_count') || 0) + 1);"
                "  flow.set('mb_ts', Date.now());"
                "}"
                "return null;"
            ),
            "outputs": 0,
            "wires": [],
        },
        # --- Catch Modbus Errors ---
        {
            "id": "catch_mb",
            "type": "catch",
            "z": tab_id,
            "name": "Catch Modbus Errors",
            "scope": ["mb_read", "mb_write"],
            "uncaught": False,
            "wires": [["fn_store_err"]],
        },
        {
            "id": "fn_store_err",
            "type": "function",
            "z": tab_id,
            "name": "Store Modbus Error",
            "func": (
                "flow.set('mb_error_count', (flow.get('mb_error_count') || 0) + 1);"
                "flow.set('mb_last_error', (msg.error && msg.error.message) || String(msg.error));"
                "return null;"
            ),
            "outputs": 0,
            "wires": [],
        },
        # --- HTTP Health Endpoint ---
        {
            "id": "http_health_in",
            "type": "http in",
            "z": tab_id,
            "name": "GET /health",
            "url": "/health",
            "method": "get",
            "upload": False,
            "wires": [["fn_health"]],
        },
        {
            "id": "fn_health",
            "type": "function",
            "z": tab_id,
            "name": "Health OK",
            "func": "msg.payload = { ok: true }; return msg;",
            "outputs": 1,
            "wires": [["http_health_out"]],
        },
        {
            "id": "http_health_out",
            "type": "http response",
            "z": tab_id,
            "name": "Health Resp",
            "statusCode": "200",
            "wires": [],
        },
        # --- HTTP State Inspection Endpoint ---
        {
            "id": "http_state_in",
            "type": "http in",
            "z": tab_id,
            "name": "GET /state",
            "url": "/state",
            "method": "get",
            "upload": False,
            "wires": [["fn_get_state"]],
        },
        {
            "id": "fn_get_state",
            "type": "function",
            "z": tab_id,
            "name": "Build State",
            "func": (
                "msg.payload = {"
                "  mb_values: flow.get('mb_values') || null,"
                "  mb_count: flow.get('mb_count') || 0,"
                "  mb_ts: flow.get('mb_ts') || 0,"
                "  mb_error_count: flow.get('mb_error_count') || 0,"
                "  mb_last_error: flow.get('mb_last_error') || null"
                "};"
                "return msg;"
            ),
            "outputs": 1,
            "wires": [["http_state_out"]],
        },
        {
            "id": "http_state_out",
            "type": "http response",
            "z": tab_id,
            "name": "State Resp",
            "statusCode": "200",
            "wires": [],
        },
        # --- HTTP Modbus Write Endpoint (FC6 HR[0]) ---
        {
            "id": "http_write_in",
            "type": "http in",
            "z": tab_id,
            "name": "POST /write",
            "url": "/write",
            "method": "post",
            "upload": False,
            "wires": [["fn_prep_write"]],
        },
        {
            "id": "fn_prep_write",
            "type": "function",
            "z": tab_id,
            "name": "Prep Write",
            "func": "msg.payload = Number(msg.payload.value); return msg;",
            "outputs": 1,
            "wires": [["mb_write"]],
        },
        {
            "id": "mb_write",
            "type": "modbus-write",
            "z": tab_id,
            "name": "Write HR 0",
            "showStatusActivities": False,
            "showErrors": True,
            "showWarnings": True,
            "unitid": "1",
            "dataType": "HoldingRegister",
            "adr": "0",
            "quantity": "1",
            "server": mb_client_id,
            "emptyMsgOnFail": False,
            "keepMsgProperties": True,
            "delayOnStart": False,
            "startDelayTime": "",
            "wires": [["fn_write_resp"], []],
        },
        {
            "id": "fn_write_resp",
            "type": "function",
            "z": tab_id,
            "name": "Write Resp",
            "func": "msg.payload = { written: msg.payload }; return msg;",
            "outputs": 1,
            "wires": [["http_write_out"]],
        },
        {
            "id": "http_write_out",
            "type": "http response",
            "z": tab_id,
            "name": "Write HTTP Out",
            "statusCode": "200",
            "wires": [],
        },
        # --- Serial Port Config (MT-SICS over real POSIX PTY, LF split delimiter) ---
        {
            "id": serial_cfg_id,
            "type": "serial-port",
            "name": "VirtRig MT-SICS Scale",
            "serialport": pty_path,
            "serialbaud": "9600",
            "databits": "8",
            "parity": "none",
            "stopbits": "1",
            "waitfor": "",
            "dtr": "none",
            "rts": "none",
            "cts": "none",
            "dsr": "none",
            "newline": "\\n",
            "bin": "false",
            "out": "char",
            "addchar": "",
            "responsetimeout": "1000",
        },
        {
            "id": "http_weigh_in",
            "type": "http in",
            "z": tab_id,
            "name": "POST /weigh",
            "url": "/weigh",
            "method": "post",
            "upload": False,
            "wires": [["fn_prep_weigh"]],
        },
        {
            "id": "fn_prep_weigh",
            "type": "function",
            "z": tab_id,
            "name": "Prep MT-SICS S",
            "func": "msg.payload = 'S\\r\\n'; return msg;",
            "outputs": 1,
            "wires": [["serial_req"]],
        },
        {
            "id": "serial_req",
            "type": "serial request",
            "z": tab_id,
            "name": "MT-SICS Request",
            "serial": serial_cfg_id,
            "wires": [["fn_weigh_resp"]],
        },
        {
            "id": "fn_weigh_resp",
            "type": "function",
            "z": tab_id,
            "name": "Weigh Resp",
            "func": (
                "msg.payload = {"
                "  reply: (msg.payload === undefined ? null : msg.payload),"
                "  status: msg.status || null"
                "};"
                "return msg;"
            ),
            "outputs": 1,
            "wires": [["http_weigh_out"]],
        },
        {
            "id": "http_weigh_out",
            "type": "http response",
            "z": tab_id,
            "name": "Weigh HTTP Out",
            "statusCode": "200",
            "wires": [],
        },
    ]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX PTY requires Linux or macOS")
def test_nodered_modbus_tcp_and_mt_sics_pty_full_lifecycle() -> None:
    """End-to-end verification of unmodified Node-RED 5.0.10 against VirtRig v0.6.0."""
    assert_published_virtrig()
    nr_bin = _nodered_bin()

    with tempfile.TemporaryDirectory(prefix="virtrig-nodered-") as tmp:
        tmp_dir = Path(tmp)
        user_dir = tmp_dir / "user"
        user_dir.mkdir()
        pty_symlink = tmp_dir / "virtrig_scale.tty"
        nr_port = pick_free_port()
        base_url = f"http://127.0.0.1:{nr_port}"

        cfg = EngineConfig(
            seed=42,
            devices=[
                DeviceConfig(
                    id="plc_1",
                    protocol="modbus_tcp",
                    transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                    protocol_options={
                        "unit_ids": [1],
                        "holding_registers": {0: 100, 1: 2500, 2: 42},
                    },
                ),
                DeviceConfig(
                    id="scale_1",
                    protocol="mt_sics",
                    transport=TransportConfig(type="pty", options={"symlink": str(pty_symlink)}),
                    initial_state={"gross_weight": 42.50, "stable": True},
                    protocol_options={"unit": "g"},
                ),
            ],
        )

        with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
            mb_host, mb_port = sim.get_address("plc_1")
            scale_path, _ = sim.get_address("scale_1")
            assert scale_path == str(pty_symlink)
            assert pty_symlink.is_symlink()

            flows_path = user_dir / "flows.json"
            flows_path.write_text(
                json.dumps(_build_flows(mb_host, mb_port, scale_path), indent=2),
                encoding="utf-8",
            )

            nr_cmd = [
                str(nr_bin),
                "--userDir",
                str(user_dir),
                "--port",
                str(nr_port),
                "--settings",
                str(SUITE_DIR / "settings.js"),
                str(flows_path),
            ]
            nr_proc = ManagedProcess(
                nr_cmd,
                cwd=nr_bin.parents[2],
                env=clean_subprocess_env(),
                name="node-red",
            )

            try:
                nr_proc.start()

                # 1. Startup readiness check
                poll_until(
                    lambda: (
                        nr_proc.is_running()
                        and http_json("GET", f"{base_url}/health", timeout=1.0)[0] == 200
                    ),
                    timeout=20.0,
                    interval=0.2,
                    description="Node-RED HTTP /health readiness",
                )

                # 2. Initial Modbus TCP connection & FC3 read
                state = poll_until(
                    lambda: (
                        st
                        if (st := http_json("GET", f"{base_url}/state")[1])["mb_values"]
                        == [100, 2500, 42]
                        else None
                    ),
                    timeout=15.0,
                    interval=0.15,
                    description="initial Modbus TCP FC3 poll [100, 2500, 42]",
                )
                assert state["mb_error_count"] == 0

                # 3. Live state change propagation
                sim.set_state("plc_1", {"holding_register.1": 3125})
                poll_until(
                    lambda: (
                        st
                        if (st := http_json("GET", f"{base_url}/state")[1])["mb_values"]
                        == [100, 3125, 42]
                        else None
                    ),
                    timeout=10.0,
                    interval=0.15,
                    description="Modbus TCP state update [100, 3125, 42]",
                )

                # 4. Bidirectional Modbus write (FC6 HR[0] = 777)
                status, _ = http_json("POST", f"{base_url}/write", {"value": 777}, timeout=5.0)
                assert status == 200
                poll_until(
                    lambda: get_modbus_hr(sim, "plc_1", 0) == 777,
                    timeout=5.0,
                    interval=0.1,
                    description="VirtRig state store HR[0] == 777",
                )
                poll_until(
                    lambda: (
                        st
                        if (st := http_json("GET", f"{base_url}/state")[1])["mb_values"]
                        == [777, 3125, 42]
                        else None
                    ),
                    timeout=10.0,
                    interval=0.15,
                    description="Node-RED readback after FC6 write [777, 3125, 42]",
                )

                # 5. Communication timeout (drop_response), stale-value detection, & recovery
                pre_timeout = http_json("GET", f"{base_url}/state")[1]
                sim.inject_fault(
                    FaultRuleConfig(
                        id="nr_mb_timeout",
                        device_id="plc_1",
                        kind="drop_response",
                    )
                )
                sim.set_state("plc_1", {"holding_register.1": 4000})

                # Wait for at least two timeout errors to confirm stale values & frozen timestamp
                during_timeout = poll_until(
                    lambda: (
                        st
                        if (st := http_json("GET", f"{base_url}/state")[1])["mb_error_count"]
                        >= pre_timeout["mb_error_count"] + 2
                        else None
                    ),
                    timeout=15.0,
                    interval=0.2,
                    description="Node-RED Modbus timeout errors under drop_response",
                )
                assert during_timeout["mb_values"] == [777, 3125, 42], (
                    "Expected stale Modbus values during drop_response fault"
                )
                stale_ts = during_timeout["mb_ts"]
                stale_cnt = during_timeout["mb_count"]
                # Confirm one more error cycle passes with zero new successful polls
                still_stale = poll_until(
                    lambda: (
                        st
                        if (st := http_json("GET", f"{base_url}/state")[1])["mb_error_count"]
                        >= during_timeout["mb_error_count"] + 1
                        else None
                    ),
                    timeout=10.0,
                    interval=0.2,
                    description="subsequent timeout error proving frozen poll timestamp",
                )
                assert still_stale["mb_values"] == [777, 3125, 42]
                assert still_stale["mb_ts"] == stale_ts
                assert still_stale["mb_count"] == stale_cnt

                # Clear timeout fault and verify automatic recovery
                sim.clear_faults(device_id="plc_1")
                recovered = poll_until(
                    lambda: (
                        st
                        if (st := http_json("GET", f"{base_url}/state")[1])["mb_values"]
                        == [777, 4000, 42]
                        else None
                    ),
                    timeout=15.0,
                    interval=0.15,
                    description="Node-RED automatic recovery to [777, 4000, 42]",
                )
                assert recovered["mb_ts"] > stale_ts

                # 6. Connection failure (disconnect + connection_refused) & automatic reconnection
                pre_outage = http_json("GET", f"{base_url}/state")[1]
                sim.set_refusing_connections("plc_1", True)
                sim.disconnect_clients("plc_1")
                sim.set_state("plc_1", {"holding_register.0": 888})

                during_outage = poll_until(
                    lambda: (
                        st
                        if (st := http_json("GET", f"{base_url}/state")[1])["mb_error_count"]
                        > pre_outage["mb_error_count"]
                        or nr_proc.has_log_matching(r"ECONNREFUSED|Client Not Ready|Reconnect")
                        else None
                    ),
                    timeout=15.0,
                    interval=0.2,
                    description="Node-RED connection refusal observation",
                )
                if isinstance(during_outage, dict):
                    assert during_outage["mb_values"] == [777, 4000, 42]
                else:
                    cur = http_json("GET", f"{base_url}/state")[1]
                    assert cur["mb_values"] == [777, 4000, 42]

                sim.set_refusing_connections("plc_1", False)
                poll_until(
                    lambda: (
                        st
                        if (st := http_json("GET", f"{base_url}/state")[1])["mb_values"]
                        == [888, 4000, 42]
                        else None
                    ),
                    timeout=20.0,
                    interval=0.2,
                    description="Node-RED automatic reconnection to [888, 4000, 42]",
                )

                # 7. MT-SICS Weighing Scale over real POSIX PTY with LF ("\n") framing
                poll_until(
                    lambda: nr_proc.has_log_matching(r"serial port .* opened"),
                    timeout=10.0,
                    interval=0.1,
                    description="Node-RED POSIX PTY serial port open",
                )

                code, weigh_1 = http_json("POST", f"{base_url}/weigh", {}, timeout=5.0)
                assert code == 200
                assert weigh_1 == {"reply": "S S      42.50 g\r\n", "status": "OK"}

                # Live state change + consecutive requests (verifies zero leftover \n bleed-over)
                sim.set_state("scale_1", {"gross_weight": 88.25, "stable": True})
                code, weigh_2 = http_json("POST", f"{base_url}/weigh", {}, timeout=5.0)
                assert code == 200
                assert weigh_2 == {"reply": "S S      88.25 g\r\n", "status": "OK"}

                code, weigh_3 = http_json("POST", f"{base_url}/weigh", {}, timeout=5.0)
                assert code == 200
                assert weigh_3 == {"reply": "S S      88.25 g\r\n", "status": "OK"}

                # Serial timeout fault (drop_response) -> ERR_TIMEOUT with zero leftover bytes
                sim.inject_fault(
                    FaultRuleConfig(
                        id="nr_scale_timeout",
                        device_id="scale_1",
                        kind="drop_response",
                    )
                )
                code, weigh_timeout = http_json("POST", f"{base_url}/weigh", {}, timeout=5.0)
                assert code == 200
                assert weigh_timeout == {"reply": None, "status": "ERR_TIMEOUT"}

                # Recovery after clearing serial drop_response + updated weight
                sim.clear_faults(device_id="scale_1")
                sim.set_state("scale_1", {"gross_weight": 91.75, "stable": True})
                code, weigh_rec = http_json("POST", f"{base_url}/weigh", {}, timeout=5.0)
                assert code == 200
                assert weigh_rec == {"reply": "S S      91.75 g\r\n", "status": "OK"}
            finally:
                rc = nr_proc.stop(timeout=10.0)
                write_sanitized_artifact("nodered.log", nr_proc.logs())
                assert not nr_proc.is_running(), f"Node-RED process did not exit cleanly (rc={rc})"

        # 8. Clean VirtRig PTY symlink teardown
        assert not pty_symlink.exists() and not pty_symlink.is_symlink(), (
            f"Leaked PTY symlink after shutdown: {pty_symlink}"
        )
