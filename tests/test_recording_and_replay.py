"""Tests for standard JSONL traffic recording, redaction, and bounded replay."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from pymodbus.client import AsyncModbusTcpClient

from virtrig import (
    DeviceConfig,
    EngineConfig,
    FramingConfig,
    RedactionRule,
    SimulationHarness,
    TrafficRecorder,
    TransportConfig,
    load_replay_pairs,
)
from virtrig.cli import main as cli_main


async def test_jsonl_recording_and_redaction_leak_free(tmp_path: Path) -> None:
    """Verify JSONL trace schema and leak-free text + binary redaction (both preview and hex)."""
    trace_file = tmp_path / "trace.jsonl"
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="auth-dev",
                protocol="generic_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                framing=FramingConfig(mode="delimiter", delimiter="\n"),
                protocol_options={
                    "rules": [
                        {
                            "match": r"^AUTH .*$",
                            "match_type": "regex",
                            "response": "OK SESSION=SESS_PRIVATE_77",
                        },
                        {"match": "PING", "response": "PONG"},
                    ]
                },
            )
        ]
    )

    async with SimulationHarness(cfg) as harness:
        rules = [
            RedactionRule(pattern=r"TOKEN=[A-Z0-9_]+", replacement="TOKEN=[REDACTED]"),
            RedactionRule(pattern=r"SESSION=[A-Z0-9_]+", replacement="SESSION=[REDACTED]"),
            RedactionRule(hex_pattern="504f4e47", replacement_hex="00000000"),  # "PONG"
        ]
        with TrafficRecorder(harness.engine.events, trace_file, redaction_rules=rules) as recorder:
            host, port = harness.get_address("auth-dev")
            reader, writer = await asyncio.open_connection(host, port)
            try:
                writer.write(b"AUTH TOKEN=TOP_SECRET_99\n")
                await writer.drain()
                resp1 = await asyncio.wait_for(reader.readline(), timeout=2.0)
                assert resp1 == b"OK SESSION=SESS_PRIVATE_77\n"

                writer.write(b"PING\n")
                await writer.drain()
                resp2 = await asyncio.wait_for(reader.readline(), timeout=2.0)
                assert resp2 == b"PONG\n"
            finally:
                writer.close()
                await writer.wait_closed()
            await asyncio.sleep(0.02)

    raw_text = trace_file.read_text(encoding="utf-8")
    # Secrets must NEVER leak in either ASCII preview or hex bytes!
    assert "TOP_SECRET_99" not in raw_text
    assert b"TOP_SECRET_99".hex() not in raw_text
    assert "SESS_PRIVATE_77" not in raw_text
    assert b"SESS_PRIVATE_77".hex() not in raw_text
    assert "504f4e47" not in raw_text

    records = [json.loads(line) for line in raw_text.splitlines() if line.strip()]
    assert len(records) >= 5
    assert recorder.record_count == len(records)
    assert recorder.redacted_count == 3
    for idx, rec in enumerate(records, start=1):
        assert rec["schema_version"] == "1.0"
        assert rec["seq"] == idx
        assert rec["relative_ms"] >= 0.0
    frame_records = [r for r in records if r["kind"] in ("frame.received", "frame.sent")]
    assert any(r["redacted"] and "TOKEN=[REDACTED]" in r["preview"] for r in frame_records)
    assert any(r["redacted"] and "SESSION=[REDACTED]" in r["preview"] for r in frame_records)


async def test_record_and_replay_modbus_tcp_with_dynamic_transaction_ids(tmp_path: Path) -> None:
    """Record real Modbus TCP exchanges and replay them against an independent pymodbus client."""
    trace_file = tmp_path / "modbus_session.jsonl"

    # Phase 1: Record real Modbus TCP interactions
    live_cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="live-plc",
                protocol="modbus_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "unit_ids": [1],
                    "holding_registers": {0: 111, 1: 222, 2: 333},
                    "input_registers": {0: 999},
                },
            )
        ]
    )
    async with SimulationHarness(live_cfg) as harness:
        with TrafficRecorder(harness.engine.events, trace_file):
            host, port = harness.get_address("live-plc")
            client = AsyncModbusTcpClient(host=host, port=port, timeout=2.0)
            assert await client.connect()
            try:
                r1 = await client.read_holding_registers(0, count=3, device_id=1)
                assert r1.registers == [111, 222, 333]
                r2 = await client.read_input_registers(0, count=1, device_id=1)
                assert r2.registers == [999]
            finally:
                client.close()

    pairs = load_replay_pairs(trace_file, device_id="live-plc")
    assert len(pairs) == 2

    # Phase 2: Replay recorded Modbus TCP trace with live Transaction ID echoing
    replay_cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="replayed-plc",
                protocol="replay",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "trace_path": str(trace_file),
                    "source_device_id": "live-plc",
                    "match_mode": "exact_hex",
                    "modbus_mbap_echo_tid": True,
                },
            )
        ]
    )
    async with SimulationHarness(replay_cfg) as replay_harness:
        r_host, r_port = replay_harness.get_address("replayed-plc")
        replay_client = AsyncModbusTcpClient(host=r_host, port=r_port, timeout=2.0)
        assert await replay_client.connect()
        try:
            # Query in opposite order so Transaction IDs do NOT match recorded TIDs
            ir = await replay_client.read_input_registers(0, count=1, device_id=1)
            assert not ir.isError()
            assert ir.registers == [999]

            hr = await replay_client.read_holding_registers(0, count=3, device_id=1)
            assert not hr.isError()
            assert hr.registers == [111, 222, 333]
        finally:
            replay_client.close()


async def test_replay_sequential_mode_and_unmatched_fallback() -> None:
    """Verify sequential replay mode with loop=False and unmatched fallback response."""
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="seq-replay",
                protocol="replay",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                framing=FramingConfig(mode="delimiter", delimiter="\n"),
                protocol_options={
                    "match_mode": "sequential",
                    "loop": False,
                    "pairs": [
                        {"request_hex": b"STEP1".hex(), "response_hex": b"ONE\n".hex()},
                        {"request_hex": b"STEP2".hex(), "response_hex": b"TWO\n".hex()},
                    ],
                    "unmatched_response_hex": b"DONE\n".hex(),
                },
            )
        ]
    )
    async with SimulationHarness(cfg) as harness:
        host, port = harness.get_address("seq-replay")
        reader, writer = await asyncio.open_connection(host, port)
        try:
            for req, expected in (
                (b"ANY_1\n", b"ONE\n"),
                (b"ANY_2\n", b"TWO\n"),
                (b"ANY_3\n", b"DONE\n"),
            ):
                writer.write(req)
                await writer.drain()
                got = await asyncio.wait_for(reader.readline(), timeout=2.0)
                assert got == expected
        finally:
            writer.close()
            await writer.wait_closed()


def test_cli_record_flag_writes_valid_jsonl(tmp_path: Path) -> None:
    """Verify CLI `virtrig run --record <file.jsonl>` writes valid JSONL output."""
    profile_file = tmp_path / "device.yaml"
    trace_file = tmp_path / "cli_trace.jsonl"
    assert cli_main(["init", "generic_tcp", "-o", str(profile_file)]) == 0

    # Replace fixed port with ephemeral port 0 so test never collides
    content = profile_file.read_text(encoding="utf-8").replace("port: 9001", "port: 0")
    profile_file.write_text(content, encoding="utf-8")

    rc = cli_main(
        [
            "run",
            str(profile_file),
            "--duration",
            "0.05",
            "--record",
            str(trace_file),
            "--redact",
            r"SECRET=[A-Z0-9]+",
        ]
    )
    assert rc == 0
    assert trace_file.exists()
    # Empty trace (0 connections) is still valid JSONL; ensure file is readable UTF-8
    for line in trace_file.read_text(encoding="utf-8").splitlines():
        if line.strip():
            obj = json.loads(line)
            assert obj["schema_version"] == "1.0"
