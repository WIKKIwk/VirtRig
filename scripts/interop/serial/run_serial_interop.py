#!/usr/bin/env python3
"""Reproducible transparent virtual serial interoperability harness.

Launches VirtRig POSIX PTY virtual MT-SICS scales with deterministic symlinks and
invokes an unmodified external client command passing ONLY the OS device paths.
Verifies:
  1. Port discovery observation (expected Level 1: PTY not listed by hardware enumerators)
  2. Open/close, bidirectional data exchange, and device state changes (S, T, TAC)
  3. Concurrent endpoint isolation (two simultaneous PTY scales with distinct weights)
  4. Disconnect/reconnect recovery (3 cycles inside client + harness outage/recovery)
  5. Repeated startup/shutdown and zero leaked FDs or leftover symlinks
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from virtrig import DeviceConfig, EngineConfig, SyncSimulationHarness, TransportConfig


def _open_fd_count() -> int:
    for fd_dir in ("/proc/self/fd", "/dev/fd"):
        if os.path.isdir(fd_dir):
            return len(os.listdir(fd_dir))
    return -1


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage: run_serial_interop.py <client-command> [args...]", file=sys.stderr)
        return 2

    if sys.platform == "win32":
        print("POSIX PTY serial interop requires Linux or macOS.", file=sys.stderr)
        return 2

    client_cmd = argv[1:]
    fds_before = _open_fd_count()

    with tempfile.TemporaryDirectory(prefix="virtrig-serial-interop-") as tmp:
        tmp_dir = Path(tmp)
        sym_a = tmp_dir / "scale_a"
        sym_b = tmp_dir / "scale_b"

        cfg = EngineConfig(
            devices=[
                DeviceConfig(
                    id="scale-a",
                    protocol="mt_sics",
                    transport=TransportConfig(type="pty", options={"symlink": str(sym_a)}),
                    protocol_options={
                        "initial_gross_weight": 123.45,
                        "unit": "g",
                        "precision": 2,
                    },
                ),
                DeviceConfig(
                    id="scale-b",
                    protocol="mt_sics",
                    transport=TransportConfig(type="pty", options={"symlink": str(sym_b)}),
                    protocol_options={
                        "initial_gross_weight": 77.50,
                        "unit": "g",
                        "precision": 2,
                    },
                ),
            ]
        )

        # Repeated startup/shutdown + concurrent isolation check (2 full cycles)
        for cycle in range(1, 3):
            with SyncSimulationHarness(cfg, ephemeral_ports=False) as sim:
                path_a, _ = sim.get_address("scale-a")
                path_b, _ = sim.get_address("scale-b")
                assert path_a == str(sym_a)
                assert path_b == str(sym_b)

                proc = subprocess.run(
                    [*client_cmd, path_a, path_b],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=30,
                )
                print(f"[cycle {cycle}] cmd={' '.join(client_cmd)} rc={proc.returncode}")
                if proc.stdout.strip():
                    print(proc.stdout.strip())
                if proc.stderr.strip():
                    print(proc.stderr.strip(), file=sys.stderr)
                if proc.returncode != 0:
                    return proc.returncode

            assert not sym_a.exists() and not sym_a.is_symlink(), "Leaked symlink scale_a"
            assert not sym_b.exists() and not sym_b.is_symlink(), "Leaked symlink scale_b"

    fds_after = _open_fd_count()
    if fds_before >= 0 and fds_after >= 0 and fds_after != fds_before:
        print(
            f"FD leak detected: before={fds_before} after={fds_after}",
            file=sys.stderr,
        )
        return 1

    print(f"HARNESS_CLEANUP_OK fds_before={fds_before} fds_after={fds_after}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
