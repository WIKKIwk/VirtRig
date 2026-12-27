"""Independent DBC client for a fresh battery.yaml instance on an isolated vcan0."""

from pathlib import Path

import can
import cantools

if __package__:
    from .vcan_guard import active_virtual_vcan0
else:
    from vcan_guard import active_virtual_vcan0


def verify(bus: can.BusABC) -> None:
    db = cantools.database.load_file(Path(__file__).with_name("battery.dbc"))
    request = db.get_message_by_name("ReadBattery")
    status = db.get_message_by_name("BatteryStatus")
    frame = can.Message(
        arbitration_id=request.frame_id,
        is_extended_id=False,
        data=request.encode({"ReadStatus": 1}),
    )
    for poll in (1, 2, 3):
        bus.send(frame, timeout=1.0)
        reply = bus.recv(timeout=1.0)
        if poll == 2:
            if reply is not None:
                raise RuntimeError("Poll 2 should have timed out. Restart the profile and retry.")
            print("Poll 2: expected timeout")
            continue
        if reply is None:
            raise TimeoutError(f"Poll {poll}: missing BatteryStatus")
        if reply.arbitration_id != status.frame_id or len(reply.data) != status.length:
            raise ValueError(f"Poll {poll}: unexpected frame {reply}")
        values = status.decode(reply.data)
        if values != {"Voltage": 51.2, "Current": -4.5, "StateOfCharge": 78}:
            raise ValueError(f"Poll {poll}: unexpected signals {values}")
        print(f"Poll {poll}: {values}")


if __name__ == "__main__":
    if not active_virtual_vcan0():
        raise SystemExit("Cannot verify vcan0 as an active virtual CAN interface in sysfs")
    with can.Bus(
        interface="socketcan",
        channel="vcan0",
        can_filters=[{"can_id": 0x201, "can_mask": 0x7FF, "extended": False}],
        ignore_config=True,
    ) as client:
        verify(client)
