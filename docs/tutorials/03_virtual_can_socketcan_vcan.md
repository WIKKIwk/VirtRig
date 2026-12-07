# Tutorial 3: Running Virtual CAN Integration Tests with Linux SocketCAN and `vcan`

**Verified Environments:**
- Config validation (`virtrig validate`): Verified on macOS (`arm64`), Linux, and Windows.
- Live `vcan0` execution (`AF_CAN` round-trip + `drop_response` fault reproduction): Verified on Linux (`ubuntu-latest` GitHub Actions CI with kernel module `vcan` provisioned) via [`tests/test_tutorials.py`](../../tests/test_tutorials.py) in `.github/workflows/interop.yml`. *(Cannot run live on macOS or Windows because `AF_CAN` / `vcan` is a Linux kernel networking subsystem.)*

**Runnable Files:** [`examples/tutorials/socketcan_vcan/vcan_profile.yaml`](../../examples/tutorials/socketcan_vcan/vcan_profile.yaml), [`examples/tutorials/socketcan_vcan/can_client.py`](../../examples/tutorials/socketcan_vcan/can_client.py).

---

## 1. Problem Statement

Automotive, robotics, and off-highway software communicating over **Linux SocketCAN (`AF_CAN`)** needs realistic bus-level integration tests in CI without physical USB-CAN dongles or bench ECUs. Developers want to:
- Attach an unprivileged virtual ECU to a Linux virtual CAN interface (`vcan0`).
- Talk to it from unmodified `AF_CAN` clients, `can-utils` (`cansend` / `candump`), or `python-can`.
- Reproduce silent frame drops (`drop_response`), latency (`delay`), or corrupted payloads (`malformed_payload`) deterministically.

---

## 2. Installation & Host `vcan0` Setup (Linux)

### 2.1 Install VirtRig (from `main` or next release containing `SocketCanTransport`)

> **Version note:** `SocketCanTransport` (`transport.type: socketcan`) was implemented on `main` in Milestone 10 (after `v0.5.0`). Install from a checkout of `main` until the next PyPI release:

```bash
git clone https://github.com/WIKKIwk/VirtRig.git
cd VirtRig
uv sync --dev
```

### 2.2 Provision a Virtual CAN Interface (`vcan0`)

VirtRig follows strict least-privilege rules and **never runs `modprobe` or `ip link`** itself. Provision `vcan0` once on your Linux host or GitHub Actions `ubuntu-latest` step:

```bash
sudo modprobe vcan
sudo ip link add dev vcan0 type vcan
sudo ip link set up vcan0
ip -details link show vcan0
```

Confirm VirtRig detects `vcan0` cleanly:

```bash
uv run virtrig hardware doctor
```

---

## 3. Minimal Configuration

Save [`examples/tutorials/socketcan_vcan/vcan_profile.yaml`](../../examples/tutorials/socketcan_vcan/vcan_profile.yaml). Each Linux Classical CAN frame (`struct can_frame`) is `16` bytes (`<IB3x8s` on little-endian Linux x86_64/arm64):

- Request: CAN ID `0x120`, DLC `4`, payload `01 02 03 04` → `20010000040000000102030400000000`
- Reply: CAN ID `0x121`, DLC `4`, payload `0A 0B 0C 0D` → `21010000040000000a0b0c0d00000000`

```yaml
seed: 42
devices:
  - id: can-sensor-ecu
    protocol: generic_tcp
    transport:
      type: socketcan
      options:
        interface: vcan0
        filters:
          - can_id: 0x120
            can_mask: 0x7FF
    framing:
      mode: raw
    protocol_options:
      rules:
        - match_hex: "20010000040000000102030400000000"
          response_hex: "21010000040000000a0b0c0d00000000"
```

Validate and start the virtual CAN ECU (completely unprivileged) in Terminal 1:

```bash
uv run virtrig validate examples/tutorials/socketcan_vcan/vcan_profile.yaml
uv run virtrig run examples/tutorials/socketcan_vcan/vcan_profile.yaml
```

---

