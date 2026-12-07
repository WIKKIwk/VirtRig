"""Independent Manufacturing Batching & Dosing Controller (ZERO VirtRig imports).

Demonstrates practical production integration patterns against real TCP/Modbus/MT-SICS
endpoints:
- Material weighing with MT-SICS tare and stable net weight verification
- Production state transitions across a Modbus TCP PLC and Modbus RTU-over-TCP mixer
- Exponential-backoff retries and automatic reconnection across outages/faults
- Two-layer duplicate operation prevention (application ledger + PLC sequence fence)
- Automated post-run business invariant verification
"""

from __future__ import annotations

import asyncio
import contextlib
import struct
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import IntEnum
from typing import TypeVar

from pymodbus.client import AsyncModbusTcpClient
from pymodbus.exceptions import ModbusException
from pymodbus.framer import FramerType

_T = TypeVar("_T")


class BatchState(IntEnum):
    IDLE = 0
    TARED = 1
    DOSING = 2
    COMPLETE = 3
    FAULT = 9


@dataclass(frozen=True, slots=True)
class BatchWorkOrder:
    """Synthetic manufacturing work order."""

    order_id: str
    batch_seq: int
    material_code: str
    target_grams: float
    tolerance_grams: float
    mixer_rpm: int


@dataclass(frozen=True, slots=True)
class BatchExecutionRecord:
    """Immutable audit record of one committed batch."""

    order_id: str
    batch_seq: int
    material_code: str
    measured_net_grams: float
    target_grams: float
    tolerance_grams: float
    retries_used: int
    reconciled_after_disconnect: bool = False


@dataclass
class BatchLedger:
    """In-memory manufacturing execution ledger preventing duplicate order commits."""

    records: list[BatchExecutionRecord] = field(default_factory=list)
    duplicate_rejections: int = 0
    total_retries: int = 0

    def find_by_order(self, order_id: str) -> BatchExecutionRecord | None:
        for rec in self.records:
            if rec.order_id == order_id:
                return rec
        return None

    def find_by_seq(self, batch_seq: int) -> BatchExecutionRecord | None:
        for rec in self.records:
            if rec.batch_seq == batch_seq:
                return rec
        return None

    def record_commit(self, record: BatchExecutionRecord) -> None:
        if self.find_by_order(record.order_id) is not None:
            raise RuntimeError(f"Invariant violation: duplicate order commit {record.order_id!r}")
        if self.find_by_seq(record.batch_seq) is not None:
            raise RuntimeError(f"Invariant violation: duplicate batch_seq {record.batch_seq}")
        self.records.append(record)


@dataclass(frozen=True, slots=True)
class LineHardwareSnapshot:
    """Observed hardware state read back from PLC and mixer via standard Modbus."""

    plc_state: int
    plc_last_committed_seq: int
    plc_last_dispensed_grams: float
    plc_total_completed: int
    plc_valve_open: bool
    mixer_rpm: int
    mixer_last_seq: int
    mixer_running: bool


def _encode_cdab_float32(value: float) -> list[int]:
    raw = struct.pack(">f", value)
    hi = int.from_bytes(raw[0:2], "big")
    lo = int.from_bytes(raw[2:4], "big")
    return [lo, hi]


def _decode_cdab_float32(regs: list[int]) -> float:
    lo, hi = regs[0], regs[1]
    raw = hi.to_bytes(2, "big") + lo.to_bytes(2, "big")
    return float(struct.unpack(">f", raw)[0])


