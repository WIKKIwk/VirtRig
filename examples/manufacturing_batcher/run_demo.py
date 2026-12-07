"""End-to-end runner executing the independent ManufacturingBatchController against VirtRig."""

from __future__ import annotations

import asyncio
from pathlib import Path

from examples.manufacturing_batcher.batcher_app import (
    BatchWorkOrder,
    ManufacturingBatchController,
    verify_business_invariants,
)
from virtrig import FaultRuleConfig, SimulationHarness

PROFILE_PATH = Path(__file__).parent / "line_profile.yaml"

SYNTHETIC_ORDERS: list[BatchWorkOrder] = [
    BatchWorkOrder(
        order_id="WO-2026-001",
        batch_seq=1,
        material_code="RESIN-A",
        target_grams=250.0,
        tolerance_grams=2.5,
        mixer_rpm=1200,
    ),
    BatchWorkOrder(
        order_id="WO-2026-002",
        batch_seq=2,
        material_code="HARDENER-B",
        target_grams=120.0,
        tolerance_grams=1.5,
        mixer_rpm=1500,
    ),
    BatchWorkOrder(
        order_id="WO-2026-003",
        batch_seq=3,
        material_code="PIGMENT-C",
        target_grams=75.0,
        tolerance_grams=1.0,
        mixer_rpm=900,
    ),
]


async def run_manufacturing_demo() -> dict[str, object]:
    """Run 3 synthetic work orders through injected faults and assert all business invariants."""
    async with SimulationHarness(PROFILE_PATH) as harness:
        controller = ManufacturingBatchController(
            scale_addr=harness.get_address("batch-scale"),
            plc_addr=harness.get_address("hopper-plc"),
            mixer_addr=harness.get_address("mixer-rtu"),
            max_retries=6,
            base_backoff_s=0.02,
        )

        async def _simulate_material_flow(order: BatchWorkOrder) -> None:
            # Material pours onto the scale (with slight realistic synthetic variance)
            current_gross = float(harness.get_state("batch-scale").get("gross_weight", 0.0))
            dispensed = order.target_grams + (0.25 if order.batch_seq % 2 == 1 else -0.20)
            harness.set_state(
                "batch-scale",
                {"gross_weight": current_gross + dispensed, "stable": True},
            )

            # Inject distinct real-world communication failures per batch:
            if order.batch_seq == 1:
                # Batch 1: Scale returns ET transmission error once before recovering
                await harness.inject_fault(
                    FaultRuleConfig(
                        id="scale-et-once",
                        device_id="batch-scale",
                        kind="protocol_error",
                        match_payload=r"^S$",
                        max_triggers=1,
                    )
                )
            elif order.batch_seq == 2:
                # Batch 2: Abrupt disconnect AFTER PLC commits atomic FC 0x10 write!
                # Forces controller retry to hit the PLC sequence fence and reconcile
                # WITHOUT double-dispensing or double-counting TOTAL_COMPLETED_BATCHES.
                await harness.inject_fault(
                    FaultRuleConfig(
                        id="plc-drop-after-commit",
                        device_id="hopper-plc",
                        kind="drop_response",
                        match_hex="011000000005",  # unit 1, FC 0x10, addr 0, qty 5
                        max_triggers=1,
                    )
                )
            elif order.batch_seq == 3:
                # Batch 3: Mixer RTU returns Server Device Busy (0x06) once before accepting
                await harness.inject_fault(
                    FaultRuleConfig(
                        id="mixer-busy-once",
                        device_id="mixer-rtu",
                        kind="protocol_error",
                        protocol_error_code=6,
                        max_triggers=1,
                    )
                )

        # Execute all 3 synthetic work orders (including a temporary PLC outage before Batch 3)
        for order in SYNTHETIC_ORDERS:
            if order.batch_seq == 3:
                await harness.set_refusing_connections("hopper-plc", True)
                await asyncio.sleep(0.03)
                await harness.set_refusing_connections("hopper-plc", False)
            await controller.execute_batch(order, on_valve_opened=_simulate_material_flow)

        # Duplicate work-order submission test: re-submitting WO-2026-002 must be a no-op!
        dup_result = await controller.execute_batch(
            SYNTHETIC_ORDERS[1], on_valve_opened=_simulate_material_flow
        )
        assert dup_result.order_id == "WO-2026-002"
        assert controller.ledger.duplicate_rejections == 1

        # Verify all 6 business invariants across application ledger, PLC, and mixer
        final_snap = await controller.read_hardware_snapshot()
        verify_business_invariants(controller.ledger, final_snap, SYNTHETIC_ORDERS)

        return {
            "committed_batches": len(controller.ledger.records),
            "reconciled_after_commit_drop": any(
                r.reconciled_after_disconnect for r in controller.ledger.records
            ),
            "duplicate_rejections": controller.ledger.duplicate_rejections,
            "total_retries": controller.ledger.total_retries,
            "plc_total_completed": final_snap.plc_total_completed,
            "plc_last_dispensed_grams": round(final_snap.plc_last_dispensed_grams, 2),
            "mixer_last_seq": final_snap.mixer_last_seq,
        }


def main() -> None:
    summary = asyncio.run(run_manufacturing_demo())
    print("Manufacturing batcher demo PASSED all business invariants:")
    for key, val in summary.items():
        print(f"  {key}: {val}")


if __name__ == "__main__":
    main()
