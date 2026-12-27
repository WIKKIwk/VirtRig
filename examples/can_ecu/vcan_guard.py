"""Preflight for the isolated battery example, shared with its live test."""

from pathlib import Path

SYSFS = Path("/sys")
ARPHRD_CAN = 280
IFF_UP = 1


def active_virtual_vcan0() -> bool:
    """Require kernel evidence of an UP virtual CAN device before opening vcan0."""
    interface = SYSFS / "class/net/vcan0"
    virtual = SYSFS / "devices/virtual/net/vcan0"
    try:
        return (
            interface.samefile(virtual)
            and int((interface / "type").read_text(encoding="ascii")) == ARPHRD_CAN
            and bool(int((interface / "flags").read_text(encoding="ascii"), 0) & IFF_UP)
        )
    except (OSError, ValueError):
        return False