class MtSicsScaleClient:
    """Minimal independent MT-SICS TCP client using stdlib asyncio."""

    def __init__(self, host: str, port: int, *, timeout: float = 1.5) -> None:
        self._host = host
        self._port = port
        self._timeout = timeout

    async def send_command(self, cmd: str) -> str:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(self._host, self._port),
            timeout=self._timeout,
        )
        try:
            writer.write(f"{cmd}\r\n".encode("ascii"))
            await writer.drain()
            raw = await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=self._timeout)
            return raw.decode("ascii").strip()
        finally:
            writer.close()
            with contextlib.suppress(OSError, ConnectionError):
                await writer.wait_closed()

    async def read_stable_weight(self) -> float:
        reply = await self.send_command("S")
        if reply.startswith("ET"):
            raise OSError(f"Scale transmission error: {reply}")
        if reply.startswith("S I"):
            raise RuntimeError("Scale reading unstable (S I)")
        if reply.startswith("S +") or reply.startswith("S -"):
            raise ValueError(f"Scale out of range: {reply}")
        if not reply.startswith("S S"):
            raise OSError(f"Unexpected scale response: {reply!r}")
        parts = reply.split()
        return float(parts[2])

    async def tare_scale(self) -> None:
        reply = await self.send_command("T")
        if not reply.startswith("T S"):
            raise RuntimeError(f"Scale tare failed: {reply!r}")


