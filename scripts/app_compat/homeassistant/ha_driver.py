"""Headless Home Assistant Core component driver for VirtRig compatibility tests.

Important execution-mode distinction:
    This driver executes unmodified Home Assistant Core (``homeassistant==2026.12.1``)
    and its real ``homeassistant.components.modbus`` integration via Home Assistant's
    official ``homeassistant.bootstrap.async_from_config_dict`` API in an isolated
    Python 3.14 process that has **zero** ``virtrig`` packages installed.

    It does **not** launch the full ``hass`` CLI HTTP/frontend/onboarding daemon,
    which requires ``home-assistant-frontend`` (~250 MB) and optional ``default_config``
    wheels (``numpy``, ``haffmpeg``, ``aiohasupervisor``) to avoid ``recovery_mode``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any

import yaml
from homeassistant import bootstrap, const, core, loader
from homeassistant.helpers import frame


def _emit(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload) + "\n")
    sys.stdout.flush()


async def _run(config_dir: Path) -> int:
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    config_file = config_dir / "configuration.yaml"
    config_dict = yaml.safe_load(config_file.read_text(encoding="utf-8")) or {}

    hass = core.HomeAssistant(str(config_dir))
    frame.async_setup(hass)
    loader.async_setup(hass)
    hass.config.skip_pip = True
    hass.config.skip_pip_packages = []

    try:
        result = await bootstrap.async_from_config_dict(config_dict, hass)
        if result is None:
            _emit({"event": "error", "error": "async_from_config_dict returned None"})
            return 1
        await hass.async_start()
        _emit(
            {
                "event": "ready",
                "version": const.__version__,
                "components": sorted(hass.config.components),
            }
        )

        loop = asyncio.get_running_loop()
        while True:
            raw = await loop.run_in_executor(None, sys.stdin.readline)
            if not raw:
                break
            req = json.loads(raw)
            cmd = req.get("cmd")
            if cmd == "states":
                states = {
                    st.entity_id: {
                        "state": st.state,
                        "last_updated": st.last_updated.isoformat(),
                    }
                    for st in hass.states.async_all()
                }
                _emit({"ok": True, "states": states})
            elif cmd == "call_service":
                await hass.services.async_call(
                    req["domain"],
                    req["service"],
                    req.get("data", {}),
                    blocking=True,
                )
                _emit({"ok": True})
            elif cmd == "shutdown":
                _emit({"ok": True})
                break
            else:
                _emit({"ok": False, "error": f"Unknown command: {cmd!r}"})
        return 0
    finally:
        await hass.async_stop()


def main() -> int:
    parser = argparse.ArgumentParser(description="Headless Home Assistant Core Modbus driver")
    parser.add_argument("--config", required=True, type=Path, help="Path to HA config directory")
    args = parser.parse_args()
    return asyncio.run(_run(args.config.resolve()))


if __name__ == "__main__":
    raise SystemExit(main())
