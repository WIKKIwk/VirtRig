"""Device & Component Registry with Python entry-point plugin discovery."""

from __future__ import annotations

import importlib.metadata
from collections.abc import Callable
from typing import Any

from virtrig.clock import Clock
from virtrig.config import DeviceConfig, FaultRuleConfig, FramingConfig, TransportConfig
from virtrig.devices.base import VirtualDevice, _DeviceAccess
from virtrig.events import EventBus
from virtrig.faults import FaultInjectionEngine, FaultModel
from virtrig.protocols.base import ProtocolAdapter
from virtrig.protocols.generic_tcp import GenericTcpAdapter
from virtrig.protocols.modbus_rtu import ModbusRtuAdapter
from virtrig.protocols.modbus_tcp import ModbusTcpAdapter
from virtrig.protocols.mt_sics import MtSicsScaleAdapter
from virtrig.recording import ReplayProtocolAdapter
from virtrig.state import DeviceStateStore
from virtrig.transport.base import Transport
from virtrig.transport.framing import FrameCodec, build_frame_codec
from virtrig.transport.pty import PosixPtyTransport
from virtrig.transport.serial_port import SerialPortTransport
from virtrig.transport.socketcan import SocketCanTransport
from virtrig.transport.tcp import AsyncioTcpTransport

ProtocolFactory = Callable[[dict[str, Any]], ProtocolAdapter]
FramerFactory = Callable[[FramingConfig], FrameCodec]
TransportFactory = Callable[[str, TransportConfig, FrameCodec, EventBus | None, bool], Transport]
FaultFactory = Callable[[FaultRuleConfig], FaultModel]

ENTRY_POINT_GROUPS = {
    "protocols": "virtrig.protocols",
    "framers": "virtrig.framers",
    "transports": "virtrig.transports",
    "faults": "virtrig.faults",
}


