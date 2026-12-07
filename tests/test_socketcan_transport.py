"""Unit and real Linux SocketCAN tests for SocketCanTransport and frame codecs."""

from __future__ import annotations

import asyncio
import socket
import sys
from pathlib import Path

import pytest

from virtrig import DeviceConfig, EngineConfig, FramingConfig, SimulationHarness, TransportConfig
from virtrig.protocols.base import ProtocolAdapter, ProtocolResponse
from virtrig.registry import ComponentRegistry
from virtrig.state import DeviceStateStore
from virtrig.transport.base import ClientConnection, ConnectionContext
from virtrig.transport.socketcan import (
    ARPHRD_CAN,
    CAN_MTU,
    CANFD_MTU,
    CanFrame,
    SocketCanTransport,
    decode_can_frame,
    discover_socketcan_interfaces,
    encode_can_frame,
    pack_can_filters,
)


def test_encode_and_decode_classical_can_frames() -> None:
    """Classical CAN 2.0 standard, extended, and RTR frames round-trip cleanly."""
    std = CanFrame(arbitration_id=0x123, data=b"\xde\xad\xbe\xef")
    raw_std = encode_can_frame(std)
    assert len(raw_std) == CAN_MTU
    assert decode_can_frame(raw_std) == std

    ext = CanFrame(
        arbitration_id=0x18FEF100, data=b"\x01\x02\x03\x04\x05\x06\x07\x08", is_extended=True
    )
    raw_ext = encode_can_frame(ext)
    assert len(raw_ext) == CAN_MTU
    assert decode_can_frame(raw_ext) == ext

    rtr = CanFrame(arbitration_id=0x200, data=b"", is_remote=True)
    raw_rtr = encode_can_frame(rtr)
    assert decode_can_frame(raw_rtr) == rtr


def test_encode_and_decode_can_fd_frames_and_validation() -> None:
    """CAN FD 64-byte frames with BRS/ESI flags round-trip; invalid DLCs and IDs are rejected."""
    payload = bytes(range(64))
    fd = CanFrame(
        arbitration_id=0x456,
        data=payload,
        is_fd=True,
        bitrate_switch=True,
        error_state_indicator=True,
    )
    raw_fd = encode_can_frame(fd)
    assert len(raw_fd) == CANFD_MTU
    assert decode_can_frame(raw_fd) == fd

    with pytest.raises(ValueError, match="must be one of"):
        encode_can_frame(CanFrame(arbitration_id=0x100, data=b"\x00" * 9, is_fd=True))

    with pytest.raises(ValueError, match="out of 11-bit standard range"):
        encode_can_frame(CanFrame(arbitration_id=0x800, data=b"\x01"))

    with pytest.raises(ValueError, match="do not support RTR"):
        encode_can_frame(CanFrame(arbitration_id=0x100, data=b"", is_fd=True, is_remote=True))

    with pytest.raises(ValueError, match="Unexpected SocketCAN frame length"):
        decode_can_frame(b"\x00" * 10)


def test_pack_can_filters_validation() -> None:
    packed = pack_can_filters([{"can_id": 0x123, "can_mask": 0x7FF}])
    assert len(packed) == 8

    with pytest.raises(ValueError, match="must not be empty"):
        pack_can_filters([])
    with pytest.raises(ValueError, match="can_id"):
        pack_can_filters([{"can_id": 0x123}])


