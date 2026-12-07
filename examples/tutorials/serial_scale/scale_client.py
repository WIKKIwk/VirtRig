#!/usr/bin/env python3
"""Independent POSIX serial client for Tutorial 2 (zero VirtRig imports, stdlib only).

Connects to any POSIX serial device or VirtRig PTY path (e.g., /dev/pts/4 or /dev/ttys012),
configures raw termios mode, and exercises MT-SICS I0, S, T, and post-tare S commands.

Usage:
    python examples/tutorials/serial_scale/scale_client.py /dev/pts/4
"""

from __future__ import annotations

import os
import select
import sys
import termios
import tty


def send_command(fd: int, command: str, timeout: float = 2.0) -> str:
    os.write(fd, (command + "\r\n").encode("ascii"))
    buf = bytearray()
    while True:
        ready, _, _ = select.select([fd], [], [], timeout)
        if not ready:
            raise TimeoutError(f"Timed out waiting for response to {command!r}")
        chunk = os.read(fd, 256)
        if not chunk:
            raise EOFError(f"Serial device closed while waiting for {command!r}")
        buf.extend(chunk)
        if b"\r\n" in buf:
            line, _, _ = buf.partition(b"\r\n")
            return line.decode("ascii")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage: scale_client.py <pty_or_serial_device_path>", file=sys.stderr)
        return 2

    device_path = argv[1]
    fd = os.open(device_path, os.O_RDWR | os.O_NOCTTY)
    try:
        tty.setraw(fd, termios.TCSANOW)
        serial_id = send_command(fd, "I4")
        gross = send_command(fd, "S")
        tare = send_command(fd, "T")
        net = send_command(fd, "S")
        print(f"I4={serial_id}")
        print(f"GROSS={gross}")
        print(f"TARE={tare}")
        print(f"NET={net}")
        return 0
    finally:
        os.close(fd)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
