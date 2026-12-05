"""Independent automated packaging station controller (ZERO VirtRig imports).

Communicates over real TCP sockets with:
1. A Modbus TCP PLC (via ``pymodbus.client.AsyncModbusTcpClient``)
2. An MT-SICS industrial weighing scale (via standard TCP CRLF ASCII protocol)
3. A Generic TCP label printer (via standard TCP CRLF ASCII protocol)
"""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass

from pymodbus.client import AsyncModbusTcpClient


@dataclass(frozen=True, slots=True)
class PackageResult:
    """Outcome of processing one package at the weighing and labeling station."""

    package_id: str
    accepted: bool
    net_weight_g: float | None
    label_response: str | None
    reason: str


class PackagingStationController:
    """Production-style hardware controller with retry and reconnection logic."""

    def __init__(
        self,
        *,
        plc_addr: tuple[str, int],
        scale_addr: tuple[str, int],
        printer_addr: tuple[str, int],
        plc_unit_id: int = 1,
        max_package_weight_g: float = 1500.0,
        io_timeout: float = 0.8,
        retry_delay: float = 0.05,
    ) -> None:
        self.plc_addr = plc_addr
        self.scale_addr = scale_addr
        self.printer_addr = printer_addr
        self.plc_unit_id = plc_unit_id
        self.max_package_weight_g = max_package_weight_g
        self.io_timeout = io_timeout
        self.retry_delay = retry_delay

        self.plc_retries = 0
        self.scale_retries = 0
        self.printer_retries = 0

    async def _send_line_with_retry(
        self,
        addr: tuple[str, int],
        command: str,
        *,
        valid_prefixes: tuple[str, ...],
        retries: int,
        counter_attr: str,
    ) -> str:
        last_err: Exception | None = None
        for _ in range(retries + 1):
            writer: asyncio.StreamWriter | None = None
            try:
                reader, conn_writer = await asyncio.wait_for(
                    asyncio.open_connection(addr[0], addr[1]),
                    timeout=self.io_timeout,
                )
                writer = conn_writer
                conn_writer.write(f"{command}\r\n".encode("ascii"))
                await conn_writer.drain()
                raw = await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=self.io_timeout)
                line = raw[:-2].decode("ascii")
                if not line.startswith(valid_prefixes):
                    raise ValueError(f"Unexpected protocol reply: {line!r}")
                return line
            except (
                OSError,
                TimeoutError,
                asyncio.IncompleteReadError,
                ValueError,
                UnicodeDecodeError,
            ) as exc:
                last_err = exc
                setattr(self, counter_attr, getattr(self, counter_attr) + 1)
                await asyncio.sleep(self.retry_delay)
            finally:
                if writer is not None:
                    writer.close()
                    with contextlib.suppress(OSError):
                        await writer.wait_closed()
        raise RuntimeError(f"Command {command!r} to {addr} failed: {last_err}")

    async def _plc_operation_with_retry(
        self,
        *,
        conveyor_on: bool,
        reject_diverter: bool,
        weight_dg: int,
        accepted: bool,
        retries: int = 5,
    ) -> tuple[int, int]:
        last_err: Exception | None = None
        for _ in range(retries + 1):
            client = AsyncModbusTcpClient(
                host=self.plc_addr[0],
                port=self.plc_addr[1],
                timeout=self.io_timeout,
                retries=0,
            )
            try:
                connected = await client.connect()
                if not connected:
                    raise ConnectionError(f"Could not connect to PLC at {self.plc_addr}")

                r_coils = await client.write_coils(
                    0, [conveyor_on, reject_diverter], device_id=self.plc_unit_id
                )
                if r_coils.isError():
                    raise RuntimeError(f"PLC write_coils error: {r_coils}")

                r_counts = await client.read_holding_registers(
                    1, count=2, device_id=self.plc_unit_id
                )
                if r_counts.isError():
                    raise RuntimeError(f"PLC read_holding_registers error: {r_counts}")

                acc_count, rej_count = r_counts.registers[0], r_counts.registers[1]
                if accepted:
                    acc_count += 1
                else:
                    rej_count += 1

                r_write = await client.write_registers(
                    0, [weight_dg, acc_count, rej_count], device_id=self.plc_unit_id
                )
                if r_write.isError():
                    raise RuntimeError(f"PLC write_registers error: {r_write}")

                return acc_count, rej_count
            except Exception as exc:
                last_err = exc
                self.plc_retries += 1
                await asyncio.sleep(self.retry_delay)
            finally:
                client.close()

        raise RuntimeError(f"PLC update failed after retries: {last_err}")

    async def tare_scale(self) -> str:
        """Tare the empty weighing tray via MT-SICS ``T`` command."""
        return await self._send_line_with_retry(
            self.scale_addr,
            "T",
            valid_prefixes=("T S ",),
            retries=4,
            counter_attr="scale_retries",
        )

    async def process_package(self, package_id: str, *, retries: int = 5) -> PackageResult:
        """Weigh a package, update the Modbus PLC, and print a label if accepted."""
        # 1. Read stable weight from MT-SICS scale (retries through ET / unstable S I)
        reading = await self._send_line_with_retry(
            self.scale_addr,
            "S",
            valid_prefixes=("S S ", "S +", "S -"),
            retries=retries,
            counter_attr="scale_retries",
        )

        if reading in ("S +", "S -"):
            await self._plc_operation_with_retry(
                conveyor_on=True,
                reject_diverter=True,
                weight_dg=0,
                accepted=False,
                retries=retries,
            )
            return PackageResult(
                package_id=package_id,
                accepted=False,
                net_weight_g=None,
                label_response=None,
                reason="scale_overload" if reading == "S +" else "scale_underload",
            )

        # Parse official MT-SICS format: "S S <10-char weight> <unit>"
        net_weight = float(reading.split()[2])
        if net_weight > self.max_package_weight_g or net_weight <= 0.0:
            await self._plc_operation_with_retry(
                conveyor_on=True,
                reject_diverter=True,
                weight_dg=max(0, round(net_weight * 10)),
                accepted=False,
                retries=retries,
            )
            return PackageResult(
                package_id=package_id,
                accepted=False,
                net_weight_g=net_weight,
                label_response=None,
                reason="out_of_tolerance",
            )

        # 2. Record accepted package on Modbus TCP PLC
        await self._plc_operation_with_retry(
            conveyor_on=True,
            reject_diverter=False,
            weight_dg=round(net_weight * 10),
            accepted=True,
            retries=retries,
        )

        # 3. Print shipping label on Generic TCP label printer
        label_reply = await self._send_line_with_retry(
            self.printer_addr,
            f"PRINT {package_id}:{net_weight:.1f}g",
            valid_prefixes=("OK LABEL=",),
            retries=retries,
            counter_attr="printer_retries",
        )
        return PackageResult(
            package_id=package_id,
            accepted=True,
            net_weight_g=net_weight,
            label_response=label_reply,
            reason="accepted",
        )
