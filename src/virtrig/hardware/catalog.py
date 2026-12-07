"""Machine-readable Virtual Hardware Provider Catalog loader and Pydantic schemas."""

from __future__ import annotations

import json
from importlib import resources
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

HardwareCategory = Literal[
    "serial",
    "usb",
    "network",
    "bluetooth",
    "hid",
    "can",
    "gpio_i2c_spi",
    "industrial",
]

VerificationStatus = Literal[
    "VERIFIED",
    "PARTIALLY VERIFIED",
    "UNVERIFIED",
    "UNSUPPORTED",
    "NOT APPLICABLE",
]

PlatformName = Literal["linux", "macos", "windows"]
CapabilityLevel = Literal["L1", "L2", "L3"]


class HardwareSolutionEntry(BaseModel):
    """One verified or audited virtual hardware provider in VirtRig's Knowledge Base."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    category: HardwareCategory
    platforms: list[PlatformName] = Field(min_length=1)
    interfaces: list[str] = Field(min_length=1)
    upstream_implementation: str = Field(min_length=1)
    source_url: str = Field(min_length=1)
    latest_version: str = Field(min_length=1)
    capability_levels: list[CapabilityLevel] = Field(default_factory=list)
    required_dependencies: list[str] = Field(default_factory=list)
    license: str = Field(min_length=1)
    redistribution_restrictions: str = Field(min_length=1)
    privileges: str = Field(min_length=1)
    driver_signing: str = Field(min_length=1)
    install_instructions: str = Field(min_length=1)
    detection_procedure: str = Field(min_length=1)
    os_enumeration: bool
    verification_status: VerificationStatus
    independent_test_evidence: str = Field(min_length=1)
    virtrig_integration: str = Field(min_length=1)
    capabilities: list[str] = Field(min_length=1)
    limitations: list[str] = Field(min_length=1)
    test_procedure: str = Field(min_length=1)
    last_verified: str = Field(min_length=1)


class HardwareCatalog(BaseModel):
    """Top-level machine-readable VirtRig Virtual Hardware Provider Catalog."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(min_length=1)
    last_verified: str = Field(min_length=1)
    solutions: list[HardwareSolutionEntry] = Field(min_length=1)

    def by_id(self, solution_id: str) -> HardwareSolutionEntry:
        """Return a catalog entry by its unique ``id`` or raise ``KeyError``."""
        for entry in self.solutions:
            if entry.id == solution_id:
                return entry
        known = ", ".join(sorted(e.id for e in self.solutions))
        raise KeyError(f"Unknown hardware solution {solution_id!r}. Available IDs: {known}")

    def filter(
        self,
        *,
        category: str | None = None,
        platform: str | None = None,
        status: str | None = None,
        capability_level: str | None = None,
    ) -> list[HardwareSolutionEntry]:
        """Filter catalog solutions by category, platform, status, or capability level."""
        results = list(self.solutions)
        if category is not None:
            results = [e for e in results if e.category == category]
        if platform is not None:
            results = [e for e in results if platform in e.platforms]
        if status is not None:
            results = [e for e in results if e.verification_status == status]
        if capability_level is not None:
            results = [e for e in results if capability_level in e.capability_levels]
        return results


def load_hardware_catalog() -> HardwareCatalog:
    """Load and validate the bundled Virtual Hardware Solution Catalog."""
    raw = resources.files("virtrig.hardware").joinpath("catalog.json").read_text(encoding="utf-8")
    return HardwareCatalog.model_validate(json.loads(raw))