## 4. Independent Client Example (Zero VirtRig Imports)

Run [`examples/tutorials/socketcan_vcan/can_client.py`](../../examples/tutorials/socketcan_vcan/can_client.py) in Terminal 2 (uses only Python stdlib `socket.AF_CAN` + `struct`):

```bash
python3 examples/tutorials/socketcan_vcan/can_client.py vcan0
```

You can also verify with `can-utils` directly:

```bash
# Terminal 2: watch replies
candump vcan0,120:7FF,121:7FF
# Terminal 3: send request frame
cansend vcan0 120#01020304
```

---

## 5. Failure Reproduction (Dropped CAN Frame Timeout & Recovery)

Inject a one-shot `drop_response` fault inside `pytest` to verify your CAN client's timeout and retry behavior on `vcan0`:

```python
import subprocess, sys
from virtrig import FaultRuleConfig, SyncSimulationHarness


def test_vcan_drop_and_recovery():
    with SyncSimulationHarness(
        "examples/tutorials/socketcan_vcan/vcan_profile.yaml",
        ephemeral_ports=False,
    ) as sim:
        sim.inject_fault(
            FaultRuleConfig(
                id="drop-can",
                device_id="can-sensor-ecu",
                kind="drop_response",
                max_triggers=1,
            )
        )
        # First call times out (exit code 1) because the virtual ECU drops the reply
        failed = subprocess.run(
            [sys.executable, "examples/tutorials/socketcan_vcan/can_client.py", "vcan0"],
            capture_output=True,
            text=True,
        )
        assert failed.returncode == 1

        # Second call succeeds after the one-shot fault expires
        ok = subprocess.run(
            [sys.executable, "examples/tutorials/socketcan_vcan/can_client.py", "vcan0"],
            check=True,
            capture_output=True,
            text=True,
        )
        assert "RX_CAN_ID=0x121 DLC=4 DATA=0A0B0C0D" in ok.stdout
```

Run the verified tutorial suite on a Linux host with `vcan0`:

```bash
uv run pytest tests/test_tutorials.py -k test_tutorial_3 -v
```

---

## 6. Expected Results

Happy path (`can_client.py vcan0`):

```text
RX_CAN_ID=0x121 DLC=4 DATA=0A0B0C0D
```

During one-shot `drop_response` fault injection:
- Attempt 1 exits with code `1` and stderr `ERROR: Timed out waiting for CAN response 0x121 on vcan0`.
- Attempt 2 immediately succeeds with `RX_CAN_ID=0x121 DLC=4 DATA=0A0B0C0D`.

---

## 7. Troubleshooting

- **`modprobe: FATAL: Module vcan not found` on cloud Linux VMs / Ubuntu Azure kernels:** Install the extra kernel modules package matching your kernel (`sudo apt-get install -y "linux-modules-extra-$(uname -r)"`) and retry `sudo modprobe vcan`.
- **`PermissionError` or refusal on physical `can0`:** By safety design, `SocketCanTransport` refuses non-virtual interfaces (like `can0`) unless `allow_physical: true` is explicitly set, preventing accidental frame injection onto physical vehicles or machinery.
- **Big-endian hosts:** The hex rule above encodes little-endian `struct can_frame` (`x86_64`/`arm64`). For portable Python ECU logic, use `encode_can_frame` / `decode_can_frame` from `virtrig.transport.socketcan` (see `scripts/interop/socketcan/verify_vcan.py`).

---

## 8. Known Limitations

- **Linux only:** `AF_CAN` and `vcan` do not exist natively on macOS or Windows.
- **No electrical CAN bus physics:** `vcan0` does not emulate differential CAN-H/CAN-L transceivers, bit-timing propagation delays, bus-off error counters, or hardware arbitration collisions.
- **CAN FD 64-byte live tests & DBC tooling:** `SocketCanTransport` supports `can_fd: true` (`72`-byte `struct canfd_frame`), and live CAN FD / `cantools` DBC examples are tracked as open community tasks (`docs/issues/12` and `docs/issues/13`).
