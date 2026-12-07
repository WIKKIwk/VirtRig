"""Automated tests for the independent manufacturing batching integration example."""

from __future__ import annotations

import ast
from pathlib import Path

from examples.manufacturing_batcher.run_demo import run_manufacturing_demo


def test_manufacturing_batcher_app_has_zero_virtrig_imports() -> None:
    """Verify the manufacturing application itself is completely decoupled from VirtRig."""
    app_path = (
        Path(__file__).parent.parent / "examples" / "manufacturing_batcher" / "batcher_app.py"
    )
    tree = ast.parse(app_path.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert "virtrig" not in imported


async def test_manufacturing_batcher_end_to_end_faults_dedup_and_invariants() -> None:
    """Execute full 3-batch synthetic workflow with faults, commit-drop dedup, and invariants."""
    summary = await run_manufacturing_demo()
    assert summary["committed_batches"] == 3
    assert summary["reconciled_after_commit_drop"] is True
    assert summary["duplicate_rejections"] == 1
    assert int(str(summary["total_retries"])) >= 3
    assert summary["plc_total_completed"] == 3
    assert summary["mixer_last_seq"] == 3
