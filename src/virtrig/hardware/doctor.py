"""Read-only host virtual hardware capability detection and diagnostics.

Strictly adheres to VirtRig's least-privilege security policy:
- Never elevates privileges, loads kernel modules, or modifies host networking/files.
- Never downloads or executes third-party binaries.
- Performs only read-only OS/filesystem/PATH checks to explain what is ready,
  missing prerequisites, or unsupported on the current operating system.
"""

from __future__ import annotations

import os
import platform
import shutil
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from virtrig.hardware.catalog import HardwareCategory, PlatformName

ProviderStatus = Literal["ready", "missing_prerequisite", "unsupported"]


class ProviderDiagnostic(BaseModel):
    """Read-only diagnostic status for one built-in or external virtual hardware provider."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    category: HardwareCategory
    built_in: bool
    status: ProviderStatus
    privileges: str
    summary: str
    details: str
    setup_hint: str | None = None


class HostHardwareReport(BaseModel):
    """Aggregated read-only capability report for the current host machine."""

    model_config = ConfigDict(extra="forbid")

    platform: PlatformName
    os_release: str
    python_version: str
    providers: list[ProviderDiagnostic]


def current_platform_name(sys_platform: str | None = None) -> PlatformName:
    """Normalize ``sys.platform`` to ``'linux'``, ``'macos'``, or ``'windows'``."""
    plat = sys_platform if sys_platform is not None else sys.platform
    if plat == "darwin":
        return "macos"
    if plat == "win32":
        return "windows"
    return "linux"


def _probe_tcp() -> ProviderDiagnostic:
    return ProviderDiagnostic(
        id="virtrig-tcp",
        name="VirtRig Local TCP Transport (tcp)",
        category="network",
        built_in=True,
        status="ready",
        privileges="unprivileged",
        summary="Ready (built-in loopback TCP sockets on 127.0.0.1)",
        details="Supports generic_tcp, modbus_tcp, modbus_rtu (RTU-over-TCP), mt_sics, and replay.",
    )


def _probe_pty(host_os: PlatformName) -> ProviderDiagnostic:
    if host_os == "windows":
        return ProviderDiagnostic(
            id="virtrig-pty",
            name="VirtRig POSIX PTY Virtual Serial (pty)",
            category="serial",
            built_in=True,
            status="unsupported",
            privileges="n/a",
            summary="Unsupported on Windows (WHQL signed kernel driver constraint)",
            details=(
                "Windows 10/11 blocks unsigned virtual COM drivers under Secure Boot. "
                "VirtRig does not bundle unsigned drivers or ask users to weaken OS security."
            ),
            setup_hint=(
                "Use transport.type: tcp with protocol: modbus_rtu (RTU-over-TCP), "
                "or run PTY tests in Linux/WSL2."
            ),
        )
    try:
        import pty  # noqa: F401
        import tty  # noqa: F401
    except ImportError as exc:  # pragma: no cover - non-standard POSIX build
        return ProviderDiagnostic(
            id="virtrig-pty",
            name="VirtRig POSIX PTY Virtual Serial (pty)",
            category="serial",
            built_in=True,
            status="missing_prerequisite",
            privileges="unprivileged",
            summary=f"Python stdlib pty/tty unavailable ({exc})",
            details="POSIX pseudo-terminals require Python's standard pty and tty modules.",
        )
    dev_pattern = "/dev/ttysNNN" if host_os == "macos" else "/dev/pts/N"
    return ProviderDiagnostic(
        id="virtrig-pty",
        name="VirtRig POSIX PTY Virtual Serial (pty)",
        category="serial",
        built_in=True,
        status="ready",
        privileges="unprivileged",
        summary=f"Ready (stdlib pty.openpty() -> {dev_pattern} + optional symlink)",
        details=(
            "Transparent to unmodified pyserial, pymodbus ModbusSerialClient, and POSIX termios "
            "clients when given the path/symlink (note: not listed in list_ports.comports())."
        ),
    )


def _probe_cli_tool(
    *,
    provider_id: str,
    name: str,
    category: HardwareCategory,
    binary: str,
    host_os: PlatformName,
    supported_platforms: tuple[PlatformName, ...],
    ready_details: str,
    missing_hint: str,
) -> ProviderDiagnostic:
    if host_os not in supported_platforms:
        return ProviderDiagnostic(
            id=provider_id,
            name=name,
            category=category,
            built_in=False,
            status="unsupported",
            privileges="n/a",
            summary=f"Not supported natively on {host_os}",
            details=f"Supported natively on: {', '.join(supported_platforms)}.",
        )
    found = shutil.which(binary)
    if found:
        return ProviderDiagnostic(
            id=provider_id,
            name=name,
            category=category,
            built_in=False,
            status="ready",
            privileges="unprivileged",
            summary=f"Available ({found})",
            details=ready_details,
        )
    return ProviderDiagnostic(
        id=provider_id,
        name=name,
        category=category,
        built_in=False,
        status="missing_prerequisite",
        privileges="unprivileged",
        summary=f"Optional external tool '{binary}' not found on PATH",
        details=ready_details,
        setup_hint=missing_hint,
    )


def _probe_linux_vcan(host_os: PlatformName) -> ProviderDiagnostic:
    if host_os != "linux":
        return ProviderDiagnostic(
            id="linux-vcan",
            name="Linux SocketCAN Virtual CAN (vcan)",
            category="can",
            built_in=False,
            status="unsupported",
            privileges="n/a",
            summary=f"Linux-only kernel subsystem (not native on {host_os})",
            details="macOS and Windows lack a native OS SocketCAN stack; use Linux/WSL2 or VMs.",
        )
    net_dir = Path("/sys/class/net")
    vcan_ifaces = (
        sorted(p.name for p in net_dir.iterdir() if p.name.startswith(("vcan", "vxcan")))
        if net_dir.is_dir()
        else []
    )
    if vcan_ifaces:
        return ProviderDiagnostic(
            id="linux-vcan",
            name="Linux SocketCAN Virtual CAN (vcan)",
            category="can",
            built_in=False,
            status="ready",
            privileges="unprivileged-use",
            summary=f"Ready (active interfaces: {', '.join(vcan_ifaces)})",
            details="Standard AF_CAN sockets can bind these virtual CAN interfaces unprivileged.",
        )
    return ProviderDiagnostic(
        id="linux-vcan",
        name="Linux SocketCAN Virtual CAN (vcan)",
        category="can",
        built_in=False,
        status="missing_prerequisite",
        privileges="cap_net_admin-setup",
        summary="No active vcan/vxcan interface detected in /sys/class/net",
        details="Linux SocketCAN vcan requires one explicit privileged setup step per boot.",
        setup_hint=(
            "sudo modprobe vcan && sudo ip link add dev vcan0 type vcan "
            "&& sudo ip link set up vcan0"
        ),
    )


def _probe_linux_dev_node(
    *,
    provider_id: str,
    name: str,
    category: HardwareCategory,
    host_os: PlatformName,
    dev_path: str,
    ready_details: str,
    missing_hint: str,
) -> ProviderDiagnostic:
    if host_os != "linux":
        return ProviderDiagnostic(
            id=provider_id,
            name=name,
            category=category,
            built_in=False,
            status="unsupported",
            privileges="n/a",
            summary=f"Linux-only kernel interface (not available on {host_os})",
            details=ready_details,
        )
    node = Path(dev_path)
    if node.exists():
        rw_ok = os.access(node, os.R_OK | os.W_OK)
        if rw_ok:
            return ProviderDiagnostic(
                id=provider_id,
                name=name,
                category=category,
                built_in=False,
                status="ready",
                privileges="current-user-rw",
                summary=f"Ready ({dev_path} exists and is read/write accessible)",
                details=ready_details,
            )
        return ProviderDiagnostic(
            id=provider_id,
            name=name,
            category=category,
            built_in=False,
            status="missing_prerequisite",
            privileges="root-or-udev-group",
            summary=f"{dev_path} exists but current user lacks read/write permissions",
            details=ready_details,
            setup_hint=missing_hint,
        )
    return ProviderDiagnostic(
        id=provider_id,
        name=name,
        category=category,
        built_in=False,
        status="missing_prerequisite",
        privileges="root-or-kernel-module",
        summary=f"{dev_path} not present on this host",
        details=ready_details,
        setup_hint=missing_hint,
    )


def diagnose_host_hardware(*, sys_platform: str | None = None) -> HostHardwareReport:
    """Run read-only virtual hardware capability checks on the current host."""
    host_os = current_platform_name(sys_platform)
    providers = [
        _probe_tcp(),
        _probe_pty(host_os),
        _probe_cli_tool(
            provider_id="socat-pty",
            name="socat Virtual PTY Relay (external)",
            category="serial",
            binary="socat",
            host_os=host_os,
            supported_platforms=("linux", "macos"),
            ready_details="Optional external POSIX PTY pair and stream relay utility.",
            missing_hint="Install via your OS package manager (e.g., apt/brew install socat).",
        ),
        _probe_cli_tool(
            provider_id="ser2net-rfc2217",
            name="ser2net RFC 2217 Daemon (external)",
            category="serial",
            binary="ser2net",
            host_os=host_os,
            supported_platforms=("linux", "macos"),
            ready_details="Optional external localhost-only RFC 2217 bridge for VirtRig PTYs.",
            missing_hint="Install ser2net via your OS package manager and bind to 127.0.0.1 only.",
        ),
        _probe_cli_tool(
            provider_id="tshark-capture",
            name="Wireshark tshark (authorized capture export)",
            category="network",
            binary="tshark",
            host_os=host_os,
            supported_platforms=("linux", "macos", "windows"),
            ready_details=("Exports authorized pcap captures to JSON for `virtrig import-trace`."),
            missing_hint="Install Wireshark/tshark via your OS package manager if importing pcaps.",
        ),
        _probe_linux_vcan(host_os),
        _probe_linux_dev_node(
            provider_id="linux-uhid",
            name="Linux /dev/uhid User-Space HID",
            category="hid",
            host_os=host_os,
            dev_path="/dev/uhid",
            ready_details="Enables virtual /dev/hidraw* HID-POS devices on Linux.",
            missing_hint="Load uhid module (sudo modprobe uhid) and grant udev group access.",
        ),
        _probe_linux_dev_node(
            provider_id="bluez-vhci-btvirt",
            name="Linux BlueZ /dev/vhci Virtual Bluetooth HCI",
            category="bluetooth",
            host_os=host_os,
            dev_path="/dev/vhci",
            ready_details="Enables virtual HCI controllers for BlueZ / Google Bumble.",
            missing_hint="Load hci_vhci (sudo modprobe hci_vhci) and configure bluetoothd/udev.",
        ),
        _probe_linux_dev_node(
            provider_id="linux-gpio-sim",
            name="Linux gpio-sim ConfigFS Simulator",
            category="gpio_i2c_spi",
            host_os=host_os,
            dev_path="/sys/kernel/config/gpio-sim",
            ready_details="Creates simulated /dev/gpiochip* devices for libgpiod v2 testing.",
            missing_hint="Load gpio-sim (sudo modprobe gpio-sim) with configfs mounted.",
        ),
    ]
    return HostHardwareReport(
        platform=host_os,
        os_release=platform.platform(),
        python_version=platform.python_version(),
        providers=providers,
    )
