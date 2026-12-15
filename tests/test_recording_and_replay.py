"""Tests for standard JSONL traffic recording, redaction, and bounded replay."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from pymodbus.client import AsyncModbusTcpClient

from virtrig import (
    DeviceConfig,
    EngineConfig,
    FramingConfig,
    RedactionRule,
    ReplayProtocolAdapter,
    SimulationHarness,
    TrafficRecorder,
    TransportConfig,
    import_candump_log,
    import_tshark_json,
    load_replay_pairs,
)
from virtrig.cli import main as cli_main
from virtrig.transport.socketcan import CanFrame, decode_can_frame


async def test_jsonl_recording_and_redaction_frames_and_state_events(tmp_path: Path) -> None:
    """Verify JSONL trace schema and configured pattern/byte redaction on frames and state."""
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
                            "match": r"^AUTH (?P<token>TOKEN=[A-Z0-9_]+)$",
                            "match_type": "regex",
                            "capture_groups_to_state": True,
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
    # Configured secrets must be redacted in frame preview, frame hex, AND state.changed data
    assert "TOP_SECRET_99" not in raw_text
    assert b"TOP_SECRET_99".hex() not in raw_text
    assert "SESS_PRIVATE_77" not in raw_text
    assert b"SESS_PRIVATE_77".hex() not in raw_text
    assert "504f4e47" not in raw_text

    records = [json.loads(line) for line in raw_text.splitlines() if line.strip()]
    assert len(records) >= 6
    assert recorder.record_count == len(records)
    # 3 frame events + 1 state.changed event redacted
    assert recorder.redacted_count >= 4
    for idx, rec in enumerate(records, start=1):
        assert rec["schema_version"] == "1.0"
        assert rec["seq"] == idx
        assert rec["relative_ms"] >= 0.0
    state_records = [r for r in records if r["kind"] == "state.changed"]
    assert state_records and any(r["redacted"] for r in state_records)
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

    # The starter profile may change its example port. Use an OS-selected one.
    profile = EngineConfig.from_file(profile_file)
    profile.devices[0].transport.port = 0
    profile_file.write_text(profile.model_dump_json(), encoding="utf-8")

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


async def test_recording_and_replay_with_tcp_fragmentation_and_concurrent_sessions(
    tmp_path: Path,
) -> None:
    """Verify fragmented TCP writes and concurrent sessions record and replay cleanly."""
    trace_file = tmp_path / "fragmented_multi_session.jsonl"
    live_cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="sensor",
                protocol="generic_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                framing=FramingConfig(mode="delimiter", delimiter="\n"),
                protocol_options={
                    "rules": [
                        {"match": "CMD_A", "response": "RESP_A"},
                        {"match": "CMD_B", "response": "RESP_B"},
                    ]
                },
            )
        ]
    )

    async def _send_fragmented(
        host: str,
        port: int,
        payload: bytes,
    ) -> bytes:
        reader, writer = await asyncio.open_connection(host, port)
        try:
            for idx in range(0, len(payload), 2):
                writer.write(payload[idx : idx + 2])
                await writer.drain()
                await asyncio.sleep(0.005)
            return await asyncio.wait_for(reader.readline(), timeout=2.0)
        finally:
            writer.close()
            await writer.wait_closed()

    async with SimulationHarness(live_cfg) as harness:
        with TrafficRecorder(harness.engine.events, trace_file):
            host, port = harness.get_address("sensor")
            r_a, r_b = await asyncio.gather(
                _send_fragmented(host, port, b"CMD_A\n"),
                _send_fragmented(host, port, b"CMD_B\n"),
            )
            assert r_a == b"RESP_A\n"
            assert r_b == b"RESP_B\n"

    pairs = load_replay_pairs(trace_file, device_id="sensor")
    assert sorted(pairs) == [(b"CMD_A", b"RESP_A\n"), (b"CMD_B", b"RESP_B\n")]

    # Replay with matching delimiter framing under byte-fragmented TCP + concurrent clients
    replay_cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="sensor-replay",
                protocol="replay",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                framing=FramingConfig(mode="delimiter", delimiter="\n"),
                protocol_options={
                    "trace_path": str(trace_file),
                    "source_device_id": "sensor",
                    "match_mode": "exact_hex",
                    "cursor_scope": "per_connection",
                },
            )
        ]
    )
    async with SimulationHarness(replay_cfg) as replay_harness:
        r_host, r_port = replay_harness.get_address("sensor-replay")
        rep_b, rep_a = await asyncio.gather(
            _send_fragmented(r_host, r_port, b"CMD_B\n"),
            _send_fragmented(r_host, r_port, b"CMD_A\n"),
        )
        assert rep_a == b"RESP_A\n"
        assert rep_b == b"RESP_B\n"


async def test_replay_per_connection_cursor_scope_and_disconnect_cleanup() -> None:
    """Verify per_connection cursor_scope isolates sessions and cleans up cursors on disconnect."""
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="multi-sess",
                protocol="replay",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                framing=FramingConfig(mode="delimiter", delimiter="\n"),
                protocol_options={
                    "match_mode": "sequential",
                    "cursor_scope": "per_connection",
                    "loop": False,
                    "pairs": [
                        {"request_hex": b"Q1".hex(), "response_hex": b"FIRST\n".hex()},
                        {"request_hex": b"Q2".hex(), "response_hex": b"SECOND\n".hex()},
                    ],
                    "unmatched_response_hex": b"END\n".hex(),
                },
            )
        ]
    )
    async with SimulationHarness(cfg) as harness:
        host, port = harness.get_address("multi-sess")

        async def _run_session() -> list[bytes]:
            reader, writer = await asyncio.open_connection(host, port)
            out: list[bytes] = []
            try:
                for req in (b"Q1\n", b"Q2\n", b"Q3\n"):
                    writer.write(req)
                    await writer.drain()
                    out.append(await asyncio.wait_for(reader.readline(), timeout=2.0))
            finally:
                writer.close()
                await writer.wait_closed()
            return out

        s1, s2 = await asyncio.gather(_run_session(), _run_session())
        assert s1 == [b"FIRST\n", b"SECOND\n", b"END\n"]
        assert s2 == [b"FIRST\n", b"SECOND\n", b"END\n"]

        # Sequential third session starts fresh too, and cursor dict is cleaned up on disconnect
        s3 = await _run_session()
        assert s3 == [b"FIRST\n", b"SECOND\n", b"END\n"]
        await asyncio.sleep(0.02)
        adapter = harness.engine.devices.get("multi-sess").protocol
        assert isinstance(adapter, ReplayProtocolAdapter)
        assert len(adapter._conn_seq_indices) == 0


async def test_recorder_and_replay_resource_limits(tmp_path: Path) -> None:
    """Verify TrafficRecorder max_records/max_file_bytes and load_replay_pairs caps."""
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="lim-dev",
                protocol="generic_tcp",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                framing=FramingConfig(mode="delimiter", delimiter="\n"),
                protocol_options={"rules": [{"match": "PING", "response": "PONG"}]},
            )
        ]
    )

    # 1. max_records cap
    rec_limit_path = tmp_path / "max_records.jsonl"
    # 2. max_file_bytes cap
    byte_limit_path = tmp_path / "max_bytes.jsonl"

    async with SimulationHarness(cfg) as harness:
        with (
            TrafficRecorder(harness.engine.events, rec_limit_path, max_records=3) as rec_count,
            TrafficRecorder(
                harness.engine.events, byte_limit_path, max_file_bytes=350
            ) as rec_bytes,
        ):
            host, port = harness.get_address("lim-dev")
            reader, writer = await asyncio.open_connection(host, port)
            try:
                for _ in range(5):
                    writer.write(b"PING\n")
                    await writer.drain()
                    assert await asyncio.wait_for(reader.readline(), timeout=2.0) == b"PONG\n"
            finally:
                writer.close()
                await writer.wait_closed()
            await asyncio.sleep(0.02)

    assert rec_count.limit_reached is True
    assert rec_count.record_count == 3
    assert rec_count.dropped_count >= 1
    assert len(rec_limit_path.read_text(encoding="utf-8").splitlines()) == 3

    assert rec_bytes.limit_reached is True
    assert rec_bytes.dropped_count >= 1
    assert byte_limit_path.stat().st_size <= 350

    # 3. load_replay_pairs enforces max_trace_bytes and max_pairs
    full_trace = tmp_path / "full.jsonl"
    async with SimulationHarness(cfg) as harness:
        with TrafficRecorder(harness.engine.events, full_trace):
            host, port = harness.get_address("lim-dev")
            reader, writer = await asyncio.open_connection(host, port)
            try:
                for _ in range(3):
                    writer.write(b"PING\n")
                    await writer.drain()
                    assert await asyncio.wait_for(reader.readline(), timeout=2.0) == b"PONG\n"
            finally:
                writer.close()
                await writer.wait_closed()

    with pytest.raises(ValueError, match="max_trace_bytes"):
        load_replay_pairs(full_trace, max_trace_bytes=10)
    with pytest.raises(ValueError, match="max_pairs"):
        load_replay_pairs(full_trace, max_pairs=2)


async def test_import_tshark_json_and_replay_with_independent_modbus_client(
    tmp_path: Path,
) -> None:
    """Import an authorized tshark -T json Modbus TCP capture and replay over real TCP."""
    # Realistic tshark -T json -e ... export (colon-separated hex + empty-payload ACK skipped)
    tshark_packets = [
        # SYN/ACK packet without tcp.payload -> skipped cleanly
        {
            "_source": {
                "layers": {
                    "frame.time_epoch": ["1700000000.000"],
                    "tcp.stream": ["0"],
                    "tcp.srcport": ["54321"],
                    "tcp.dstport": ["502"],
                }
            }
        },
        # Client -> Device: Modbus TCP Read Holding Registers (addr=0, count=2, unit=1, TID=0x0007)
        {
            "_source": {
                "layers": {
                    "frame.time_epoch": ["1700000000.010"],
                    "tcp.stream": ["0"],
                    "tcp.srcport": ["54321"],
                    "tcp.dstport": ["502"],
                    "tcp.payload": ["00:07:00:00:00:06:01:03:00:00:00:02"],
                }
            }
        },
        # Device -> Client: Response [300, 400] (0x012c, 0x0190)
        {
            "_source": {
                "layers": {
                    "frame.time_epoch": ["1700000000.025"],
                    "tcp.stream": ["0"],
                    "tcp.srcport": ["502"],
                    "tcp.dstport": ["54321"],
                    "tcp.payload": ["00:07:00:00:00:07:01:03:04:01:2c:01:90"],
                }
            }
        },
    ]
    capture_file = tmp_path / "authorized_lab.json"
    out_trace = tmp_path / "imported.jsonl"
    capture_file.write_text(json.dumps(tshark_packets), encoding="utf-8")

    # Verify CLI `virtrig import-trace` works end-to-end
    rc = cli_main(
        [
            "import-trace",
            str(capture_file),
            "--device-port",
            "502",
            "-o",
            str(out_trace),
            "--device-id",
            "lab-plc",
        ]
    )
    assert rc == 0
    assert len(load_replay_pairs(out_trace, device_id="lab-plc")) == 1

    # Replay imported capture against an independent AsyncModbusTcpClient (different TID)
    replay_cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="replayed-lab",
                protocol="replay",
                transport=TransportConfig(type="tcp", host="127.0.0.1", port=0),
                protocol_options={
                    "trace_path": str(out_trace),
                    "source_device_id": "lab-plc",
                    "modbus_mbap_echo_tid": True,
                },
            )
        ]
    )
    async with SimulationHarness(replay_cfg) as h:
        host, port = h.get_address("replayed-lab")
        cli = AsyncModbusTcpClient(host=host, port=port, timeout=2.0)
        assert await cli.connect()
        try:
            rd = await cli.read_holding_registers(0, count=2, device_id=1)
            assert not rd.isError()
            assert rd.registers == [300, 400]
        finally:
            cli.close()

    # Verify redaction and input size cap on import_tshark_json
    secret_pkt = [
        {
            "_source": {
                "layers": {
                    "tcp": {
                        "tcp.stream": "1",
                        "tcp.srcport": "55555",
                        "tcp.dstport": "9000",
                        "tcp.payload": b"AUTH TOKEN=LAB_SECRET_99\n".hex(),
                    }
                }
            }
        }
    ]
    sec_in = tmp_path / "sec.json"
    sec_out = tmp_path / "sec.jsonl"
    sec_in.write_text(json.dumps(secret_pkt), encoding="utf-8")
    rep = import_tshark_json(
        sec_in,
        sec_out,
        device_port=9000,
        redaction_rules=[
            RedactionRule(pattern=r"TOKEN=[A-Z0-9_]+", replacement="TOKEN=[REDACTED]")
        ],
    )
    assert rep.records_written == 1
    assert rep.redacted_count == 1
    raw_out = sec_out.read_text(encoding="utf-8")
    assert "LAB_SECRET_99" not in raw_out
    assert b"LAB_SECRET_99".hex() not in raw_out

    with pytest.raises(ValueError, match="max_input_bytes"):
        import_tshark_json(sec_in, sec_out, device_port=9000, max_input_bytes=10)


def test_candump_replay_pairs(tmp_path: Path) -> None:
    src, dst = tmp_path / "capture.log", tmp_path / "trace.jsonl"
    src.write_bytes(
        b"(1700000000.999999)  vcan0 123#1122\r\n"
        b"(1700000001.000000) vcan1 123#00\n"
        b"(1700000001.000001) vcan0 455#\n"
        b"(1700000001.000002) vcan0 18daf110##7" + b"12" * 64 + b"\n"
        b"(1700000001.002000) vcan0 00000123#\n"
        b"(1700000001.003000) vcan0 18DAF110##1aabb"
    )
    report = import_candump_log(src, dst, request_ids={0x123}, response_ids={0x18DAF110})
    assert (report.records_written, report.skipped_packets, report.redacted_count) == (5, 1, 0)
    rows = [json.loads(line) for line in dst.read_text().splitlines()]
    assert all(row["schema_version"] == "1.0" for row in rows)
    assert [row["bytes"] for row in rows] == [16, 16, 72, 16, 72]
    assert [row["relative_ms"] for row in rows[:3]] == [0, 0.001, 0.003]
    pairs = load_replay_pairs(dst)
    assert len(pairs) == 2
    assert decode_can_frame(pairs[0][0]) == CanFrame(0x123, b"\x11\x22")
    assert decode_can_frame(pairs[0][1]) == CanFrame(
        0x18DAF110,
        b"\x12" * 64,
        is_extended=True,
        is_fd=True,
        bitrate_switch=True,
        error_state_indicator=True,
    )
    assert decode_can_frame(pairs[1][0]) == CanFrame(0x123, b"", is_extended=True)
    assert decode_can_frame(pairs[1][1]) == CanFrame(
        0x18DAF110, b"\xaa\xbb", is_extended=True, is_fd=True, bitrate_switch=True
    )


@pytest.mark.parametrize(
    "line",
    [
        b"bad timestamp",
        b"\n",
        b"(1.000000) can0 123#AA X",
        b"(1.000000) can0 123#" + b" " * 256,
        b"(1.000000) can0 800#",
        b"(1.000000) can0 20000000#00",
        b"(1.000000) can0 123#A",
        b"(1.000000) can0 123#" + b"aa" * 9,
        b"(1.000000) can0 123##",
        b"(1.000000) can0 123##8FF",
        b"(1.000000) can0 123##0" + b"aa" * 9,
        b"(1.000000) can0 123#\xff",
    ],
)
def test_candump_invalid_line(tmp_path: Path, line: bytes) -> None:
    src, dst = tmp_path / "capture.log", tmp_path / "trace.jsonl"
    src.write_bytes(b"(1.000000) vcan0 123#11\n" + line)
    dst.write_text("previous trace")
    with pytest.raises(ValueError, match="line 2"):
        import_candump_log(src, dst, request_ids={0x123}, response_ids={0x124})
    assert dst.read_text() == "previous trace"


def test_candump_limits_and_redaction(tmp_path: Path) -> None:
    src, dst = tmp_path / "capture.log", tmp_path / "trace.jsonl"
    data = b"(1.000000) vcan0 123#534543524554\n(2.000000) vcan0 124##011\n"
    src.write_bytes(data)
    with pytest.raises(ValueError, match="max_input_bytes"):
        import_candump_log(
            src, dst, request_ids={0x123}, response_ids={0x124}, max_input_bytes=len(data) - 1
        )
    with pytest.raises(ValueError, match="max_frame_bytes"):
        import_candump_log(src, dst, request_ids={0x123}, response_ids={0x124}, max_frame_bytes=71)
    with pytest.raises(ValueError, match="disjoint"):
        import_candump_log(src, dst, request_ids={1}, response_ids={1})
    with pytest.raises(ValueError, match="CAN arbitration IDs"):
        import_candump_log(src, dst, request_ids={True}, response_ids={0x124})
    report = import_candump_log(
        src,
        dst,
        request_ids={0x123},
        response_ids={0x124},
        max_input_bytes=len(data),
        max_records=1,
        max_frame_bytes=16,
        redaction_rules=[RedactionRule(hex_pattern="534543524554", replacement_hex="00" * 6)],
    )
    assert (report.records_written, report.skipped_packets, report.redacted_count) == (1, 1, 1)
    text = dst.read_text()
    assert "SECRET" not in text and "534543524554" not in text
    row = json.loads(text)
    assert row["redacted"] and decode_can_frame(bytes.fromhex(row["hex"])) == CanFrame(
        0x123, b"\0" * 6
    )


def test_candump_cli(tmp_path: Path) -> None:
    src, dst = tmp_path / "capture.log", tmp_path / "trace.jsonl"
    src.write_bytes(
        b"(1.000000) can0 123#22F1534543524554\n(1.100000) can0 124#01\n"
        b"(2.000000) can0 123#2EF1534543524554\n(2.100000) can0 124#02\n"
    )
    args = ["import-trace", str(src), "-o", str(dst)]
    with pytest.raises(SystemExit):
        cli_main(args)
    with pytest.raises(SystemExit):
        cli_main([*args, "--format", "candump"])
    assert (
        cli_main(
            [
                *args,
                "--format",
                "candump",
                "--request-id",
                "0x122",
                "--request-id",
                "123",
                "--response-id",
                "124",
                "--redact",
                "SECRET",
            ]
        )
        == 0
    )
    [(first, first_reply), (second, second_reply)] = load_replay_pairs(dst)
    assert decode_can_frame(first) == CanFrame(0x123, b"\x22\xf1" + bytes(6))
    assert decode_can_frame(second) == CanFrame(0x123, b"\x2e\xf1" + bytes(6))
    assert decode_can_frame(first_reply) == CanFrame(0x124, b"\x01")
    assert decode_can_frame(second_reply) == CanFrame(0x124, b"\x02")
    assert "SECRET" not in dst.read_text() and "534543524554" not in dst.read_text()


def test_candump_output_byte_limit(tmp_path: Path) -> None:
    src, dst = tmp_path / "capture.log", tmp_path / "trace.jsonl"
    src.write_bytes(b"(1.000000) a 123##0\n(1.001000) a 124##0\n")
    import_candump_log(src, dst, request_ids={0x123}, response_ids={0x124})
    expected = dst.read_bytes()
    assert len(expected.splitlines()) == 2
    dst.write_bytes(b"previous trace")
    for limit in (0, -1, len(expected) - 1):
        with pytest.raises(ValueError, match="max_output_bytes"):
            import_candump_log(
                src, dst, request_ids={0x123}, response_ids={0x124}, max_output_bytes=limit
            )
        assert dst.read_bytes() == b"previous trace"
        assert set(tmp_path.iterdir()) == {src, dst}

    import_candump_log(
        src, dst, request_ids={0x123}, response_ids={0x124}, max_output_bytes=len(expected)
    )
    assert dst.read_bytes() == expected


def test_candump_mask_spans(tmp_path: Path) -> None:
    src, dst = tmp_path / "capture.log", tmp_path / "trace.jsonl"
    src.write_bytes(b"(1.000000) a 123##0FF41414241EE\n(1.001000) a 124#00\n")
    dst.write_text("previous trace")
    with pytest.raises(ValueError, match=r"replacement_hex.*length"):
        import_candump_log(
            src,
            dst,
            request_ids={0x123},
            response_ids={0x124},
            redaction_rules=[RedactionRule(hex_pattern="4141", replacement_hex="00")],
        )
    assert dst.read_text() == "previous trace"
    import_candump_log(
        src,
        dst,
        request_ids={0x123},
        response_ids={0x124},
        redaction_rules=[RedactionRule(pattern="A+")],
    )
    [(request, _)] = load_replay_pairs(dst)
    assert decode_can_frame(request) == CanFrame(0x123, b"\xff\x00\x00B\x00\xee", is_fd=True)


@pytest.mark.parametrize(
    ("frame", "reason"),
    [("123#R", "RTR"), ("123#R4 T", "RTR"), ("20000004#0000000000000000", "CAN error")],
)
def test_candump_unsupported_frame(tmp_path: Path, frame: str, reason: str) -> None:
    src, dst = tmp_path / "capture.log", tmp_path / "trace.jsonl"
    src.write_text(f"(1.000000) vcan0 {frame}\n")
    with pytest.raises(ValueError, match=f"line 1: unsupported {reason} frame"):
        import_candump_log(src, dst, request_ids={0x123}, response_ids={0x124})
    assert not dst.exists()


@pytest.mark.parametrize(
    ("frames", "reason"),
    [
        (["123#01", "123#02", "124#BB"], "line 2: .*unmatched request"),
        (["124#AA"], "line 1: .*unsolicited response"),
        (["123#01", "124#AA", "124#BB"], "line 3: .*unsolicited response"),
    ],
)
def test_candump_ambiguous_pairs(tmp_path: Path, frames: list[str], reason: str) -> None:
    src, dst = tmp_path / "capture.log", tmp_path / "trace.jsonl"
    src.write_text("".join(f"({i}.000000) vcan0 {frame}\n" for i, frame in enumerate(frames)))
    dst.write_text("previous trace")
    with pytest.raises(ValueError, match=reason):
        import_candump_log(src, dst, request_ids={0x123}, response_ids={0x124})
    assert dst.read_text() == "previous trace"
    assert set(tmp_path.iterdir()) == {src, dst}


def test_candump_interleaved_interfaces(tmp_path: Path) -> None:
    src, dst = tmp_path / "capture.log", tmp_path / "trace.jsonl"
    # CanutilsLogWriter-style R/T columns describe capture direction, not protocol roles.
    src.write_bytes(
        b"(1700000000.100000) vcan0 123#1122 R\n"
        b"(1700000000.110000) vcan1 123#33 T\n"
        b"(1700000000.120000) vcan1 124#BB R\n"
        b"(1700000000.130000) vcan0 124##0AA T\n"
    )
    import_candump_log(src, dst, request_ids={0x123}, response_ids={0x124})
    assert [
        (decode_can_frame(q).data, decode_can_frame(r).data) for q, r in load_replay_pairs(dst)
    ] == [(b"\x33", b"\xbb"), (b"\x11\x22", b"\xaa")]
