"""Virtual Hardware Knowledge Base catalog and read-only host capability diagnostics."""

from virtrig.hardware.catalog import (
    CapabilityLevel,
    HardwareCatalog,
    HardwareCategory,
    HardwareSolutionEntry,
    PlatformName,
    VerificationStatus,
    load_hardware_catalog,
)
from virtrig.hardware.doctor import (
    HostHardwareReport,
    ProviderDiagnostic,
    ProviderStatus,
    current_platform_name,
    diagnose_host_hardware,
)

__all__ = [
    "CapabilityLevel",
    "HardwareCatalog",
    "HardwareCategory",
    "HardwareSolutionEntry",
    "HostHardwareReport",
    "PlatformName",
    "ProviderDiagnostic",
    "ProviderStatus",
    "VerificationStatus",
    "current_platform_name",
    "diagnose_host_hardware",
    "load_hardware_catalog",
]
