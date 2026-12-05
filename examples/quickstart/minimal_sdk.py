"""Minimal VirtRig Python SDK quickstart (zero external clients required).

Run with:
    uv run python examples/quickstart/minimal_sdk.py
"""

from __future__ import annotations

import socket
from pathlib import Path

from virtrig.config import FaultRuleConfig
from virtrig.testing import SyncSimulationHarness


def main() -> None:
    profile = Path(__file__).resolve().parents[1] / "profiles" / "generic_tcp.yaml"

    with SyncSimulationHarness(profile, ephemeral_ports=True) as sim:
        host, port = sim.get_address("temp-sensor")
        print(f"Started virtual device on {host}:{port}")

        # 1. Normal TCP request/response
        with socket.create_connection((host, port), timeout=2.0) as sock:
            sock.sendall(b"READ?\r\n")
            print("Normal reply:", sock.recv(128).decode().strip())

        # 2. Inject true OS-level connection refusal
        sim.inject_fault(
            FaultRuleConfig(id="outage", device_id="temp-sensor", kind="connection_refused")
        )
        try:
            socket.create_connection((host, port), timeout=1.0)
        except ConnectionRefusedError:
            print("Observed real OS ConnectionRefusedError during outage")

        # 3. Recover and verify on the same port
        sim.remove_fault("outage")
        with socket.create_connection((host, port), timeout=2.0) as sock:
            sock.sendall(b"READ?\r\n")
            print("Recovered reply:", sock.recv(128).decode().strip())


if __name__ == "__main__":
    main()
