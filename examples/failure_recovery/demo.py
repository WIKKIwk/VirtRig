"""End-to-end demonstration of real TCP communication failures and client recovery.

Run with:
    uv run python examples/failure_recovery/demo.py
"""

from __future__ import annotations

import asyncio
import contextlib
from pathlib import Path

from virtrig.config import FaultRuleConfig
from virtrig.testing import SimulationHarness


class ResilientControllerClient:
    """Example independent TCP client with timeout, validation, and auto-reconnect."""

    def __init__(self, host: str, port: int, *, timeout: float = 0.5) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self.reconnect_count = 0

    async def connect(self) -> None:
        await self.close()
        self._reader, self._writer = await asyncio.wait_for(
            asyncio.open_connection(self.host, self.port),
            timeout=self.timeout,
        )

    async def close(self) -> None:
        if self._writer is not None:
            self._writer.close()
            with contextlib.suppress(OSError):
                await self._writer.wait_closed()
        self._reader = None
        self._writer = None

    async def send_command(self, command: str, *, retries: int = 3) -> str:
        last_error: Exception | None = None
        for attempt in range(1, retries + 1):
            try:
                if self._writer is None or self._reader is None or self._writer.is_closing():
                    await self.connect()
                assert self._reader is not None and self._writer is not None

                self._writer.write(f"{command}\r\n".encode())
                await self._writer.drain()
                raw = await asyncio.wait_for(self._reader.readline(), timeout=self.timeout)
                if not raw:
                    raise ConnectionError("Peer closed TCP connection unexpectedly")
                line = raw.decode("utf-8", errors="strict").rstrip("\r\n")
                if not line.startswith(("PONG", "TEMP=", "ACK ", "BYE", "ERR ")):
                    raise ValueError(f"Malformed device response: {line!r}")
                return line
            except (OSError, TimeoutError, ConnectionError, ValueError, UnicodeDecodeError) as exc:
                last_error = exc
                print(f"  [client attempt {attempt}/{retries}] failed: {exc}")
                await self.close()
                self.reconnect_count += 1
                await asyncio.sleep(0.05)

        raise RuntimeError(f"Command {command!r} failed after {retries} attempts: {last_error}")


async def run_demo() -> None:
    profile = Path(__file__).with_name("profile.yaml")
    async with SimulationHarness(profile, ephemeral_ports=True) as harness:
        host, port = harness.get_address("temp-controller")
        print(f"Virtual device 'temp-controller' listening on {host}:{port}\n")

        client = ResilientControllerClient(host, port)
        try:
            # 1. Healthy stateful operation
            print("1) Healthy operation:")
            print("   READ? ->", await client.send_command("READ?"))
            print("   SET TEMP 25.0 ->", await client.send_command("SET TEMP 25.0"))
            print("   READ? ->", await client.send_command("READ?"))

            # 2. Delayed response
            print("\n2) Injecting 120ms response delay:")
            await harness.inject_fault(
                FaultRuleConfig(
                    id="latency-spike",
                    device_id="temp-controller",
                    kind="delay",
                    delay_ms=120,
                    max_triggers=1,
                )
            )
            print("   READ? ->", await client.send_command("READ?"))

            # 3. Malformed payload followed by retry recovery
            print("\n3) Injecting one-shot malformed payload:")
            await harness.inject_fault(
                FaultRuleConfig(
                    id="corrupt-once",
                    device_id="temp-controller",
                    kind="malformed_payload",
                    malformed_mode="replace",
                    malformed_payload="GARBAGE###\r\n",
                    max_triggers=1,
                )
            )
            print("   READ? (auto-retry) ->", await client.send_command("READ?"))

            # 4. Unexpected TCP disconnect followed by automatic reconnect
            print("\n4) Injecting unexpected TCP disconnect:")
            await harness.inject_fault(
                FaultRuleConfig(
                    id="abrupt-drop",
                    device_id="temp-controller",
                    kind="disconnect",
                    disconnect_phase="before_response",
                    max_triggers=1,
                )
            )
            print("   READ? (auto-reconnect) ->", await client.send_command("READ?"))

            # 5. Temporary unavailability & scheduled recovery
            print("\n5) Simulating 120ms temporary outage and recovery:")
            await harness.set_available("temp-controller", False)

            async def _recover_later() -> None:
                await asyncio.sleep(0.12)
                harness.set_state("temp-controller", {"status": "RECOVERED"})
                await harness.set_available("temp-controller", True)
                print("   [simulator] device back online (status=RECOVERED)")

            recover_task = asyncio.create_task(_recover_later())
            response = await client.send_command("READ?", retries=5)
            await recover_task
            print("   READ? (after outage) ->", response)

            # 6. Summary from VirtRig EventBus
            fault_events = harness.events(kind="fault.triggered")
            rejected_events = harness.events(kind="connection.rejected")
            print(
                f"\nDemo succeeded! client_reconnects={client.reconnect_count}, "
                f"faults_triggered={len(fault_events)}, "
                f"rejected_connections={len(rejected_events)}"
            )
        finally:
            await client.close()


if __name__ == "__main__":
    asyncio.run(run_demo())
