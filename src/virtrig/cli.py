"""Command-line interface for running, validating, and inspecting VirtRig simulations."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import signal
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from virtrig.config import EngineConfig
from virtrig.engine import SimulationEngine
from virtrig.observability import attach_event_logger, configure_logging
from virtrig.registry import ComponentRegistry


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="virtrig",
        description="VirtRig — Open-Source Hardware Integration Testing Platform",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # virtrig validate <config>
    p_validate = subparsers.add_parser("validate", help="Validate a YAML or JSON simulation file")
    p_validate.add_argument("config", help="Path to YAML or JSON configuration file")

    # virtrig plugins
    p_plugins = subparsers.add_parser(
        "plugins",
        help="List registered built-in and plugin components",
    )
    p_plugins.add_argument("--json", action="store_true", dest="as_json", help="Output as JSON")

    # virtrig run <config>
    p_run = subparsers.add_parser("run", help="Start virtual devices and listen for connections")
    p_run.add_argument("config", help="Path to YAML or JSON configuration file")
    p_run.add_argument("--scenario", default=None, help="Optional named scenario to run on startup")
    p_run.add_argument("--seed", type=int, default=None, help="Override deterministic RNG seed")
    p_run.add_argument("--log-level", default="INFO", help="Log level (DEBUG, INFO, WARNING)")
    p_run.add_argument("--json-logs", action="store_true", help="Emit structured JSON logs")
    p_run.add_argument(
        "--duration",
        type=float,
        default=None,
        help="Optional runtime limit in seconds (useful for scripts and CI smoke runs)",
    )

    # virtrig scenario <config> --name <scenario>
    p_scenario = subparsers.add_parser(
        "scenario",
        help="Start devices, execute a named scenario to completion, and print a report",
    )
    p_scenario.add_argument("config", help="Path to YAML or JSON configuration file")
    p_scenario.add_argument("--name", required=True, help="Scenario name defined in the config")
    p_scenario.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Override deterministic RNG seed",
    )
    p_scenario.add_argument("--log-level", default="INFO", help="Log level (DEBUG, INFO, WARNING)")
    p_scenario.add_argument("--json-logs", action="store_true", help="Emit structured JSON logs")

    return parser


def _cmd_validate(config_path: str) -> int:
    try:
        cfg = EngineConfig.from_file(config_path)
    except (OSError, ValueError, ValidationError) as exc:
        print(f"Validation failed: {exc}", file=sys.stderr)
        return 1

    print(
        f"Valid VirtRig config: {len(cfg.devices)} device(s), "
        f"{len(cfg.faults)} fault rule(s), {len(cfg.scenarios)} scenario(s), seed={cfg.seed}"
    )
    for dev in cfg.devices:
        framing_mode = dev.framing.mode if dev.framing is not None else "protocol-default"
        print(
            f"  - device={dev.id} protocol={dev.protocol} "
            f"transport={dev.transport.type}://{dev.transport.host}:{dev.transport.port} "
            f"framing={framing_mode}"
        )
    return 0


def _cmd_plugins(*, as_json: bool) -> int:
    registry = ComponentRegistry.with_defaults()
    registered = registry.list_registered()
    if as_json:
        print(json.dumps(registered, indent=2))
        return 0
    for category, items in registered.items():
        listing = ", ".join(items) if items else "(none)"
        print(f"{category}: {listing}")
    return 0


async def _run_engine_async(
    config_path: str,
    *,
    scenario_name: str | None,
    seed: int | None,
    log_level: str,
    json_logs: bool,
    duration: float | None,
    exit_after_scenario: bool,
) -> int:
    configure_logging(level=log_level, json_format=json_logs)
    cfg = EngineConfig.from_file(config_path)
    if seed is not None:
        cfg.seed = seed

    engine = SimulationEngine(cfg)
    attach_event_logger(engine.events)

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig_name in ("SIGINT", "SIGTERM"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            with contextlib.suppress(NotImplementedError, RuntimeError):
                loop.add_signal_handler(sig, stop_event.set)

    async with engine:
        for dev in engine.devices.all():
            print(f"READY {dev.device_id} -> {dev.address} (protocol={dev.protocol.protocol_name})")

        if scenario_name is not None:
            report = await engine.run_scenario(scenario_name)
            print(
                f"SCENARIO COMPLETED name={report.scenario_name} "
                f"steps={report.steps_executed} elapsed={report.elapsed_seconds:.3f}s"
            )
            if exit_after_scenario:
                return 0

        if duration is not None:
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(stop_event.wait(), timeout=duration)
        else:
            await stop_event.wait()

    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "validate":
        return _cmd_validate(args.config)
    if args.command == "plugins":
        return _cmd_plugins(as_json=args.as_json)
    if args.command == "run":
        try:
            return asyncio.run(
                _run_engine_async(
                    args.config,
                    scenario_name=args.scenario,
                    seed=args.seed,
                    log_level=args.log_level,
                    json_logs=args.json_logs,
                    duration=args.duration,
                    exit_after_scenario=False,
                )
            )
        except KeyboardInterrupt:
            return 0
        except (OSError, ValueError, KeyError, ValidationError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
    if args.command == "scenario":
        try:
            return asyncio.run(
                _run_engine_async(
                    args.config,
                    scenario_name=args.name,
                    seed=args.seed,
                    log_level=args.log_level,
                    json_logs=args.json_logs,
                    duration=None,
                    exit_after_scenario=True,
                )
            )
        except KeyboardInterrupt:
            return 0
        except (OSError, ValueError, KeyError, ValidationError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
