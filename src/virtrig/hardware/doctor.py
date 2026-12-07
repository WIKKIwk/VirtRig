"""Read-only host virtual hardware capability detection and diagnostics.

Strictly adheres to VirtRig's least-privilege security policy:
- Never elevates privileges, loads kernel modules, or modifies host networking/files.
- Never downloads or executes third-party binaries.
- Never labels a provider operationally verified merely because an executable or
  device file exists on disk.

Distinguishes six explicit diagnostic states:
- ``verified_in_environment``: Live non-mutating functional probe succeeded on this host.
- ``available``: OS device/resource is present and accessible, but not functionally verified.
- ``installed``: External tool binary is installed on PATH, not functionally verified.
- ``missing_prerequisite``: Supported on this OS, but required prerequisite is absent.
- ``documented``: Cataloged external provider with no automated local runtime verification.
- ``unsupported``: Unsupported on this OS or blocked by platform kernel/signing boundaries.
"""

from __future__ import annotations

import contextlib
import os
import platform
import shutil
import socket
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from virtrig.hardware.catalog import CapabilityLevel, HardwareCategory, PlatformName
from virtrig.transport.socketcan import discover_socketcan_interfaces

ProviderStatus = Literal[
    "verified_in_environment",
    "available",
    "installed",
    "missing_prerequisite",
    "documented",
    "unsupported",
]