def test_discover_socketcan_interfaces_distinguishes_virtual_physical_and_state(
    tmp_path: Path,
) -> None:
    """Read-only sysfs discovery filters ARPHRD_CAN=280, virtual vs physical, UP/DOWN, and MTU."""
    sys_net = tmp_path / "net"
    sys_virt = tmp_path / "virtual_net"

    # Non-CAN eth0 (type 1)
    eth0 = sys_net / "eth0"
    eth0.mkdir(parents=True)
    (eth0 / "type").write_text("1\n", encoding="utf-8")
    (eth0 / "flags").write_text("0x1003\n", encoding="utf-8")
    (eth0 / "mtu").write_text("1500\n", encoding="utf-8")

    # Virtual UP vcan0 (CAN FD mtu 72)
    vcan0 = sys_net / "vcan0"
    vcan0.mkdir(parents=True)
    (vcan0 / "type").write_text(f"{ARPHRD_CAN}\n", encoding="utf-8")
    (vcan0 / "flags").write_text("0xc1\n", encoding="utf-8")
    (vcan0 / "mtu").write_text("72\n", encoding="utf-8")
    (vcan0 / "operstate").write_text("unknown\n", encoding="utf-8")
    (sys_virt / "vcan0").mkdir(parents=True)

    # Physical DOWN can0 (mtu 16)
    can0 = sys_net / "can0"
    can0.mkdir(parents=True)
    (can0 / "type").write_text(f"{ARPHRD_CAN}\n", encoding="utf-8")
    (can0 / "flags").write_text("0x80\n", encoding="utf-8")
    (can0 / "mtu").write_text("16\n", encoding="utf-8")
    (can0 / "operstate").write_text("down\n", encoding="utf-8")

    found = discover_socketcan_interfaces(sys_net_root=sys_net, sys_virtual_root=sys_virt)
    assert [i.name for i in found] == ["can0", "vcan0"]
    by_name = {i.name: i for i in found}
    assert by_name["vcan0"].is_virtual is True
    assert by_name["vcan0"].is_up is True
    assert by_name["vcan0"].supports_can_fd is True

    assert by_name["can0"].is_virtual is False
    assert by_name["can0"].is_up is False
    assert by_name["can0"].supports_can_fd is False


async def test_socketcan_transport_validation_and_platform_guardrails() -> None:
    """Missing interface raises ValueError; non-Linux raises clear RuntimeError."""
    with pytest.raises(ValueError, match="interface"):
        SocketCanTransport(device_id="ecu", interface="")

    transport = SocketCanTransport(device_id="ecu", interface="vcan0")

    async def _noop(_conn: ClientConnection) -> None:
        return None

    if sys.platform != "linux":
        with pytest.raises(RuntimeError, match="requires Linux with kernel SocketCAN"):
            await transport.start(_noop)


class _CanEchoAdapter(ProtocolAdapter):
    """Minimal test-only CAN adapter responding to ID 0x100 with ID 0x101 + reversed payload."""

    protocol_name = "can_echo_test"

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
            reply = CanFrame(
                arbitration_id=0x101,
                data=decoded.data[::-1],
                is_fd=decoded.is_fd,
            )
            return ProtocolResponse(payload=encode_can_frame(reply))
        return ProtocolResponse(payload=b"")


@pytest.mark.skipif(sys.platform != "linux", reason="Linux SocketCAN only")
async def test_socketcan_live_vcan0_roundtrip_if_available() -> None:
    """End-to-end SocketCAN test on real Linux vcan0 when pre-provisioned by host or CI."""
    vcan_ifaces = [i for i in discover_socketcan_interfaces() if i.is_virtual and i.is_up]
    if not vcan_ifaces:
        pytest.skip("No UP virtual CAN interface (vcan0) provisioned on this Linux host")

    iface = vcan_ifaces[0].name
    registry = ComponentRegistry.with_defaults(load_entry_points=False)
    registry.register_protocol("can_echo_test", lambda _opts: _CanEchoAdapter())

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id="ecu-1",
                protocol="can_echo_test",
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

    async with SimulationHarness(cfg, registry=registry) as harness:
        addr, _ = harness.get_address("ecu-1")
        assert addr == f"socketcan://{iface}"

        af_can: int = getattr(socket, "AF_CAN", 29)
        can_raw: int = getattr(socket, "CAN_RAW", 1)
        with socket.socket(af_can, socket.SOCK_RAW, can_raw) as client:
            client.settimeout(2.0)
            client.bind((iface,))
            req = encode_can_frame(CanFrame(arbitration_id=0x100, data=b"\x11\x22\x33\x44"))
            client.send(req)
            raw_reply = await asyncio.to_thread(client.recv, CAN_MTU)
            reply = decode_can_frame(raw_reply)
            assert reply.arbitration_id == 0x101
            assert reply.data == b"\x44\x33\x22\x11"