class ComponentRegistry:
    """Stores factories for protocols, framers, transports, and custom fault models."""

    def __init__(self) -> None:
        self._protocols: dict[str, ProtocolFactory] = {}
        self._framers: dict[str, FramerFactory] = {}
        self._transports: dict[str, TransportFactory] = {}
        self._faults: dict[str, FaultFactory] = {}

    @classmethod
    def with_defaults(cls, *, load_entry_points: bool = True) -> ComponentRegistry:
        """Create a registry pre-populated with built-in components and discovered plugins."""
        registry = cls()
        registry.register_protocol("generic_tcp", lambda opts: GenericTcpAdapter(opts))
        registry.register_protocol("modbus_tcp", lambda opts: ModbusTcpAdapter(opts))
        registry.register_protocol("modbus_rtu", lambda opts: ModbusRtuAdapter(opts))
        registry.register_protocol("mt_sics", lambda opts: MtSicsScaleAdapter(opts))
        registry.register_protocol("replay", lambda opts: ReplayProtocolAdapter(opts))
        registry.register_protocol("zpl_printer", cls._create_zpl_printer)
        registry.register_protocol("escpos_printer", cls._create_escpos_printer)
        registry.register_protocol("tspl_printer", cls._create_tspl_printer)
        registry.register_protocol("ipp_server", cls._create_ipp_server)
        for mode in (
            "delimiter",
            "length_prefix",
            "fixed_length",
            "modbus_mbap",
            "modbus_rtu",
            "raw",
        ):
            registry.register_framer(mode, build_frame_codec)
        registry.register_transport(
            "tcp",
            lambda device_id, cfg, framer, bus, available: AsyncioTcpTransport(
                device_id=device_id,
                host=cfg.host,
                port=cfg.port,
                framer=framer,
                event_bus=bus,
                available=available,
            ),
        )
        registry.register_transport(
            "pty",
            lambda device_id, cfg, framer, bus, available: PosixPtyTransport(
                device_id=device_id,
                framer=framer,
                symlink=cfg.options.get("symlink"),
                event_bus=bus,
                available=available,
            ),
        )
        registry.register_transport(
            "serial",
            lambda device_id, cfg, framer, bus, available: SerialPortTransport(
                device_id=device_id,
                port=cfg.options.get("port", ""),
                framer=framer,
                baudrate=cfg.options.get("baudrate", 115200),
                bytesize=cfg.options.get("bytesize", 8),
                parity=cfg.options.get("parity", "N"),
                stopbits=cfg.options.get("stopbits", 1),
                event_bus=bus,
                available=available,
            ),
        )
        registry.register_transport(
            "socketcan",
            lambda device_id, cfg, framer, bus, available: SocketCanTransport(
                device_id=device_id,
                interface=cfg.options.get("interface", ""),
                can_fd=cfg.options.get("can_fd", False),
                filters=cfg.options.get("filters"),
                allow_physical=cfg.options.get("allow_physical", False),
                recv_own_msgs=cfg.options.get("recv_own_msgs", False),
                event_bus=bus,
                available=available,
            ),
        )
        if load_entry_points:
            registry.discover_plugins()
        return registry

    @staticmethod
    def _create_zpl_printer(options: dict[str, Any]) -> ProtocolAdapter:
        from virtrig.printing.adapters import ZplPrinterAdapter

        return ZplPrinterAdapter(options)

    @staticmethod
    def _create_escpos_printer(options: dict[str, Any]) -> ProtocolAdapter:
        from virtrig.printing.adapters import EscPosPrinterAdapter

        return EscPosPrinterAdapter(options)

    @staticmethod
    def _create_tspl_printer(options: dict[str, Any]) -> ProtocolAdapter:
        from virtrig.printing.adapters import TsplPrinterAdapter

        return TsplPrinterAdapter(options)

    @staticmethod
    def _create_ipp_server(options: dict[str, Any]) -> ProtocolAdapter:
        from virtrig.printing.ipp_adapter import IppServerAdapter

        return IppServerAdapter(options)

    def register_protocol(self, name: str, factory: ProtocolFactory) -> None:
        self._protocols[name] = factory

    def register_framer(self, name: str, factory: FramerFactory) -> None:
        self._framers[name] = factory

    def register_transport(self, name: str, factory: TransportFactory) -> None:
        self._transports[name] = factory

    def register_fault(self, name: str, factory: FaultFactory) -> None:
        self._faults[name] = factory

    def create_protocol(self, name: str, options: dict[str, Any]) -> ProtocolAdapter:
        if name not in self._protocols:
            available = ", ".join(sorted(self._protocols)) or "(none)"
            raise KeyError(f"Unknown protocol {name!r}. Registered protocols: {available}")
        return self._protocols[name](options)

    def create_framer(self, config: FramingConfig) -> FrameCodec:
        if config.mode not in self._framers:
            available = ", ".join(sorted(self._framers)) or "(none)"
            raise KeyError(f"Unknown framing mode {config.mode!r}. Registered: {available}")
        return self._framers[config.mode](config)

    def create_transport(
        self,
        device_id: str,
        config: TransportConfig,
        framer: FrameCodec,
        event_bus: EventBus | None,
        available: bool,
    ) -> Transport:
        if config.type not in self._transports:
            known = ", ".join(sorted(self._transports)) or "(none)"
            raise KeyError(f"Unknown transport {config.type!r}. Registered transports: {known}")
        return self._transports[config.type](device_id, config, framer, event_bus, available)

    def create_fault_model(self, name: str, config: FaultRuleConfig) -> FaultModel:
        if name not in self._faults:
            known = ", ".join(sorted(self._faults)) or "(none)"
            raise KeyError(f"Unknown custom fault model {name!r}. Registered: {known}")
        return self._faults[name](config)

    def build_device(
        self,
        config: DeviceConfig,
        *,
        faults: FaultInjectionEngine,
        clock: Clock,
        event_bus: EventBus,
    ) -> VirtualDevice:
        """Assemble a VirtualDevice from a validated ``DeviceConfig``."""
        protocol = self.create_protocol(config.protocol, config.protocol_options)
        if config.protocol == "ipp_server":
            from virtrig.printing.ipp_adapter import validate_ipp_server_transport

            validate_ipp_server_transport(
                config.id,
                config.transport.type,
                config.transport.host,
                config.transport.port,
            )
        bind_fn = getattr(protocol, "bind_device_id", None)
        if callable(bind_fn):
            bind_fn(config.id)
        framing_cfg = config.framing if config.framing is not None else protocol.default_framing()
        framer = self.create_framer(framing_cfg)
        transport = self.create_transport(
            config.id,
            config.transport,
            framer,
            event_bus,
            config.available,
        )
        state = DeviceStateStore(
            device_id=config.id,
            initial_state=config.initial_state,
            event_bus=event_bus,
        )
        return VirtualDevice(
            device_id=config.id,
            transport=transport,
            framer=framer,
            protocol=protocol,
            state=state,
            faults=faults,
            clock=clock,
            event_bus=event_bus,
        )

    def discover_plugins(self) -> dict[str, list[str]]:
        """Discover installed third-party plugins via standard Python entry points."""
        discovered: dict[str, list[str]] = {k: [] for k in ENTRY_POINT_GROUPS}
        for category, group in ENTRY_POINT_GROUPS.items():
            eps = importlib.metadata.entry_points(group=group)
            for ep in eps:
                factory = ep.load()
                if category == "protocols":
                    self.register_protocol(ep.name, factory)
                elif category == "framers":
                    self.register_framer(ep.name, factory)
                elif category == "transports":
                    self.register_transport(ep.name, factory)
                elif category == "faults":
                    self.register_fault(ep.name, factory)
                discovered[category].append(ep.name)
        return discovered

    def list_registered(self) -> dict[str, list[str]]:
        """Return sorted names of all registered plugin components by category."""
        return {
            "protocols": sorted(self._protocols),
            "framers": sorted(self._framers),
            "transports": sorted(self._transports),
            "faults": sorted(self._faults),
        }


class DeviceRegistry:
    """Tracks instantiated VirtualDevice objects by unique device_id."""

    def __init__(self) -> None:
        self._devices: dict[str, VirtualDevice] = {}
        self._access = _DeviceAccess()

    def check_mutable(self) -> None:
        if self._access.busy:
            raise RuntimeError("Cannot change device registration during a lifecycle operation")

    def register(self, device: VirtualDevice) -> None:
        self.check_mutable()
        if device.device_id in self._devices:
            raise ValueError(f"Device {device.device_id!r} is already registered")
        if device._access is not None:
            raise ValueError(f"Device {device.device_id!r} already belongs to a registry")
        device._access = self._access
        self._devices[device.device_id] = device

    def unregister(self, device_id: str) -> VirtualDevice | None:
        self.check_mutable()
        device = self._devices.get(device_id)
        if device is not None and device.needs_cleanup:
            raise RuntimeError(f"Stop device {device_id!r} before unregistering it")
        if device is not None:
            device._access = None
        return self._devices.pop(device_id, None)

    def get(self, device_id: str) -> VirtualDevice:
        if device_id not in self._devices:
            known = ", ".join(sorted(self._devices)) or "(none)"
            raise KeyError(f"Unknown device {device_id!r}. Active devices: {known}")
        return self._devices[device_id]

    def all(self) -> list[VirtualDevice]:
        return list(self._devices.values())

    def ids(self) -> list[str]:
        return list(self._devices.keys())

    def __contains__(self, device_id: str) -> bool:
        return device_id in self._devices

    def __len__(self) -> int:
        return len(self._devices)