class ProviderDiagnostic(BaseModel):
    """Read-only diagnostic status for one built-in or external virtual hardware provider."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    category: HardwareCategory
    built_in: bool
    status: ProviderStatus
    capability_levels: list[CapabilityLevel] = Field(default_factory=list)
    unsupported_capabilities: list[str] = Field(default_factory=list)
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


def _probe_tcp(*, live_probe: bool) -> ProviderDiagnostic:
    unsupported = [
        "L2_os_hardware_enumeration",
        "L3_usb_metadata_and_hotplug",
        "virtual_nic_or_l2_l3_namespaces",
    ]
    if not live_probe:
        return ProviderDiagnostic(
            id="virtrig-tcp",
            name="VirtRig Local TCP Transport (tcp)",
            category="network",
            built_in=True,
            status="available",
            capability_levels=["L1"],
            unsupported_capabilities=unsupported,
            privileges="unprivileged",
            summary="Available (built-in loopback TCP transport; simulated platform check)",
            details=(
                "Supports generic_tcp, modbus_tcp, modbus_rtu (RTU-over-TCP), mt_sics, and replay."
            ),
        )
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            bound_port = sock.getsockname()[1]
    except OSError as exc:
        return ProviderDiagnostic(
            id="virtrig-tcp",
            name="VirtRig Local TCP Transport (tcp)",
            category="network",
            built_in=True,
            status="missing_prerequisite",
            capability_levels=[],
            unsupported_capabilities=unsupported,
            privileges="unprivileged",
            summary=f"Loopback TCP bind failed ({exc})",
            details="Localhost 127.0.0.1 TCP socket binding is blocked in this environment.",
        )
    return ProviderDiagnostic(
        id="virtrig-tcp",
        name="VirtRig Local TCP Transport (tcp)",
        category="network",
        built_in=True,
        status="verified_in_environment",
        capability_levels=["L1"],
        unsupported_capabilities=unsupported,
        privileges="unprivileged",
        summary=f"Verified (ephemeral bind 127.0.0.1:{bound_port} succeeded)",
        details="Supports generic_tcp, modbus_tcp, modbus_rtu (RTU-over-TCP), mt_sics, and replay.",
    )


def _probe_pty(host_os: PlatformName, *, live_probe: bool) -> ProviderDiagnostic:
    if host_os == "windows":
        return ProviderDiagnostic(
            id="virtrig-pty",
            name="VirtRig POSIX PTY Virtual Serial (pty)",
            category="serial",
            built_in=True,
            status="unsupported",
            capability_levels=[],
            unsupported_capabilities=[
                "L1_posix_pty",
                "L2_os_serial_enumeration",
                "L3_usb_metadata_and_hotplug",
            ],
            privileges="n/a",
            summary="Unsupported on Windows (POSIX PTYs unavailable; WHQL signing constraint)",
            details=(
                "Windows has no POSIX PTY serial device nodes, and Secure Boot/HVCI blocks "
                "unsigned virtual COM drivers. VirtRig does not bundle drivers."
            ),
            setup_hint=(
                "Use transport.type: tcp with protocol: modbus_rtu, attach transport.type: serial "
                "to a user-installed WHQL-signed virtual COM pair (e.g., SerialLoom), or use WSL2."
            ),
        )
    unsupported = [
        "L2_os_serial_enumeration",
        "L3_usb_metadata_and_hotplug",
        "electrical_uart_baud_timing_and_modem_lines",
    ]
    if not live_probe:
        return ProviderDiagnostic(
            id="virtrig-pty",
            name="VirtRig POSIX PTY Virtual Serial (pty)",
            category="serial",
            built_in=True,
            status="available",
            capability_levels=["L1"],
            unsupported_capabilities=unsupported,
            privileges="unprivileged",
            summary="Available on POSIX (simulated platform check; live openpty() skipped)",
            details=(
                "Level 1 path-addressable PTY endpoint; not listed in OS hardware port enumerators."
            ),
        )
    try:
        import pty
        import tty

        master_fd, slave_fd = pty.openpty()
        try:
            tty.setraw(slave_fd)
            slave_name = os.ttyname(slave_fd)
        finally:
            with contextlib.suppress(OSError):
                os.close(master_fd)
            with contextlib.suppress(OSError):
                os.close(slave_fd)
    except (ImportError, OSError) as exc:
        return ProviderDiagnostic(
            id="virtrig-pty",
            name="VirtRig POSIX PTY Virtual Serial (pty)",
            category="serial",
            built_in=True,
            status="missing_prerequisite",
            capability_levels=[],
            unsupported_capabilities=unsupported,
            privileges="unprivileged",
            summary=f"Live pty.openpty() probe failed ({exc})",
            details="POSIX pseudo-terminals require stdlib pty/tty and /dev/ptmx access.",
        )
    return ProviderDiagnostic(
        id="virtrig-pty",
        name="VirtRig POSIX PTY Virtual Serial (pty)",
        category="serial",
        built_in=True,
        status="verified_in_environment",
        capability_levels=["L1"],
        unsupported_capabilities=unsupported,
        privileges="unprivileged",
        summary=f"Verified Level 1 (live openpty() + setraw() allocated {slave_name})",
        details=(
            "Transparent to unmodified pyserial, pymodbus, C11 termios, Rust serialport, "
            "Node.js serialport, .NET, and Java clients when given the path/symlink. "
            "Not auto-discovered by OS hardware enumerators (Level 1 only)."
        ),
    )


def _list_windows_serialcomm_ports() -> list[str]:
    if sys.platform != "win32":
        return []
    try:
        import winreg

        ports: list[str] = []
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM") as key:
            idx = 0
            while True:
                try:
                    _name, val, _kind = winreg.EnumValue(key, idx)
                    if isinstance(val, str):
                        ports.append(val)
                    idx += 1
                except OSError:
                    break
        return sorted(ports)
    except OSError:
        return []


def _probe_serial_attachment(host_os: PlatformName, *, live_probe: bool) -> ProviderDiagnostic:
    if host_os == "windows":
        com_ports = _list_windows_serialcomm_ports() if live_probe else []
        if com_ports:
            return ProviderDiagnostic(
                id="virtrig-serial",
                name="VirtRig External OS Serial Attachment (serial)",
                category="serial",
                built_in=True,
                status="available",
                capability_levels=["L1", "L2", "L3"],
                unsupported_capabilities=["driver_installation", "unverified_com_pair_loopback"],
                privileges="unprivileged-port-access",
                summary=(
                    f"Available (detected {len(com_ports)} COM port(s) in SERIALCOMM: "
                    f"{', '.join(com_ports[:6])}; not functionally verified)"
                ),
                details=(
                    "Attaches VirtRig to an already-installed user-configured virtual COM pair "
                    "(e.g., COM20 <-> COM21 from SerialLoom, Eltima, FabulaTech, or HHD)."
                ),
            )
        return ProviderDiagnostic(
            id="virtrig-serial",
            name="VirtRig External OS Serial Attachment (serial)",
            category="serial",
            built_in=True,
            status="missing_prerequisite",
            capability_levels=["L1", "L2", "L3"],
            unsupported_capabilities=["driver_installation", "unsigned_kernel_drivers"],
            privileges="unprivileged-port-access",
            summary="No COM ports detected in HKLM\\HARDWARE\\DEVICEMAP\\SERIALCOMM",
            details=(
                "VirtRig's `serial` transport can attach to any user-configured Windows COM port "
                "without bundling drivers."
            ),
            setup_hint=(
                "Install a WHQL-signed virtual COM provider (e.g., SerialLoom MIT via signed "
                "usbip-win2 + usbser.sys, or a signed commercial VSP) and set "
                "transport.options.port to one port of the pair."
            ),
        )

    detected_nodes: list[str] = []
    if live_probe:
        dev_root = Path("/dev")
        if dev_root.is_dir():
            for pattern in ("ttyGS*", "tnt*"):
                detected_nodes.extend(sorted(str(p) for p in dev_root.glob(pattern)))
    node_note = (
        f"detected user-provisioned nodes: {', '.join(detected_nodes[:4])}"
        if detected_nodes
        else "no /dev/ttyGS* or /dev/tnt* nodes currently present"
    )
    return ProviderDiagnostic(
        id="virtrig-serial",
        name="VirtRig External OS Serial Attachment (serial)",
        category="serial",
        built_in=True,
        status="available",
        capability_levels=["L1", "L2", "L3"],
        unsupported_capabilities=["automatic_kernel_gadget_setup"],
        privileges="unprivileged-port-access",
        summary=f"Available ({node_note}; attach requires explicit port path)",
        details=(
            "Attaches VirtRig unprivileged to an existing OS serial endpoint such as Linux "
            "dummy_hcd CDC ACM (/dev/ttyGS0 -> Level 3 /dev/ttyACM0), tty0tty (/dev/tnt0), "
            "or an external PTY pair."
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
    capability_levels: list[CapabilityLevel],
    unsupported_capabilities: list[str],
    ready_details: str,
    missing_hint: str,
    live_probe: bool,
) -> ProviderDiagnostic:
    if host_os not in supported_platforms:
        return ProviderDiagnostic(
            id=provider_id,
            name=name,
            category=category,
            built_in=False,
            status="unsupported",
            capability_levels=[],
            unsupported_capabilities=[f"native_{host_os}_support", *unsupported_capabilities],
            privileges="n/a",
            summary=f"Unsupported natively on {host_os}",
            details=f"Supported natively on: {', '.join(supported_platforms)}.",
        )
    found = shutil.which(binary) if live_probe else None
    if found:
        return ProviderDiagnostic(
            id=provider_id,
            name=name,
            category=category,
            built_in=False,
            status="installed",
            capability_levels=capability_levels,
            unsupported_capabilities=unsupported_capabilities,
            privileges="unprivileged",
            summary=f"Installed ({found}); not functionally verified by read-only doctor",
            details=ready_details,
        )
    return ProviderDiagnostic(
        id=provider_id,
        name=name,
        category=category,
        built_in=False,
        status="missing_prerequisite",
        capability_levels=capability_levels,
        unsupported_capabilities=unsupported_capabilities,
        privileges="unprivileged",
        summary=f"Optional external tool '{binary}' not found on PATH",
        details=ready_details,
        setup_hint=missing_hint,
    )


def _probe_linux_vcan(host_os: PlatformName, *, live_probe: bool) -> ProviderDiagnostic:
    unsupported = [
        "physical_can_electrical_signaling",
        "hardware_bit_timing_and_bus_off_silicon",
    ]
    if host_os != "linux":
        return ProviderDiagnostic(
            id="virtrig-socketcan",
            name="VirtRig Linux SocketCAN Transport (socketcan / vcan)",
            category="can",
            built_in=True,
            status="unsupported",
            capability_levels=[],
            unsupported_capabilities=["af_can_kernel_stack", *unsupported],
            privileges="n/a",
            summary=f"Unsupported on {host_os} (Linux-only AF_CAN kernel subsystem)",
            details="macOS and Windows lack a native OS SocketCAN stack; use Linux/WSL2 or VMs.",
        )
    if not live_probe:
        return ProviderDiagnostic(
            id="virtrig-socketcan",
            name="VirtRig Linux SocketCAN Transport (socketcan / vcan)",
            category="can",
            built_in=True,
            status="documented",
            capability_levels=["L1", "L2"],
            unsupported_capabilities=unsupported,
            privileges="cap_net_admin-setup-unprivileged-use",
            summary="Documented Linux provider (simulated platform check; live probe skipped)",
            details="Requires a user-configured vcan/vxcan interface in UP state.",
        )

    can_ifaces = discover_socketcan_interfaces()
    virtual_ifaces = [i for i in can_ifaces if i.is_virtual]
    up_virtual = [i for i in virtual_ifaces if i.is_up]
    if up_virtual and hasattr(socket, "AF_CAN"):
        first = up_virtual[0]
        try:
            af_can: int = getattr(socket, "AF_CAN", 29)
            can_raw: int = getattr(socket, "CAN_RAW", 1)
            with socket.socket(af_can, socket.SOCK_RAW, can_raw) as sock:
                sock.bind((first.name,))
        except OSError as exc:
            return ProviderDiagnostic(
                id="virtrig-socketcan",
                name="VirtRig Linux SocketCAN Transport (socketcan / vcan)",
                category="can",
                built_in=True,
                status="available",
                capability_levels=["L1", "L2"],
                unsupported_capabilities=unsupported,
                privileges="unprivileged-use",
                summary=f"Interface {first.name} is UP, but AF_CAN bind probe failed ({exc})",
                details="Virtual CAN interface exists in sysfs, but socket bind did not succeed.",
            )
        names = ", ".join(f"{i.name}(mtu={i.mtu})" for i in up_virtual)
        return ProviderDiagnostic(
            id="virtrig-socketcan",
            name="VirtRig Linux SocketCAN Transport (socketcan / vcan)",
            category="can",
            built_in=True,
            status="verified_in_environment",
            capability_levels=["L1", "L2"],
            unsupported_capabilities=unsupported,
            privileges="unprivileged-use",
            summary=f"Verified (AF_CAN raw socket bound to UP virtual interface: {names})",
            details=(
                "Standard AF_CAN sockets can communicate transparently with unmodified "
                "can-utils, python-can, C, Rust, and Go clients."
            ),
        )
    if virtual_ifaces:
        down_names = ", ".join(i.name for i in virtual_ifaces)
        return ProviderDiagnostic(
            id="virtrig-socketcan",
            name="VirtRig Linux SocketCAN Transport (socketcan / vcan)",
            category="can",
            built_in=True,
            status="missing_prerequisite",
            capability_levels=["L1", "L2"],
            unsupported_capabilities=unsupported,
            privileges="cap_net_admin-setup",
            summary=f"Virtual CAN interface(s) present but DOWN: {down_names}",
            details="A SocketCAN interface must be UP before AF_CAN clients can exchange frames.",
            setup_hint=f"sudo ip link set up {virtual_ifaces[0].name}",
        )
    return ProviderDiagnostic(
        id="virtrig-socketcan",
        name="VirtRig Linux SocketCAN Transport (socketcan / vcan)",
        category="can",
        built_in=True,
        status="missing_prerequisite",
        capability_levels=["L1", "L2"],
        unsupported_capabilities=unsupported,
        privileges="cap_net_admin-setup",
        summary="No active virtual CAN (vcan/vxcan) interface detected in /sys/class/net",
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
    capability_levels: list[CapabilityLevel],
    unsupported_capabilities: list[str],
    ready_details: str,
    missing_hint: str,
    live_probe: bool,
) -> ProviderDiagnostic:
    if host_os != "linux":
        return ProviderDiagnostic(
            id=provider_id,
            name=name,
            category=category,
            built_in=False,
            status="unsupported",
            capability_levels=[],
            unsupported_capabilities=[f"native_{host_os}_support", *unsupported_capabilities],
            privileges="n/a",
            summary=f"Unsupported on {host_os} (Linux-only kernel interface)",
            details=ready_details,
        )
    if not live_probe:
        return ProviderDiagnostic(
            id=provider_id,
            name=name,
            category=category,
            built_in=False,
            status="documented",
            capability_levels=capability_levels,
            unsupported_capabilities=unsupported_capabilities,
            privileges="root-or-udev-group",
            summary=f"Documented Linux kernel interface ({dev_path}; live check skipped)",
            details=ready_details,
            setup_hint=missing_hint,
        )
    node = Path(dev_path)
    if node.exists():
        if os.access(node, os.R_OK | os.W_OK):
            return ProviderDiagnostic(
                id=provider_id,
                name=name,
                category=category,
                built_in=False,
                status="available",
                capability_levels=capability_levels,
                unsupported_capabilities=unsupported_capabilities,
                privileges="current-user-rw",
                summary=f"Available ({dev_path} exists with R/W access; not functionally verified)",
                details=ready_details,
            )
        return ProviderDiagnostic(
            id=provider_id,
            name=name,
            category=category,
            built_in=False,
            status="missing_prerequisite",
            capability_levels=capability_levels,
            unsupported_capabilities=unsupported_capabilities,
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
        capability_levels=capability_levels,
        unsupported_capabilities=unsupported_capabilities,
        privileges="root-or-kernel-module",
        summary=f"{dev_path} not present on this host",
        details=ready_details,
        setup_hint=missing_hint,
    )


def _probe_linux_cdc_acm_gadget(host_os: PlatformName, *, live_probe: bool) -> ProviderDiagnostic:
    if host_os != "linux":
        return ProviderDiagnostic(
            id="linux-usb-cdc-acm-gadget",
            name="Linux dummy_hcd + configfs USB CDC ACM (Level 3 Serial)",
            category="serial",
            built_in=False,
            status="unsupported",
            capability_levels=[],
            unsupported_capabilities=["linux_dummy_hcd", "usb_gadget_configfs"],
            privileges="n/a",
            summary=f"Unsupported on {host_os} (Linux kernel USB Gadget subsystem only)",
            details="Provides Level 3 /dev/ttyACM0 enumeration with custom VID/PID on Linux.",
        )
    if not live_probe:
        return ProviderDiagnostic(
            id="linux-usb-cdc-acm-gadget",
            name="Linux dummy_hcd + configfs USB CDC ACM (Level 3 Serial)",
            category="serial",
            built_in=False,
            status="documented",
            capability_levels=["L1", "L2", "L3"],
            unsupported_capabilities=["unprivileged_setup"],
            privileges="root-setup",
            summary="Documented Level 3 Linux USB CDC ACM provider (live check skipped)",
            details="Pairs /dev/ttyGS0 (VirtRig serial) with host /dev/ttyACM0 (auto-enumerated).",
        )
    udc_dir = Path("/sys/class/udc")
    dummy_udcs = (
        sorted(p.name for p in udc_dir.iterdir() if p.name.startswith("dummy_udc"))
        if udc_dir.is_dir()
        else []
    )
    if dummy_udcs:
        return ProviderDiagnostic(
            id="linux-usb-cdc-acm-gadget",
            name="Linux dummy_hcd + configfs USB CDC ACM (Level 3 Serial)",
            category="serial",
            built_in=False,
            status="available",
            capability_levels=["L1", "L2", "L3"],
            unsupported_capabilities=["unprivileged_setup"],
            privileges="root-setup",
            summary=f"Available (dummy UDC present: {', '.join(dummy_udcs)}; gadget not verified)",
            details=(
                "Bind configfs acm.gs0 to dummy_udc and attach VirtRig `serial` to /dev/ttyGS0."
            ),
        )
    return ProviderDiagnostic(
        id="linux-usb-cdc-acm-gadget",
        name="Linux dummy_hcd + configfs USB CDC ACM (Level 3 Serial)",
        category="serial",
        built_in=False,
        status="missing_prerequisite",
        capability_levels=["L1", "L2", "L3"],
        unsupported_capabilities=["unprivileged_setup"],
        privileges="root-setup",
        summary="No dummy_udc controller found in /sys/class/udc",
        details=(
            "Requires dummy_hcd + libcomposite kernel modules (often absent in cloud CI kernels)."
        ),
        setup_hint=(
            "sudo modprobe dummy_hcd && sudo modprobe libcomposite "
            "(see docs/research/TRANSPARENT_PORT_DISCOVERY.md)"
        ),
    )


def _probe_windows_external_com(host_os: PlatformName, *, live_probe: bool) -> ProviderDiagnostic:
    if host_os != "windows":
        return ProviderDiagnostic(
            id="win-serialloom",
            name="SerialLoom Windows Virtual COM (external MIT via usbip-win2)",
            category="serial",
            built_in=False,
            status="unsupported",
            capability_levels=[],
            unsupported_capabilities=[f"native_{host_os}_support"],
            privileges="n/a",
            summary=f"Windows-only external provider (not applicable on {host_os})",
            details=(
                "Uses Microsoft WHLK-signed usbip-win2 + Windows inbox usbser.sys on Windows 10/11."
            ),
        )
    cli_path = shutil.which("serialloom-cli") if live_probe else None
    if cli_path:
        return ProviderDiagnostic(
            id="win-serialloom",
            name="SerialLoom Windows Virtual COM (external MIT via usbip-win2)",
            category="serial",
            built_in=False,
            status="installed",
            capability_levels=["L1", "L2", "L3"],
            unsupported_capabilities=["usbser_cts_pin", "usbser_break_signal", "arm64_installer"],
            privileges="administrator-install",
            summary=f"Installed ({cli_path}); not functionally verified by read-only doctor",
            details="Create a COM pair or COM<->TCP bridge and attach VirtRig `serial` or `tcp`.",
        )
    return ProviderDiagnostic(
        id="win-serialloom",
        name="SerialLoom Windows Virtual COM (external MIT via usbip-win2)",
        category="serial",
        built_in=False,
        status="documented",
        capability_levels=["L1", "L2", "L3"],
        unsupported_capabilities=["usbser_cts_pin", "usbser_break_signal", "arm64_installer"],
        privileges="administrator-install",
        summary="Documented external Windows 10/11 x64 provider (not detected on PATH)",
        details=(
            "MIT-licensed external tool using WHLK-signed usbip-win2 + inbox usbser.sys "
            "without disabling Secure Boot or HVCI. VirtRig never downloads or installs drivers."
        ),
        setup_hint="See docs/research/WINDOWS_VIRTUAL_COM_PROVIDERS.md for installation & caveats.",
    )


def diagnose_host_hardware(*, sys_platform: str | None = None) -> HostHardwareReport:
    """Run read-only virtual hardware capability checks on the current host."""
    host_os = current_platform_name(sys_platform)
    live_probe = sys_platform is None or host_os == current_platform_name(sys.platform)
    providers = [
        _probe_tcp(live_probe=live_probe),
        _probe_pty(host_os, live_probe=live_probe),
        _probe_serial_attachment(host_os, live_probe=live_probe),
        _probe_linux_vcan(host_os, live_probe=live_probe),
        _probe_linux_cdc_acm_gadget(host_os, live_probe=live_probe),
        _probe_windows_external_com(host_os, live_probe=live_probe),
        _probe_cli_tool(
            provider_id="socat-pty",
            name="socat Virtual PTY Relay (external)",
            category="serial",
            binary="socat",
            host_os=host_os,
            supported_platforms=("linux", "macos"),
            capability_levels=["L1"],
            unsupported_capabilities=["L2_os_serial_enumeration", "L3_usb_metadata_and_hotplug"],
            ready_details="Optional external POSIX PTY pair and stream relay utility.",
            missing_hint="Install via your OS package manager (e.g., apt/brew install socat).",
            live_probe=live_probe,
        ),
        _probe_cli_tool(
            provider_id="ser2net-rfc2217",
            name="ser2net RFC 2217 Daemon (external)",
            category="serial",
            binary="ser2net",
            host_os=host_os,
            supported_platforms=("linux", "macos"),
            capability_levels=["L1"],
            unsupported_capabilities=["L2_os_serial_enumeration", "tls_authentication"],
            ready_details="Optional external localhost-only RFC 2217 bridge for VirtRig PTYs.",
            missing_hint="Install ser2net via your OS package manager and bind to 127.0.0.1 only.",
            live_probe=live_probe,
        ),
        _probe_cli_tool(
            provider_id="linux-can-utils",
            name="Linux can-utils (candump / cansend, external)",
            category="can",
            binary="cansend",
            host_os=host_os,
            supported_platforms=("linux",),
            capability_levels=["L1", "L2"],
            unsupported_capabilities=["physical_can_electrical_signaling"],
            ready_details=(
                "Standard SocketCAN CLI utilities for independently verifying vcan0 traffic."
            ),
            missing_hint=(
                "Install via your Linux package manager (e.g., sudo apt install can-utils)."
            ),
            live_probe=live_probe,
        ),
        _probe_cli_tool(
            provider_id="tshark-capture",
            name="Wireshark tshark (authorized capture export)",
            category="network",
            binary="tshark",
            host_os=host_os,
            supported_platforms=("linux", "macos", "windows"),
            capability_levels=[],
            unsupported_capabilities=["live_device_endpoint"],
            ready_details="Exports authorized pcap captures to JSON for `virtrig import-trace`.",
            missing_hint="Install Wireshark/tshark via your OS package manager if importing pcaps.",
            live_probe=live_probe,
        ),
        _probe_linux_dev_node(
            provider_id="linux-uhid",
            name="Linux /dev/uhid User-Space HID",
            category="hid",
            host_os=host_os,
            dev_path="/dev/uhid",
            capability_levels=["L1", "L2", "L3"],
            unsupported_capabilities=["security_token_impersonation_prohibited"],
            ready_details="Enables virtual /dev/hidraw* HID-POS devices on Linux.",
            missing_hint="Load uhid module (sudo modprobe uhid) and grant udev group access.",
            live_probe=live_probe,
        ),
        _probe_linux_dev_node(
            provider_id="bluez-vhci-btvirt",
            name="Linux BlueZ /dev/vhci Virtual Bluetooth HCI",
            category="bluetooth",
            host_os=host_os,
            dev_path="/dev/vhci",
            capability_levels=["L1", "L2", "L3"],
            unsupported_capabilities=["macos_windows_loopback_hci"],
            ready_details="Enables virtual HCI controllers for BlueZ / Google Bumble.",
            missing_hint="Load hci_vhci (sudo modprobe hci_vhci) and configure bluetoothd/udev.",
            live_probe=live_probe,
        ),
        _probe_linux_dev_node(
            provider_id="linux-gpio-sim",
            name="Linux gpio-sim ConfigFS Simulator",
            category="gpio_i2c_spi",
            host_os=host_os,
            dev_path="/sys/kernel/config/gpio-sim",
            capability_levels=["L1", "L2", "L3"],
            unsupported_capabilities=["unprivileged_configfs_setup"],
            ready_details="Creates simulated /dev/gpiochip* devices for libgpiod v2 testing.",
            missing_hint="Load gpio-sim (sudo modprobe gpio-sim) with configfs mounted.",
            live_probe=live_probe,
        ),
    ]
    return HostHardwareReport(
        platform=host_os,
        os_release=platform.platform(),
        python_version=platform.python_version(),
        providers=providers,
    )
