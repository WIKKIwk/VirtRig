# Tutorial: Build Your First Protocol Adapter in 10 Minutes

This tutorial walks through implementing a brand-new virtual hardware protocol adapter—without modifying any file inside VirtRig's core engine.

We will build a minimal ASCII **barcode scanner** adapter (`barcode_scanner`) that supports `SCAN?`, `IDN?`, and `MODE <AUTO|MANUAL>`.

---

## Step 1: Implement `ProtocolAdapter`

Create `my_barcode_adapter.py`:

```python
from __future__ import annotations

from typing import Any

from virtrig.plugins import (
    ConnectionContext,
    DeviceStateStore,
    FaultRuleConfig,
    FramingConfig,
    ProtocolAdapter,
    ProtocolResponse,
)


class BarcodeScannerAdapter(ProtocolAdapter):
    """Minimal virtual ASCII barcode scanner."""

    protocol_name = "barcode_scanner"

    def __init__(self, options: dict[str, Any] | None = None) -> None:
        opts = options or {}
        self._model = str(opts.get("model", "SCAN-100"))

    def default_framing(self) -> FramingConfig:
        # Clients send CRLF-terminated ASCII lines.
        return FramingConfig(mode="delimiter", delimiter="\r\n")

    async def handle_frame(
        self,
        frame: bytes,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> ProtocolResponse:
        cmd = frame.decode("ascii", errors="replace").strip()

        if cmd == "IDN?":
            return ProtocolResponse(payload=f"MODEL {self._model}".encode("ascii"))

        if cmd == "SCAN?":
            barcode = str(state.get("next_barcode", "NO_READ"))
            return ProtocolResponse(payload=f"BARCODE {barcode}".encode("ascii"))

        if cmd.startswith("MODE "):
            mode = cmd.split(" ", 1)[1]
            if mode not in ("AUTO", "MANUAL"):
                return ProtocolResponse(payload=b"ERR INVALID_MODE")
            state.set("mode", mode, source="protocol")
            return ProtocolResponse(payload=f"OK MODE {mode}".encode("ascii"))

        return ProtocolResponse(payload=b"ERR UNKNOWN")

    async def build_protocol_fault(
        self,
        frame: bytes,
        rule: FaultRuleConfig,
        state: DeviceStateStore,
        context: ConnectionContext,
    ) -> ProtocolResponse | None:
        # Optional: return a realistic scanner error when kind="protocol_error" triggers.
        return ProtocolResponse(
            payload=(rule.protocol_error_message or "ERR DECODE_FAIL").encode("ascii")
        )


def create_barcode_scanner(options: dict[str, Any]) -> ProtocolAdapter:
    return BarcodeScannerAdapter(options)
```

Notice what VirtRig gives you automatically:
- Real `asyncio` TCP server & ephemeral port management.
- Stream framing (`\r\n` reassembly across fragmented TCP reads).
- Every fault model (`delay`, `timeout`, `drop_response`, `disconnect`, `partial_response`, `malformed_payload`, `protocol_error`, `unavailable`, `connection_refused`).
- Live state changes, event logging, and YAML scenario support.

---

## Step 2: Register and Verify with the Contract Test Suite

Create `test_barcode_adapter.py`:

```python
import asyncio

import pytest
from my_barcode_adapter import create_barcode_scanner

from virtrig import (
    AdapterContractCase,
    ComponentRegistry,
    DeviceConfig,
    verify_adapter_contract,
)


@pytest.mark.asyncio
async def test_barcode_scanner_contract() -> None:
    registry = ComponentRegistry.with_defaults()
    registry.register_protocol("barcode_scanner", create_barcode_scanner)

    async def exchange(host: str, port: int) -> bytes:
        reader, writer = await asyncio.open_connection(host, port)
        try:
            writer.write(b"SCAN?\r\n")
            await writer.drain()
            return await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=2.0)
        finally:
            writer.close()
            await writer.wait_closed()

    cfg = DeviceConfig(
        id="scanner-1",
        protocol="barcode_scanner",
        initial_state={"next_barcode": "0123456789012"},
    )

    await verify_adapter_contract(
        AdapterContractCase(
            device_config=cfg,
            registry=registry,
            exchange=exchange,
            validate_response=lambda raw: _assert_barcode(raw),
        )
    )


def _assert_barcode(raw: bytes) -> None:
    assert raw == b"BARCODE 0123456789012\r\n"
```

Run `uv run pytest test_barcode_adapter.py` (or `pytest test_barcode_adapter.py` inside an activated `.venv`) — `verify_adapter_contract` verifies real TCP communication, `delay`, `disconnect` + reconnect, true OS-level `connection_refused` + same-port recovery, and leak-free shutdown.

> **Tip (`state.reset()` safety):** If your adapter stores structured tables or default keys inside `state: DeviceStateStore`, re-initialize missing defaults lazily inside `handle_frame` so calling `state.reset()` between test cases leaves the device usable.

---

## Step 3: Package as an Auto-Discovered Plugin (Optional)

In your plugin package's `pyproject.toml`:

```toml
[project.entry-points."virtrig.protocols"]
barcode_scanner = "my_barcode_adapter:create_barcode_scanner"
```

Once installed, `virtrig plugins` lists `barcode_scanner` automatically and any YAML profile can declare `protocol: barcode_scanner`.
