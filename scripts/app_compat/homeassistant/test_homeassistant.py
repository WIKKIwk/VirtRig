"""Reproducible Home Assistant Core 2026.12.1 compatibility suite against VirtRig v0.6.0.

Execution mode:
    Headless Home Assistant Core component execution (separate Python 3.14 subprocess
    loading unmodified ``homeassistant.components.modbus`` from standard
    ``configuration.yaml`` via ``homeassistant.bootstrap.async_from_config_dict``;
    zero ``virtrig`` imports in the Home Assistant process).

Verified scenarios:
    1. Published ``virtrig==0.6.0`` verification & HA Core startup readiness.
    2. Initial Modbus TCP connection & reads: ``FLOAT32`` ``CDAB`` (``swap: word``),
       ``UINT16``, and ``switch`` coil with ``verify: {}``.
    3. Live VirtRig state changes (``FLOAT32`` ``CDAB`` -> ``78.50``, ``UINT16`` -> ``99``).
    4. Bidirectional write (``switch.turn_off`` -> ``FC5`` coil ``0 = False``) verified in
       both VirtRig state store and Home Assistant entity readback.
    5. Communication timeout (``drop_response``) -> entity unavailability detection ->
       automatic recovery to updated VirtRig value (``HR[10] = 101``).
    6. Connection failure (forced disconnect + ``connection_refused``) -> all 3 entities
       ``unavailable`` -> automatic reconnection to updated VirtRig value (``HR[10] = 105``).
    7. Clean shutdown of Home Assistant Core (``hass.async_stop()`` exit code 0).
"""

from __future__ import annotations

