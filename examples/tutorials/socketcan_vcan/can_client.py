#!/usr/bin/env python3
"""Independent Linux SocketCAN client for Tutorial 3 (zero VirtRig imports, stdlib only).

Sends Classical CAN frame 0x120#01020304 over the specified SocketCAN interface (default: vcan0)
and verifies the virtual ECU reply 0x121#0A0B0C0D.

Usage:
    python examples/tutorials/socketcan_vcan/can_client.py vcan0
"""

from __future__ import annotations

import socket
import struct
import sys

CAN_FRAME_FMT = "=IB3x8s"


def main(argv: list[str]) -> int:
    if sys.platform != "linux" or not hasattr(socket, "AF_CAN"):
        print("ERROR: SocketCAN (AF_CAN) is only supported on Linux.", file=sys.stderr)
        return 2

    iface = argv[1] if len(argv) > 1 else "vcan0"
    sock = socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
    sock.settimeout(2.0)
    try:
        sock.bind((iface,))
        req = struct.pack(CAN_FRAME_FMT, 0x120, 4, b"\x01\x02\x03\x04")
        sock.send(req)

        while True:
            raw = sock.recv(16)
            can_id, dlc, data = struct.unpack(CAN_FRAME_FMT, raw)
            if can_id == 0x121:
                payload = data[:dlc]
                print(f"RX_CAN_ID=0x{can_id:03X} DLC={dlc} DATA={payload.hex().upper()}")
                if payload != b"\x0a\x0b\x0c\x0d":
                    print("ERROR: Unexpected CAN reply payload", file=sys.stderr)
                    return 3
                return 0
    except TimeoutError:
        print(f"ERROR: Timed out waiting for CAN response 0x121 on {iface}", file=sys.stderr)
        return 1
    finally:
        sock.close()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
