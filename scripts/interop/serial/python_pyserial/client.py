#!/usr/bin/env python3
"""Independent Python pyserial client (zero VirtRig imports).

Verifies:
- Standard serial.tools.list_ports.comports() discovery behavior (records Level 1 honesty)
- Bidirectional MT-SICS exchange, state changes (T/TAC), 3 close/reopen cycles,
  and concurrent isolation across two distinct serial device paths.
"""

from __future__ import annotations

import sys

import serial
from serial.tools import list_ports


def _exchange(port: serial.Serial, cmd: bytes) -> bytes:
    port.write(cmd)
    port.flush()
    line = port.readline()
    if not line:
        raise RuntimeError(f"Timeout waiting for response to {cmd!r}")
    return line


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print("Usage: client.py <port_a> <port_b>", file=sys.stderr)
        return 2

    port_a, port_b = argv[1], argv[2]

    discovered = [p.device for p in list_ports.comports()]
    auto_discovered = port_a in discovered or port_b in discovered

    # 3 disconnect/reconnect cycles + state changes on port_a
    for _ in range(3):
        with serial.Serial(port_a, baudrate=115200, timeout=2.0) as s:
            r1 = _exchange(s, b"S\r\n")
            assert b"123.45 g\r\n" in r1, f"Unexpected S reply: {r1!r}"

            rt = _exchange(s, b"T\r\n")
            assert b"T S" in rt, f"Unexpected T reply: {rt!r}"

            r_zero = _exchange(s, b"S\r\n")
            assert b"0.00 g\r\n" in r_zero, f"Unexpected tared S reply: {r_zero!r}"

            rtac = _exchange(s, b"TAC\r\n")
            assert rtac == b"TAC A\r\n", f"Unexpected TAC reply: {rtac!r}"

            r_restored = _exchange(s, b"S\r\n")
            assert b"123.45 g\r\n" in r_restored, f"Unexpected restored S reply: {r_restored!r}"

    # Concurrent isolation: both ports open simultaneously with independent weights
    with (
        serial.Serial(port_a, baudrate=115200, timeout=2.0) as sa,
        serial.Serial(port_b, baudrate=115200, timeout=2.0) as sb,
    ):
        assert b"123.45 g\r\n" in _exchange(sa, b"S\r\n")
        assert b"77.50 g\r\n" in _exchange(sb, b"S\r\n")

    print(
        f"PYTHON_PYSERIAL_OK version={serial.__version__} "
        f"enumerated_count={len(discovered)} pty_auto_discovered={auto_discovered}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