class ManufacturingBatchController:
    """Executes batch work orders with retries, recovery, and idempotency guards."""

    def __init__(
        self,
        *,
        scale_addr: tuple[str, int],
        plc_addr: tuple[str, int],
        mixer_addr: tuple[str, int],
        max_retries: int = 5,
        base_backoff_s: float = 0.03,
    ) -> None:
        self._scale = MtSicsScaleClient(*scale_addr)
        self._plc_addr = plc_addr
        self._mixer_addr = mixer_addr
        self._max_retries = max_retries
        self._base_backoff_s = base_backoff_s
        self.ledger = BatchLedger()

    async def _with_retry(self, op_name: str, fn: Callable[[], Awaitable[_T]]) -> tuple[_T, int]:
        retries = 0
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                return await fn(), retries
            except (OSError, ConnectionError, TimeoutError, ModbusException, RuntimeError) as exc:
                last_exc = exc
                if attempt >= self._max_retries:
                    break
                retries += 1
                self.ledger.total_retries += 1
                await asyncio.sleep(self._base_backoff_s * (1.5**attempt))
        raise RuntimeError(
            f"Operation {op_name!r} failed after {retries} retries: {last_exc!r}"
        ) from last_exc

    async def _plc_call(self, fn: Callable[[AsyncModbusTcpClient], Awaitable[_T]]) -> _T:
        cli = AsyncModbusTcpClient(
            host=self._plc_addr[0],
            port=self._plc_addr[1],
            timeout=1.0,
            retries=0,
        )
        if not await cli.connect():
            raise ConnectionError(f"Cannot connect to hopper PLC at {self._plc_addr}")
        try:
            return await fn(cli)
        finally:
            cli.close()

    async def _mixer_call(self, fn: Callable[[AsyncModbusTcpClient], Awaitable[_T]]) -> _T:
        cli = AsyncModbusTcpClient(
            host=self._mixer_addr[0],
            port=self._mixer_addr[1],
            framer=FramerType.RTU,
            timeout=1.0,
            retries=0,
        )
        if not await cli.connect():
            raise ConnectionError(f"Cannot connect to mixer RTU at {self._mixer_addr}")
        try:
            return await fn(cli)
        finally:
            cli.close()

    async def read_hardware_snapshot(self) -> LineHardwareSnapshot:
        """Read current live state from both Modbus TCP PLC and Modbus RTU mixer."""

        async def _read_plc(cli: AsyncModbusTcpClient) -> tuple[list[int], bool]:
            regs = await cli.read_holding_registers(0, count=5, device_id=1)
            coils = await cli.read_coils(0, count=2, device_id=1)
            if regs.isError() or coils.isError():
                raise ModbusException("PLC snapshot read error")
            return list(regs.registers), bool(coils.bits[0])

        async def _read_mixer(cli: AsyncModbusTcpClient) -> tuple[list[int], bool]:
            regs = await cli.read_holding_registers(0, count=2, device_id=2)
            coils = await cli.read_coils(0, count=1, device_id=2)
            if regs.isError() or coils.isError():
                raise ModbusException("Mixer snapshot read error")
            return list(regs.registers), bool(coils.bits[0])

        (plc_regs, valve_open), _ = await self._with_retry(
            "read_plc_snapshot", lambda: self._plc_call(_read_plc)
        )
        (mix_regs, mix_running), _ = await self._with_retry(
            "read_mixer_snapshot", lambda: self._mixer_call(_read_mixer)
        )
        return LineHardwareSnapshot(
            plc_state=plc_regs[0],
            plc_last_committed_seq=plc_regs[1],
            plc_last_dispensed_grams=_decode_cdab_float32(plc_regs[2:4]),
            plc_total_completed=plc_regs[4],
            plc_valve_open=valve_open,
            mixer_rpm=mix_regs[0],
            mixer_last_seq=mix_regs[1],
            mixer_running=mix_running,
        )

    async def execute_batch(
        self,
        order: BatchWorkOrder,
        *,
        on_valve_opened: Callable[[BatchWorkOrder], Awaitable[None]] | None = None,
    ) -> BatchExecutionRecord:
        """Execute one batch work order idempotently with full fault recovery."""
        # Layer 1 duplicate prevention: check application ledger first
        existing = self.ledger.find_by_order(order.order_id)
        if existing is not None:
            self.ledger.duplicate_rejections += 1
            return existing

        batch_retries = 0

        # 1. Check PLC idempotency fence BEFORE dispensing
        snap_before = await self.read_hardware_snapshot()
        if snap_before.plc_last_committed_seq >= order.batch_seq:
            self.ledger.duplicate_rejections += 1
            rec = BatchExecutionRecord(
                order_id=order.order_id,
                batch_seq=order.batch_seq,
                material_code=order.material_code,
                measured_net_grams=round(snap_before.plc_last_dispensed_grams, 2),
                target_grams=order.target_grams,
                tolerance_grams=order.tolerance_grams,
                retries_used=0,
                reconciled_after_disconnect=True,
            )
            self.ledger.record_commit(rec)
            return rec

        # 2. Tare weighing scale & mark PLC TARED
        _, r = await self._with_retry("tare_scale", self._scale.tare_scale)
        batch_retries += r

        async def _set_tared(cli: AsyncModbusTcpClient) -> None:
            res = await cli.write_register(0, int(BatchState.TARED), device_id=1)
            if res.isError():
                raise ModbusException(f"PLC write TARED failed: {res}")

        _, r = await self._with_retry("plc_set_tared", lambda: self._plc_call(_set_tared))
        batch_retries += r

        # 3. Open hopper valve & enter DOSING state
        async def _start_dosing(cli: AsyncModbusTcpClient) -> None:
            r1 = await cli.write_register(0, int(BatchState.DOSING), device_id=1)
            r2 = await cli.write_coil(0, True, device_id=1)
            if r1.isError() or r2.isError():
                raise ModbusException("PLC start dosing failed")

        _, r = await self._with_retry("plc_start_dosing", lambda: self._plc_call(_start_dosing))
        batch_retries += r

        # Hook representing physical material flowing onto scale during dosing
        if on_valve_opened is not None:
            await on_valve_opened(order)

        # 4. Read stable net weight from MT-SICS scale (retries through ET / unstable S I)
        measured_grams, r = await self._with_retry("read_weight", self._scale.read_stable_weight)
        batch_retries += r

        if abs(measured_grams - order.target_grams) > order.tolerance_grams:
            raise ValueError(
                f"Batch {order.order_id} weight {measured_grams:.2f}g outside tolerance "
                f"{order.target_grams:.2f} +/- {order.tolerance_grams:.2f}g"
            )

        # 5. Close valve & commit batch atomically on PLC with idempotency check on retry!
        reconciled = False

        async def _commit_plc(cli: AsyncModbusTcpClient) -> None:
            nonlocal reconciled
            # Re-read sequence fence on every attempt so a disconnect-after-write
            # NEVER increments TOTAL_COMPLETED_BATCHES twice!
            check = await cli.read_holding_registers(1, count=1, device_id=1)
            if check.isError():
                raise ModbusException("PLC fence read failed")
            if check.registers[0] >= order.batch_seq:
                reconciled = True
                # Ensure valve is closed safely
                await cli.write_coil(0, False, device_id=1)
                return

            cur_total_resp = await cli.read_holding_registers(4, count=1, device_id=1)
            if cur_total_resp.isError():
                raise ModbusException("PLC total counter read failed")
            next_total = cur_total_resp.registers[0] + 1

            cdab = _encode_cdab_float32(measured_grams)
            # Single atomic FC 0x10 write of regs 0..4:
            # [state=COMPLETE, last_seq, disp_lo, disp_hi, next_total]
            wr = await cli.write_registers(
                0,
                [int(BatchState.COMPLETE), order.batch_seq, cdab[0], cdab[1], next_total],
                device_id=1,
            )
            if wr.isError():
                raise ModbusException(f"PLC atomic commit failed: {wr}")
            vc = await cli.write_coil(0, False, device_id=1)
            if vc.isError():
                raise ModbusException("PLC valve close failed")

        _, r = await self._with_retry("plc_atomic_commit", lambda: self._plc_call(_commit_plc))
        batch_retries += r

        # 6. Command Modbus RTU-over-TCP mixer with matching sequence fence
        async def _command_mixer(cli: AsyncModbusTcpClient) -> None:
            wr = await cli.write_registers(0, [order.mixer_rpm, order.batch_seq], device_id=2)
            mc = await cli.write_coil(0, True, device_id=2)
            if wr.isError() or mc.isError():
                raise ModbusException("Mixer command failed")

        _, r = await self._with_retry("mixer_start", lambda: self._mixer_call(_command_mixer))
        batch_retries += r

        rec = BatchExecutionRecord(
            order_id=order.order_id,
            batch_seq=order.batch_seq,
            material_code=order.material_code,
            measured_net_grams=round(measured_grams, 2),
            target_grams=order.target_grams,
            tolerance_grams=order.tolerance_grams,
            retries_used=batch_retries,
            reconciled_after_disconnect=reconciled,
        )
        self.ledger.record_commit(rec)
        return rec


