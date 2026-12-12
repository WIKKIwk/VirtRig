"""VirtRig — Open-Source Hardware Integration Testing Platform."""

from virtrig.clock import Clock, ManualClock, SystemClock
from virtrig.config import (
    DeviceConfig,
    EngineConfig,
    FaultRuleConfig,
    FramingConfig,
    RequestTriggerConfig,
    ScenarioAssertionConfig,
    ScenarioConfig,
    ScenarioStepConfig,
    TransportConfig,
)
from virtrig.devices import (
    VirtualDevice,
    build_generic_tcp_device_config,
    build_modbus_tcp_device_config,
    build_mt_sics_scale_config,
)
from virtrig.engine import SimulationEngine
from virtrig.events import Event, EventBus
from virtrig.faults import FaultInjectionEngine, FaultModel, FaultPlan
from virtrig.hardware import (
    HardwareCatalog,
    HardwareSolutionEntry,
    HostHardwareReport,
    ProviderDiagnostic,
    diagnose_host_hardware,
    load_hardware_catalog,
)
from virtrig.protocols import (
    GenericTcpAdapter,
    ModbusRtuAdapter,
    ModbusTcpAdapter,
    MtSicsScaleAdapter,
    ProtocolAdapter,
    ProtocolResponse,
    TypedModbusRegister,
    decode_modbus_registers,
    encode_modbus_registers,
)
from virtrig.recording import (
    ImportTraceReport,
    RedactionRule,
    ReplayOptions,
    ReplayProtocolAdapter,
    TrafficRecorder,
    import_candump_log,
    import_tshark_json,
    load_replay_pairs,
)
from virtrig.registry import ComponentRegistry, DeviceRegistry
from virtrig.scenarios import ScenarioAssertionError, ScenarioEngine, ScenarioExecutionReport
from virtrig.state import DeviceStateStore
from virtrig.testing import (
    AdapterContractCase,
    SimulationHarness,
    SyncSimulationHarness,
    verify_adapter_contract,
)

__version__ = "0.7.0rc1"

__all__ = [
    "AdapterContractCase",
    "Clock",
    "ComponentRegistry",
    "DeviceConfig",
    "DeviceRegistry",
    "DeviceStateStore",
    "EngineConfig",
    "Event",
    "EventBus",
    "FaultInjectionEngine",
    "FaultModel",
    "FaultPlan",
    "FaultRuleConfig",
    "FramingConfig",
    "GenericTcpAdapter",
    "HardwareCatalog",
    "HardwareSolutionEntry",
    "HostHardwareReport",
    "ImportTraceReport",
    "ManualClock",
    "ModbusRtuAdapter",
    "ModbusTcpAdapter",
    "MtSicsScaleAdapter",
    "ProtocolAdapter",
    "ProtocolResponse",
    "ProviderDiagnostic",
    "RedactionRule",
    "ReplayOptions",
    "ReplayProtocolAdapter",
    "RequestTriggerConfig",
    "ScenarioAssertionConfig",
    "ScenarioAssertionError",
    "ScenarioConfig",
    "ScenarioEngine",
    "ScenarioExecutionReport",
    "ScenarioStepConfig",
    "SimulationEngine",
    "SimulationHarness",
    "SyncSimulationHarness",
    "SystemClock",
    "TrafficRecorder",
    "TransportConfig",
    "TypedModbusRegister",
    "VirtualDevice",
    "__version__",
    "build_generic_tcp_device_config",
    "build_modbus_tcp_device_config",
    "build_mt_sics_scale_config",
    "decode_modbus_registers",
    "diagnose_host_hardware",
    "encode_modbus_registers",
    "import_candump_log",
    "import_tshark_json",
    "load_hardware_catalog",
    "load_replay_pairs",
    "verify_adapter_contract",
]
