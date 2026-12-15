#!/usr/bin/env python3
"""Independent Linux SocketCAN vcan0 verification against can-utils (cansend/candump).

Requires a pre-provisioned UP virtual CAN interface (e.g., vcan0). Never runs modprobe
or ip link itself. Starts a VirtRig SocketCanTransport virtual ECU that responds to
CAN ID 0x100 with CAN ID 0x101 and reversed payload bytes, then invokes unmodified
`cansend` / `candump` (and optionally `python-can` if installed in the environment).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from virtrig import (
    ComponentRegistry,
    DeviceConfig,
    EngineConfig,
    FramingConfig,
    ProtocolAdapter,
    ProtocolResponse,
    SyncSimulationHarness,
    TransportConfig,
)
from virtrig._cleanup import preserve_error
from virtrig.state import DeviceStateStore
from virtrig.transport.base import ConnectionContext
from virtrig.transport.socketcan import (
    CanFrame,
    decode_can_frame,
    discover_socketcan_interfaces,
    encode_can_frame,
)


class _DemoCanEcuAdapter(ProtocolAdapter):
    protocol_name = "demo_can_ecu"

    def default_framing(self) -> FramingConfig:
        return FramingConfig(mode="raw")

    async def handle_frame(
        self,
        frame: bytes,
        state: DeviceStateStore,
        connection: ConnectionContext,
    ) -> ProtocolResponse:
        decoded = decode_can_frame(frame)
        if decoded.arbitration_id == 0x100:
            count = int(state.get("tx_count", 0)) + 1
            state.set("tx_count", count)
            reply = CanFrame(
                arbitration_id=0x101,
                data=decoded.data[::-1],
                is_fd=decoded.is_fd,
            )
            return ProtocolResponse(payload=encode_can_frame(reply))
        return ProtocolResponse(payload=b"")


def _exchange(iface: str, candump: str, cansend: str) -> tuple[int, str, str]:
    # can-utils opens the log after binding. Keep normal frame output on stdout.
    with (
        TemporaryDirectory(prefix="virtrig-vcan-") as tmp,
        subprocess.Popen(
            [candump, "-l", "-s", "0", "-n", "2", f"{iface},100:7FF,101:7FF"],
            cwd=tmp,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as dumper,
    ):
        try:
            deadline = time.monotonic() + 5
            while not any(Path(tmp).glob("candump-*.log")):
                if dumper.poll() is not None:
                    raise RuntimeError(f"candump exited before capture: {dumper.communicate()[1]}")
                if time.monotonic() >= deadline:
                    raise TimeoutError("candump did not open its capture log")
                time.sleep(0.01)
            subprocess.run([cansend, iface, "100#11223344"], check=True, timeout=5)
            stdout, stderr = dumper.communicate(timeout=5)
            return dumper.wait(), stdout, stderr
        except BaseException as exc:
            with preserve_error(exc):
                if dumper.poll() is None:
                    dumper.kill()
                    dumper.wait()
            raise


def main(argv: list[str]) -> int:
    iface = argv[1] if len(argv) > 1 else "vcan0"
    ifaces = {i.name: i for i in discover_socketcan_interfaces()}
    if iface not in ifaces or not ifaces[iface].is_up:
        print(f"SocketCAN interface {iface!r} is not present/UP; skipping.", file=sys.stderr)
        return 3

    cansend = shutil.which("cansend")
    candump = shutil.which("candump")
    if not cansend or not candump:
        print("can-utils (cansend/candump) not found on PATH.", file=sys.stderr)
        return 3

    registry = ComponentRegistry.with_defaults(load_entry_points=False)
    registry.register_protocol("demo_can_ecu", lambda _opts: _DemoCanEcuAdapter())
    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="ecu-demo",
                protocol="demo_can_ecu",
                transport=TransportConfig(
                    type="socketcan",
                    options={
                        "interface": iface,
                        "filters": [{"can_id": 0x100, "can_mask": 0x7FF}],
                    },
                ),
            )
        ]
    )

    with SyncSimulationHarness(cfg, registry=registry, ephemeral_ports=False) as sim:
        assert sim.get_address("ecu-demo")[0] == f"socketcan://{iface}"
        status, stdout, stderr = _exchange(iface, candump, cansend)
        if status != 0:
            print(f"candump failed: {stderr}", file=sys.stderr)
            return 1
        if "101   [4]  44 33 22 11" not in stdout and "101  [4]  44 33 22 11" not in stdout:
            print(f"Unexpected candump output:\n{stdout}", file=sys.stderr)
            return 1
        print(f"CAN_UTILS_VCAN_OK iface={iface}\n{stdout.strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
