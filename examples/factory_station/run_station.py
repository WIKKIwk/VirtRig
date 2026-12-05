"""Run the independent factory station controller against VirtRig virtual hardware.

Demonstrates:
1. Normal multi-protocol operation (Modbus TCP PLC + MT-SICS Scale + Generic TCP Printer)
2. Dynamic device state changes (settling weight, overload rejection)
3. Real transport & protocol failures (OS connection refusal, MT-SICS ET, TCP disconnect)
4. Automatic application retries and device recovery
5. Automated assertions without any physical hardware

Run with:
    uv run python examples/factory_station/run_station.py
"""

from __future__ import annotations

import asyncio
import sys
from dataclasses import dataclass
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from examples.factory_station.controller import PackageResult, PackagingStationController
from virtrig.config import FaultRuleConfig
from virtrig.testing import SimulationHarness


@dataclass(frozen=True, slots=True)
class StationRunSummary:
    packages: tuple[PackageResult, ...]
    plc_retries: int
    scale_retries: int
    printer_retries: int
    printed_labels: int


async def run_reference_integration() -> StationRunSummary:
    profile = Path(__file__).with_name("station_profile.yaml")
    async with SimulationHarness(profile, ephemeral_ports=True) as harness:
        plc_addr = harness.get_address("conveyor-plc")
        scale_addr = harness.get_address("checkweigher")
        printer_addr = harness.get_address("label-printer")

        controller = PackagingStationController(
            plc_addr=plc_addr,
            scale_addr=scale_addr,
            printer_addr=printer_addr,
            io_timeout=0.5,
            retry_delay=0.04,
        )

        # 1. Normal communication: tare empty tray (50.0g), place 420.5g package -> gross 470.5g
        tare_reply = await controller.tare_scale()
        assert tare_reply == "T S       50.0 g"
        harness.set_state("checkweigher", {"gross_weight": 470.5, "stable": True})
        pkg1: PackageResult = await controller.process_package("PKG-001")
        assert pkg1.accepted is True
        assert pkg1.net_weight_g == 420.5
        assert pkg1.label_response == "OK LABEL=PKG-001:420.5g"

        # 2. Dynamic device state change: overloaded box (2500g > 2000g capacity) -> rejected
        harness.set_state("checkweigher", {"gross_weight": 2500.0, "stable": True})
        pkg2 = await controller.process_package("PKG-002")
        assert pkg2.accepted is False
        assert pkg2.reason == "scale_overload"
        plc_state_after_reject = harness.get_state("conveyor-plc")
        assert plc_state_after_reject["coils"][1] is True  # reject_diverter engaged
        assert plc_state_after_reject["holding_registers"][2] == 1  # rejected count == 1

        # 3 & 4 & 5. Simultaneous multi-device faults + scheduled recovery:
        #    - Scale starts unstable (gross=350.0 -> net=300.0) + one-shot MT-SICS 'ET' error
        #    - Modbus PLC refuses TCP connections (true OS ConnectionRefusedError) for 90ms
        #    - Label printer abruptly disconnects on first PRINT attempt
        harness.set_state("checkweigher", {"gross_weight": 350.0, "stable": False})
        await harness.inject_fault(
            FaultRuleConfig(
                id="scale-tx-err",
                device_id="checkweigher",
                kind="protocol_error",
                protocol_error_message="ET",
                max_triggers=1,
            )
        )
        await harness.inject_fault(
            FaultRuleConfig(
                id="plc-down",
                device_id="conveyor-plc",
                kind="connection_refused",
            )
        )
        await harness.inject_fault(
            FaultRuleConfig(
                id="printer-drop",
                device_id="label-printer",
                kind="disconnect",
                disconnect_phase="before_response",
                max_triggers=1,
            )
        )

        async def _recover_devices() -> None:
            await asyncio.sleep(0.06)
            harness.set_state("checkweigher", {"stable": True})
            await asyncio.sleep(0.10)
            await harness.remove_fault("plc-down")

        recovery_task = asyncio.create_task(_recover_devices())
        pkg3 = await controller.process_package("PKG-003", retries=8)
        await recovery_task

        # 6. Automated assertions verifying full recovery and fault observability
        assert pkg3.accepted is True
        assert pkg3.net_weight_g == 300.0
        assert pkg3.label_response == "OK LABEL=PKG-003:300.0g"

        final_plc = harness.get_state("conveyor-plc")
        assert final_plc["holding_registers"][0] == 3000  # 300.0 g in decigrams
        assert final_plc["holding_registers"][1] == 2  # 2 accepted packages
        assert final_plc["holding_registers"][2] == 1  # 1 rejected package
        assert harness.get_state("label-printer")["printed_count"] == 2

        harness.assert_fault_triggered("scale-tx-err", min_times=1)
        harness.assert_fault_triggered("plc-down", min_times=1)
        harness.assert_fault_triggered("printer-drop", min_times=1)
        assert controller.scale_retries >= 1
        assert controller.plc_retries >= 1
        assert controller.printer_retries >= 1

        return StationRunSummary(
            packages=(pkg1, pkg2, pkg3),
            plc_retries=controller.plc_retries,
            scale_retries=controller.scale_retries,
            printer_retries=controller.printer_retries,
            printed_labels=int(harness.get_state("label-printer")["printed_count"]),
        )


if __name__ == "__main__":
    summary = asyncio.run(run_reference_integration())
    print("Factory Station Reference Integration PASSED:")
    for pkg in summary.packages:
        print(f"  - {pkg}")
    print(
        f"Retries observed: plc={summary.plc_retries}, "
        f"scale={summary.scale_retries}, printer={summary.printer_retries}, "
        f"printed_labels={summary.printed_labels}"
    )
