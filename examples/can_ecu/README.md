# Read a synthetic battery over SocketCAN

The client asks for battery status three times. A fresh instance answers the
first poll, drops the second reply and answers the third. The client checks the
decoded signals on both successful polls. All signals are invented for this
example. The static values do not model battery physics, ISO-TP or UDS.

## Run

From the checkout root, validate the profile on any supported host.

```sh
uv run virtrig validate examples/can_ecu/battery.yaml
```

The live example needs little-endian Linux with an isolated, active `vcan0`.
Follow the [virtual CAN setup](../../docs/hardware/CAN.md) first if needed.
Check the interface with `ip -details link show vcan0`. Use a virtual interface
only. The example client and live test check that the interface resolves to
the virtual device in sysfs, has CAN type and is up. A name alone is insufficient.
Keep the interface isolated and unchanged during the run. No other application
should poll the battery during this test.

In one terminal, start a fresh profile for each run.

```sh
uv run virtrig run examples/can_ecu/battery.yaml
```

In a second terminal, run the independent client. The optional client packages
stay outside the core dependency list.

```sh
uv run --with cantools --with python-can python examples/can_ecu/client.py
```

Expect 51.2 V, −4.5 A and 78% on polls 1 and 3, with a one-second timeout on
poll 2. The fault fires once, on the second request seen by this device. If
you run the client again, stop and restart the profile first.

To run the automated check, stop the manual instance first. The test owns its
own engine. The live case skips without Linux, an active virtual `vcan0` or
the optional packages. A separate loopback test exercises the same rules and
fault without a CAN interface.

```sh
uv run --with cantools --with python-can pytest -v tests/test_can_ecu_example.py
```

## Frame layout

| Standard ID | DBC message | Payload (hex) | Meaning |
| --- | --- | --- | --- |
| 0x200 | ReadBattery | 01 | ReadStatus = 1 |
| 0x201 | BatteryStatus | 00 02 D3 FF 4E | Voltage, signed current, state of charge |

The DBC describes the payload. The profile matches all 16 bytes of the Linux
classical CAN frame, including padding. Its two request rules accept both a
zero and a copy of the DLC in header byte 7. The two current bytes form the
signed little-endian value −45, scaled by 0.1 A.

The independent client uses [cantools](https://github.com/cantools/cantools)
(MIT) and [python-can](https://github.com/hardbyte/python-can) (LGPL-3.0).