import json
import struct
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from scripts.app_compat.common import (
    assert_published_virtrig,
    clean_subprocess_env,
    get_cache_root,
    get_modbus_coil,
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
EXPECTED_HA_VERSION = "2026.12.1"


def _ha_python() -> Path:
    py_path = get_cache_root() / "ha-2026.12.1-venv" / "bin" / "python"
    if not py_path.exists():
        pytest.fail(
            f"Home Assistant Core environment not provisioned at {py_path}. "
            "Run: python3 scripts/app_compat/run.py homeassistant"
        )
    return py_path


def _encode_float32_cdab(value: float) -> tuple[int, int]:
    """Encode an IEEE-754 float32 into word-swapped CDAB 16-bit holding registers."""
    hi, lo = struct.unpack(">HH", struct.pack(">f", value))
    return lo, hi


class _HaDriverClient:
    """Thin JSON-lines IPC client talking to the isolated ``ha_driver.py`` subprocess."""

    def __init__(self, python_bin: Path, config_dir: Path) -> None:
        self._proc = subprocess.Popen(
            [str(python_bin), str(SUITE_DIR / "ha_driver.py"), "--config", str(config_dir)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=clean_subprocess_env(),
        )
        self._stderr_lines: list[str] = []
        self._stderr_lock = threading.Lock()
        self._stderr_thread = threading.Thread(
            target=self._drain_stderr,
            name="drain-ha-stderr",
            daemon=True,
        )
        self._stderr_thread.start()

    def _drain_stderr(self) -> None:
        assert self._proc.stderr is not None
        for line in self._proc.stderr:
            with self._stderr_lock:
                self._stderr_lines.append(line.rstrip("\r\n"))

    def stderr_logs(self) -> str:
        with self._stderr_lock:
            return "\n".join(self._stderr_lines)

    def _read_json_line(self, *, timeout: float) -> dict[str, Any]:
        assert self._proc.stdout is not None
        result: list[str] = []
        err: list[BaseException] = []

        def _reader() -> None:
            try:
                assert self._proc.stdout is not None
                result.append(self._proc.stdout.readline())
            except BaseException as exc:
                err.append(exc)

        t = threading.Thread(target=_reader, daemon=True)
        t.start()
        t.join(timeout=timeout)
        if t.is_alive():
            raise TimeoutError(
                f"Timed out after {timeout:.1f}s waiting for ha_driver response. "
                f"Stderr tail:\n{self.stderr_logs()[-1000:]}"
            )
        if err:
            raise err[0]
        if not result or not result[0]:
            raise RuntimeError(
                f"ha_driver exited unexpectedly (rc={self._proc.poll()}). "
                f"Stderr:\n{self.stderr_logs()[-2000:]}"
            )
        parsed: dict[str, Any] = json.loads(result[0])
        return parsed

    def wait_ready(self, *, timeout: float = 30.0) -> dict[str, Any]:
        msg = self._read_json_line(timeout=timeout)
        if msg.get("event") != "ready":
            raise RuntimeError(f"ha_driver failed to start: {msg}\n{self.stderr_logs()[-2000:]}")
        return msg

    def request(self, payload: dict[str, Any], *, timeout: float = 15.0) -> dict[str, Any]:
        assert self._proc.stdin is not None
        self._proc.stdin.write(json.dumps(payload) + "\n")
        self._proc.stdin.flush()
        resp = self._read_json_line(timeout=timeout)
        if not resp.get("ok"):
            raise RuntimeError(f"ha_driver command failed: {resp}")
        return resp

    def get_states(self) -> dict[str, str]:
        resp = self.request({"cmd": "states"})
        return {eid: info["state"] for eid, info in resp["states"].items()}

    def call_service(self, domain: str, service: str, data: dict[str, Any]) -> None:
        self.request({"cmd": "call_service", "domain": domain, "service": service, "data": data})

    def close(self, *, timeout: float = 15.0) -> int | None:
        try:
            if self._proc.poll() is None:
                try:
                    self.request({"cmd": "shutdown"}, timeout=5.0)
                except Exception:
                    self._proc.terminate()
                try:
                    self._proc.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    self._proc.kill()
                    self._proc.wait(timeout=5.0)
        finally:
            self._stderr_thread.join(timeout=2.0)
        return self._proc.returncode


def test_homeassistant_modbus_tcp_full_lifecycle() -> None:
    """End-to-end verification of unmodified Home Assistant Core 2026.12.1 Modbus integration."""
    assert_published_virtrig()
    ha_py = _ha_python()

    cfg = EngineConfig(
        seed=42,
        devices=[
            DeviceConfig(
                id="ha_reactor_plc",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "unit_ids": [1],
                    "holding_registers": {10: 42},
                    "typed_holding_registers": [
                        {
                            "address": 0,
                            "data_type": "float32",
                            "value": 65.25,
                            "order": "CDAB",
                        }
                    ],
                    "coils": {0: True},
                },
            )
        ],
    )

    with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
        mb_host, mb_port = sim.get_address("ha_reactor_plc")

        with tempfile.TemporaryDirectory(prefix="virtrig-ha-") as tmp:
            config_dir = Path(tmp)
            ha_http_port = pick_free_port()
            (config_dir / "configuration.yaml").write_text(
                f"""homeassistant:
  name: VirtRigCompat
http:
  server_host: 127.0.0.1
  server_port: {ha_http_port}
modbus:
  - name: virtrig_plc
    type: tcp
    host: {mb_host}
    port: {mb_port}
    timeout: 1
    delay: 0
    message_wait_milliseconds: 30
    sensors:
      - name: Reactor Temperature
        slave: 1
        address: 0
        input_type: holding
        data_type: float32
        swap: word
        precision: 2
        unit_of_measurement: "C"
        scan_interval: 1
      - name: Batch Counter
        slave: 1
        address: 10
        input_type: holding
        data_type: uint16
        scan_interval: 1
    switches:
      - name: Mixer Valve
        slave: 1
        address: 0
        write_type: coil
        verify: {{}}
        scan_interval: 1
""",
                encoding="utf-8",
            )

            client = _HaDriverClient(ha_py, config_dir)
            try:
                # 1. Startup readiness check
                ready = client.wait_ready(timeout=30.0)
                assert ready["version"] == EXPECTED_HA_VERSION
                assert "modbus" in ready["components"]

                def _tracked_states() -> dict[str, str]:
                    st = client.get_states()
                    return {
                        "sensor.reactor_temperature": st.get("sensor.reactor_temperature", ""),
                        "sensor.batch_counter": st.get("sensor.batch_counter", ""),
                        "switch.mixer_valve": st.get("switch.mixer_valve", ""),
                    }

                # 2. Initial connection & reads (FLOAT32 CDAB, UINT16, Coil verify:{})
                poll_until(
                    lambda: (
                        st
                        if (st := _tracked_states())
                        == {
                            "sensor.reactor_temperature": "65.25",
                            "sensor.batch_counter": "42",
                            "switch.mixer_valve": "on",
                        }
                        else None
                    ),
                    timeout=15.0,
                    interval=0.2,
                    description="initial Home Assistant Modbus entity states",
                )

                # 3. Live VirtRig state changes (FLOAT32 CDAB -> 78.50, UINT16 -> 99)
                w0, w1 = _encode_float32_cdab(78.50)
                sim.set_state(
                    "ha_reactor_plc",
                    {
                        "holding_register.0": w0,
                        "holding_register.1": w1,
                        "holding_register.10": 99,
                    },
                )
                poll_until(
                    lambda: (
                        st
                        if (st := _tracked_states())
                        == {
                            "sensor.reactor_temperature": "78.50",
                            "sensor.batch_counter": "99",
                            "switch.mixer_valve": "on",
                        }
                        else None
                    ),
                    timeout=10.0,
                    interval=0.2,
                    description="Home Assistant updated FLOAT32 CDAB=78.50 and UINT16=99",
                )

                # 4. Bidirectional write (switch.turn_off -> FC5 coil 0 = False)
                client.call_service("switch", "turn_off", {"entity_id": "switch.mixer_valve"})
                poll_until(
                    lambda: get_modbus_coil(sim, "ha_reactor_plc", 0) is False,
                    timeout=5.0,
                    interval=0.1,
                    description="VirtRig state store coil[0] == False",
                )
                poll_until(
                    lambda: _tracked_states()["switch.mixer_valve"] == "off",
                    timeout=10.0,
                    interval=0.2,
                    description="Home Assistant readback switch.mixer_valve == 'off'",
                )

                # 5. Communication timeout (drop_response) -> unavailability -> automatic recovery
                sim.inject_fault(
                    FaultRuleConfig(
                        id="ha_drop_response",
                        device_id="ha_reactor_plc",
                        kind="drop_response",
                    )
                )
                sim.set_state("ha_reactor_plc", {"holding_register.10": 101})

                t_fault = time.monotonic()
                timeout_states = poll_until(
                    lambda: (
                        st
                        if (st := _tracked_states())["sensor.reactor_temperature"] == "unavailable"
                        and st["sensor.batch_counter"] == "unavailable"
                        else None
                    ),
                    timeout=20.0,
                    interval=0.25,
                    description="Home Assistant sensors transitioning to unavailable on timeout",
                )
                assert timeout_states["sensor.batch_counter"] == "unavailable"
                assert time.monotonic() - t_fault < 20.0

                # Clear timeout fault and verify automatic recovery to HR[10] == 101
                sim.clear_faults(device_id="ha_reactor_plc")
                poll_until(
                    lambda: (
                        st
                        if (st := _tracked_states())
                        == {
                            "sensor.reactor_temperature": "78.50",
                            "sensor.batch_counter": "101",
                            "switch.mixer_valve": "off",
                        }
                        else None
                    ),
                    timeout=15.0,
                    interval=0.2,
                    description="Home Assistant recovery after drop_response cleared",
                )

                # 6. Forced disconnect + connection_refused -> all 3 unavailable -> reconnect
                sim.set_refusing_connections("ha_reactor_plc", True)
                sim.disconnect_clients("ha_reactor_plc")
                sim.set_state("ha_reactor_plc", {"holding_register.10": 105})

                poll_until(
                    lambda: (
                        st
                        if (st := _tracked_states())
                        == {
                            "sensor.reactor_temperature": "unavailable",
                            "sensor.batch_counter": "unavailable",
                            "switch.mixer_valve": "unavailable",
                        }
                        else None
                    ),
                    timeout=15.0,
                    interval=0.2,
                    description="all 3 Home Assistant entities unavailable during outage",
                )

                # Clear outage and verify automatic reconnection to HR[10] == 105
                sim.set_refusing_connections("ha_reactor_plc", False)
                poll_until(
                    lambda: (
                        st
                        if (st := _tracked_states())
                        == {
                            "sensor.reactor_temperature": "78.50",
                            "sensor.batch_counter": "105",
                            "switch.mixer_valve": "off",
                        }
                        else None
                    ),
                    timeout=15.0,
                    interval=0.2,
                    description="Home Assistant automatic reconnection to HR[10] == 105",
                )
            finally:
                rc = client.close(timeout=15.0)
                write_sanitized_artifact("homeassistant.log", client.stderr_logs())
                assert rc == 0, f"Home Assistant Core driver did not exit cleanly (rc={rc})"