def verify_business_invariants(
    ledger: BatchLedger,
    snapshot: LineHardwareSnapshot,
    expected_orders: list[BatchWorkOrder],
) -> None:
    """Assert end-to-end industrial business invariants across ledger, PLC, and mixer."""
    # 1. Exact order count, zero duplicates
    order_ids = [r.order_id for r in ledger.records]
    assert len(order_ids) == len(set(order_ids)), f"Duplicate order IDs in ledger: {order_ids}"
    assert len(ledger.records) == len(expected_orders), (
        f"Expected {len(expected_orders)} committed orders, got {len(ledger.records)}"
    )

    # 2. Every batch weight within tolerance
    for rec in ledger.records:
        delta = abs(rec.measured_net_grams - rec.target_grams)
        assert delta <= rec.tolerance_grams, (
            f"Order {rec.order_id} weight delta {delta:.2f}g > tolerance {rec.tolerance_grams:.2f}g"
        )

    # 3. PLC counter matches ledger (no double-counting across disconnect-after-commit retries)
    assert snapshot.plc_total_completed == len(ledger.records), (
        f"PLC counter ({snapshot.plc_total_completed}) != ledger ({len(ledger.records)})"
    )

    # 4. Safe post-batch hardware state (valve closed, state COMPLETE)
    assert snapshot.plc_valve_open is False, "Safety invariant failed: hopper valve still OPEN"
    assert snapshot.plc_state == int(BatchState.COMPLETE), (
        f"Expected PLC state COMPLETE (3), got {snapshot.plc_state}"
    )

    # 5. PLC CDAB float32 dispensed weight matches final committed batch
    last_rec = ledger.records[-1]
    assert abs(snapshot.plc_last_dispensed_grams - last_rec.measured_net_grams) <= 0.01, (
        f"PLC dispensed weight {snapshot.plc_last_dispensed_grams:.2f}g != "
        f"ledger {last_rec.measured_net_grams:.2f}g"
    )

    # 6. Mixer sequence matches final committed batch
    assert snapshot.mixer_last_seq == last_rec.batch_seq
    assert snapshot.mixer_running is True
