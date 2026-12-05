"""Virtual device abstractions and builders."""

from virtrig.devices.base import VirtualDevice
from virtrig.devices.generic_tcp import build_generic_tcp_device_config
from virtrig.devices.modbus_tcp import build_modbus_tcp_device_config
from virtrig.devices.mt_sics import build_mt_sics_scale_config

__all__ = [
    "VirtualDevice",
    "build_generic_tcp_device_config",
    "build_modbus_tcp_device_config",
    "build_mt_sics_scale_config",
]
