"""Command-line interface for running, validating, and inspecting VirtRig simulations."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import signal
import sys
from collections.abc import Sequence
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from virtrig import __version__
from virtrig._cleanup import cleanup_on_exit
from virtrig.config import DeviceConfig, EngineConfig, TransportConfig

if TYPE_CHECKING:
    from virtrig.printing.media import MediaConfig
from virtrig.engine import SimulationEngine
from virtrig.hardware import diagnose_host_hardware, load_hardware_catalog
from virtrig.observability import attach_event_logger, configure_logging
from virtrig.recording import (
    DEFAULT_MAX_FILE_BYTES,
    DEFAULT_MAX_RECORDS,
    RedactionRule,
    TrafficRecorder,
    import_candump_log,
    import_tshark_json,
)
from virtrig.registry import ComponentRegistry
from virtrig.scenarios import ScenarioAssertionError
from virtrig.templates import STARTER_PROFILES


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="virtrig",
        description="VirtRig — Open-Source Hardware Integration Testing Platform",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # virtrig init <protocol>
    p_init = subparsers.add_parser(
        "init",
        help="Write a starter YAML device profile to the current directory",
    )
    p_init.add_argument(
        "protocol",
        choices=sorted(STARTER_PROFILES),
        help="Device protocol template to scaffold",
    )
    p_init.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output YAML file path (defaults to <protocol>.yaml)",
    )
    p_init.add_argument(
        "--force",
        action="store_true",
        help="Overwrite output file if it already exists",
    )

    # virtrig validate <config>
    p_validate = subparsers.add_parser("validate", help="Validate a YAML or JSON simulation file")
    p_validate.add_argument("config", help="Path to YAML or JSON configuration file")

    # virtrig plugins
    p_plugins = subparsers.add_parser(
        "plugins",
        help="List registered built-in and plugin components",
    )
    p_plugins.add_argument("--json", action="store_true", dest="as_json", help="Output as JSON")

    # virtrig hardware {list,doctor,show}
    p_hw = subparsers.add_parser(
        "hardware",
        help="Discover virtual hardware solutions and inspect host OS capabilities (read-only)",
    )
    hw_sub = p_hw.add_subparsers(dest="hw_command", required=True)

    p_hw_list = hw_sub.add_parser(
        "list",
        help="List cataloged virtual hardware solutions from VirtRig's Knowledge Base",
    )
    p_hw_list.add_argument(
        "--category",
        default=None,
        choices=[
            "serial",
            "usb",
            "network",
            "bluetooth",
            "hid",
            "can",
            "gpio_i2c_spi",
            "industrial",
        ],
        help="Filter by hardware category",
    )
    p_hw_list.add_argument(
        "--platform",
        default=None,
        choices=["linux", "macos", "windows"],
        help="Filter by supported operating system",
    )
    p_hw_list.add_argument(
        "--level",
        default=None,
        choices=["L1", "L2", "L3"],
        help="Filter by supported capability level (L1=path, L2=OS enum, L3=metadata+lifecycle)",
    )
    p_hw_list.add_argument("--json", action="store_true", dest="as_json", help="Output as JSON")

    p_hw_doctor = hw_sub.add_parser(
        "doctor",
        help="Run read-only OS capability checks for built-in and optional hardware providers",
    )
    p_hw_doctor.add_argument("--json", action="store_true", dest="as_json", help="Output as JSON")

    p_hw_show = hw_sub.add_parser(
        "show",
        help="Show verified details, privileges, and test procedure for a cataloged solution",
    )
    p_hw_show.add_argument("solution_id", help="Solution ID from `virtrig hardware list`")
    p_hw_show.add_argument("--json", action="store_true", dest="as_json", help="Output as JSON")

    # virtrig printing {doctor,ipp,thermal,render}
    p_print = subparsers.add_parser(
        "printing",
        help="Inspect printing capabilities, run virtual printers, or render thermal files",
    )
    print_sub = p_print.add_subparsers(dest="print_command", required=True)

    p_print_doc = print_sub.add_parser(
        "doctor",
        help="Read-only check of VirtRig printing extras and host OS CUPS/IPP capabilities",
    )
    p_print_doc.add_argument("--json", action="store_true", dest="as_json", help="Output as JSON")

    p_print_ipp = print_sub.add_parser(
        "ipp",
        help="Start a loopback-only virtual IPP printer (CUPS or cross-platform builtin server)",
    )
    p_print_ipp.add_argument(
        "--backend",
        choices=["cups", "builtin"],
        default="cups",
        help=(
            "IPP server backend: 'cups' (upstream CUPS ippeveprinter, default) or 'builtin' "
            "(native cross-platform RFC 8010/8011 VirtualIppServer, no CUPS required)"
        ),
    )
    p_print_ipp.add_argument(
        "--name",
        default="VirtRig-IPP-Printer",
        help="Printer name (default: VirtRig-IPP-Printer)",
    )
    p_print_ipp.add_argument(
        "--host",
        default="127.0.0.1",
        help="Loopback bind host (default: 127.0.0.1; non-loopback addresses are rejected)",
    )
    p_print_ipp.add_argument(
        "--port",
        type=int,
        default=0,
        help="Unprivileged loopback TCP port (0 = ephemeral, or >= 1024)",
    )
    p_print_ipp.add_argument(
        "--media",
        default="a4",
        choices=["a4", "a5", "letter", "legal"],
        help="Default sheet media preset (default: a4)",
    )
    p_print_ipp.add_argument(
        "--width-mm",
        type=float,
        default=None,
        help="Optional custom sheet width in millimeters (requires --height-mm)",
    )
    p_print_ipp.add_argument(
        "--height-mm",
        type=float,
        default=None,
        help="Optional custom sheet height in millimeters (requires --width-mm)",
    )
    p_print_ipp.add_argument(
        "--dpi",
        type=int,
        default=150,
        help="Rendered PNG resolution in DPI (72..600, default: 150)",
    )
    p_print_ipp.add_argument(
        "--max-queued-jobs",
        type=int,
        default=16,
        help="Maximum queued IPP jobs for --backend builtin (1..256, default: 16)",
    )
    p_print_ipp.add_argument(
        "--max-documents-per-job",
        type=int,
        default=16,
        help="Maximum documents per multi-doc IPP job for --backend builtin (1..64, default: 16)",
    )
    p_print_ipp.add_argument(
        "--max-job-bytes",
        type=int,
        default=None,
        help="Optional maximum submitted job/document payload size in bytes (1024..33554432)",
    )
    p_print_ipp.add_argument(
        "--max-pages-per-job",
        type=int,
        default=None,
        help="Optional maximum rendered pages per IPP job (1..200)",
    )
    p_print_ipp.add_argument(
        "--max-render-seconds",
        type=float,
        default=None,
        help="Optional per-document rendering timeout in seconds (0.5..120.0)",
    )
    p_print_ipp.add_argument(
        "--isolate-render",
        action=argparse.BooleanOptionalAction,
        default=True,
        help=(
            "Isolate PDF/image rendering in bounded worker subprocesses "
            "(default: enabled; use --no-isolate-render for in-process rendering)"
        ),
    )
    p_print_ipp.add_argument(
        "--monochrome",
        action="store_true",
        help="Advertise monochrome-only output (disables color rendering)",
    )
    p_print_ipp.add_argument(
        "-o",
        "--out-dir",
        default=None,
        help="Optional directory to automatically export completed IPP jobs (PNG + metadata)",
    )
    p_print_ipp.add_argument(
        "--inspector",
        action="store_true",
        help="Also start optional read-only loopback PrintJobInspectorServer",
    )
    p_print_ipp.add_argument(
        "--inspector-port",
        type=int,
        default=0,
        help="Loopback port for read-only PrintJobInspectorServer (default: 0 = ephemeral)",
    )
    p_print_ipp.add_argument(
        "--register-cups-queue",
        default=None,
        help=(
            "Opt-in: register a temporary driverless CUPS queue (-m everywhere) and "
            "automatically remove it on exit (disposable/authorized environments only)"
        ),
    )
    p_print_ipp.add_argument(
        "--duration",
        type=float,
        default=None,
        help="Optional run duration in seconds before clean shutdown",
    )

    def _add_thermal_media_args(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "--protocol",
            choices=["zpl", "escpos", "tspl"],
            default="zpl",
            help="Thermal printer command language: zpl, escpos, or tspl (default: zpl)",
        )
        sub.add_argument(
            "--media",
            default=None,
            help=(
                "Standard media preset name (e.g. 50x70, 70x100, 100x150, 4x6in, 2x1in, "
                "receipt_80mm). Defaults to 50x70 for zpl/tspl and receipt_80mm for escpos."
            ),
        )
        sub.add_argument(
            "--width-mm",
            type=float,
            default=None,
            help="Custom physical media width in millimeters (requires --height-mm)",
        )
        sub.add_argument(
            "--height-mm",
            type=float,
            default=None,
            help="Custom physical media height in millimeters (requires --width-mm)",
        )
        sub.add_argument(
            "--dpi",
            type=int,
            default=203,
            help="Nominal printer resolution in DPI (72..1200, default: 203)",
        )
        sub.add_argument(
            "--dpmm",
            type=float,
            default=None,
            help="Exact metric dots/mm (e.g. 8, 12, 24); overrides --dpi when set",
        )
        sub.add_argument(
            "--orientation",
            choices=["portrait", "landscape"],
            default="portrait",
            help="Physical media orientation (default: portrait)",
        )
        sub.add_argument(
            "--pdf",
            action="store_true",
            help="Also generate physical-dimension PDF output alongside PNG",
        )
        sub.add_argument(
            "--svg",
            action="store_true",
            help="Also generate SVG output alongside PNG",
        )
        sub.add_argument(
            "--max-job-bytes",
            type=int,
            default=None,
            help="Optional maximum raw job payload size in bytes (1024..33554432)",
        )

    p_print_thermal = print_sub.add_parser(
        "thermal",
        help="Start a loopback TCP virtual thermal printer (ZPL II, ESC/POS, or TSPL/TSPL2)",
    )
    _add_thermal_media_args(p_print_thermal)
    p_print_thermal.add_argument(
        "--name",
        default=None,
        help="Virtual printer device ID (default: virtual-zpl, virtual-escpos, or virtual-tspl)",
    )
    p_print_thermal.add_argument(
        "--host",
        default="127.0.0.1",
        help="TCP bind address (default: 127.0.0.1 loopback-only)",
    )
    p_print_thermal.add_argument(
        "--port",
        type=int,
        default=0,
        help="TCP port to listen on (0 = ephemeral, or e.g. 9100)",
    )
    p_print_thermal.add_argument(
        "-o",
        "--out-dir",
        default=None,
        help="Optional directory to automatically export rendered job files",
    )
    p_print_thermal.add_argument(
        "--inspector",
        action="store_true",
        help="Also start optional read-only loopback PrintJobInspectorServer",
    )
    p_print_thermal.add_argument(
        "--inspector-port",
        type=int,
        default=0,
        help="Loopback port for read-only PrintJobInspectorServer (default: 0 = ephemeral)",
    )
    p_print_thermal.add_argument(
        "--duration",
        type=float,
        default=None,
        help="Optional run duration in seconds before clean shutdown",
    )

    p_print_render = print_sub.add_parser(
        "render",
        help="Render a raw ZPL II, ESC/POS, or TSPL/TSPL2 file offline to PNG/PDF/SVG",
    )
    p_print_render.add_argument(
        "input",
        help="Path to raw ZPL II, ESC/POS, or TSPL command file (or '-' to read stdin)",
    )
    _add_thermal_media_args(p_print_render)
    p_print_render.add_argument(
        "-o",
        "--out-dir",
        default=None,
        help="Optional directory to write rendered page files (page_001.png, .pdf, .svg)",
    )
    p_print_render.add_argument(
        "--decode-barcodes",
        action="store_true",
        help="Independently decode barcodes/QR/DataMatrix from rendered PNGs via zxing-cpp",
    )
    p_print_render.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON summary (dimensions, diagnostics, barcodes, exported files)",
    )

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
    p_run.add_argument(
        "--record",
        default=None,
        help="Write a JSONL trace of simulated-device traffic and events to this file",
    )
    p_run.add_argument(
        "--redact",
        action="append",
        default=[],
        help="Regex pattern to redact from recorded frames and event metadata (repeatable)",
    )
    p_run.add_argument(
        "--record-max-records",
        type=int,
        default=DEFAULT_MAX_RECORDS,
        help=f"Maximum JSONL records written for --record (default: {DEFAULT_MAX_RECORDS})",
    )
    p_run.add_argument(
        "--record-max-bytes",
        type=int,
        default=DEFAULT_MAX_FILE_BYTES,
        help=f"Maximum trace size in bytes for --record (default: {DEFAULT_MAX_FILE_BYTES})",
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
    p_scenario.add_argument(
        "--record",
        default=None,
        help="Write a JSONL trace of simulated-device traffic and events to this file",
    )
    p_scenario.add_argument(
        "--redact",
        action="append",
        default=[],
        help="Regex pattern to redact from recorded frames and event metadata (repeatable)",
    )
    p_scenario.add_argument(
        "--record-max-records",
        type=int,
        default=DEFAULT_MAX_RECORDS,
        help=f"Maximum JSONL records written for --record (default: {DEFAULT_MAX_RECORDS})",
    )
    p_scenario.add_argument(
        "--record-max-bytes",
        type=int,
        default=DEFAULT_MAX_FILE_BYTES,
        help=f"Maximum trace size in bytes for --record (default: {DEFAULT_MAX_FILE_BYTES})",
    )

    p_import = subparsers.add_parser(
        "import-trace",
        help="Convert an authorized tshark or candump capture into VirtRig JSONL format",
    )
    p_import.add_argument("input", help="Path to authorized capture file")
    p_import.add_argument("--format", choices=("tshark", "candump"), default="tshark")
    p_import.add_argument("--device-port", type=int, help="Device TCP port (required for tshark)")
    for direction in ("request", "response"):
        p_import.add_argument(
            f"--{direction}-id",
            action="append",
            type=lambda value: int(value, 16),
            help=f"Hex CAN {direction} ID (repeatable, required for candump)",
        )
    p_import.add_argument(
        "-o",
        "--output",
        required=True,
        help="Output VirtRig JSON Lines (.jsonl) trace file path",
    )
    p_import.add_argument(
        "--device-id",
        default="imported-device",
        help="Device identifier to assign in imported JSONL records",
    )
    p_import.add_argument(
        "--redact",
        action="append",
        default=[],
        help="Regex pattern to redact from imported frame payloads (repeatable)",
    )
    p_import.add_argument(
        "--max-records",
        type=int,
        default=DEFAULT_MAX_RECORDS,
        help=f"Maximum JSONL records to write (default: {DEFAULT_MAX_RECORDS})",
    )

    return parser


def _cmd_init(protocol: str, output: str | None, *, force: bool) -> int:
    target = Path(output) if output is not None else Path(f"{protocol}.yaml")
    if target.exists() and not force:
        print(
            f"Refusing to overwrite existing file {target} (use --force to overwrite)",
            file=sys.stderr,
        )
        return 1
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(STARTER_PROFILES[protocol], encoding="utf-8")
    print(f"Created starter {protocol} profile at {target}")
    print(f"Next steps:\n  virtrig validate {target}\n  virtrig run {target}")
    return 0


def _format_transport_summary(
    transport_type: str,
    host: str,
    port: int,
    options: dict[str, object],
) -> str:
    if transport_type == "pty":
        symlink = options.get("symlink")
        base = f"pty (symlink={symlink})" if symlink else "pty (auto)"
        if sys.platform == "win32":
            return f"{base} [POSIX-only: requires Linux/macOS]"
        return base
    if transport_type == "serial":
        port_name = options.get("port", "<missing>")
        baud = options.get("baudrate", 115200)
        return f"serial://{port_name} ({baud} baud)"
    if transport_type == "socketcan":
        iface = options.get("interface", "<missing>")
        suffix = " [Linux-only: requires AF_CAN]" if sys.platform != "linux" else ""
        return f"socketcan://{iface}{suffix}"
    return f"{transport_type}://{host}:{port}"


def _cmd_validate(config_path: str) -> int:
    try:
        cfg = EngineConfig.from_file(config_path)
        registry = ComponentRegistry.with_defaults()
        known_transports = set(registry.list_registered()["transports"])
        resolved_framings: dict[str, str] = {}
        for dev in cfg.devices:
            protocol = registry.create_protocol(dev.protocol, dev.protocol_options)
            if dev.protocol == "ipp_server":
                from virtrig.printing.ipp_adapter import validate_ipp_server_transport

                validate_ipp_server_transport(
                    dev.id,
                    dev.transport.type,
                    dev.transport.host,
                    dev.transport.port,
                )
            framing_cfg = dev.framing if dev.framing is not None else protocol.default_framing()
            framer = registry.create_framer(framing_cfg)
            if dev.transport.type not in known_transports:
                known = ", ".join(sorted(known_transports)) or "(none)"
                raise KeyError(
                    f"Unknown transport {dev.transport.type!r}. Registered transports: {known}"
                )
            if dev.transport.type in ("serial", "socketcan"):
                registry.create_transport(dev.id, dev.transport, framer, None, dev.available)
            elif dev.transport.type == "pty":
                symlink = dev.transport.options.get("symlink")
                if symlink is not None and (not isinstance(symlink, str) or not symlink.strip()):
                    raise ValueError(
                        f"{dev.id}: pty option 'symlink' must be a non-empty string when provided"
                    )
            resolved_framings[dev.id] = (
                dev.framing.mode if dev.framing is not None else f"{framing_cfg.mode} (default)"
            )
    except (OSError, ValueError, KeyError, RuntimeError, ValidationError) as exc:
        print(f"Validation failed: {exc}", file=sys.stderr)
        return 1

    print(
        f"Valid VirtRig config: {len(cfg.devices)} device(s), "
        f"{len(cfg.faults)} fault rule(s), {len(cfg.scenarios)} scenario(s), seed={cfg.seed}"
    )
    for dev in cfg.devices:
        transport_desc = _format_transport_summary(
            dev.transport.type,
            dev.transport.host,
            dev.transport.port,
            dev.transport.options,
        )
        print(
            f"  - device={dev.id} protocol={dev.protocol} "
            f"transport={transport_desc} "
            f"framing={resolved_framings[dev.id]}"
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


def _cmd_hardware_list(
    *,
    category: str | None,
    platform_name: str | None,
    capability_level: str | None = None,
    as_json: bool,
) -> int:
    catalog = load_hardware_catalog()
    entries = catalog.filter(
        category=category,
        platform=platform_name,
        capability_level=capability_level,
    )
    if as_json:
        print(json.dumps([e.model_dump() for e in entries], indent=2))
        return 0
    if not entries:
        print("No matching virtual hardware solutions found.")
        return 0
    print(
        f"VirtRig Virtual Hardware Catalog ({len(entries)} solution(s), "
        f"schema {catalog.schema_version}, audited {catalog.last_verified}):"
    )
    for entry in entries:
        plats = ",".join(entry.platforms)
        levels = ",".join(entry.capability_levels) if entry.capability_levels else "-"
        print(
            f"  - {entry.id:24s} [{entry.verification_status:18s}] "
            f"lvl={levels:8s} cat={entry.category:12s} os={plats:20s} priv={entry.privileges}"
        )
    return 0


def _cmd_hardware_doctor(*, as_json: bool) -> int:
    report = diagnose_host_hardware()
    if as_json:
        print(json.dumps(report.model_dump(), indent=2))
        return 0
    print(
        f"VirtRig Hardware Doctor — platform={report.platform} "
        f"python={report.python_version} ({report.os_release})"
    )
    for prov in report.providers:
        kind = "built-in" if prov.built_in else "external"
        levels = ",".join(prov.capability_levels) if prov.capability_levels else "-"
        print(
            f"  [{prov.status:23s}] {prov.id:24s} ({kind}, {prov.category}, lvl={levels}): "
            f"{prov.summary}"
        )
        if prov.unsupported_capabilities:
            print(f"      unsupported: {', '.join(prov.unsupported_capabilities)}")
        if prov.setup_hint:
            print(f"      hint: {prov.setup_hint}")
    return 0


def _cmd_hardware_show(solution_id: str, *, as_json: bool) -> int:
    catalog = load_hardware_catalog()
    try:
        entry = catalog.by_id(solution_id)
    except KeyError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if as_json:
        print(json.dumps(entry.model_dump(), indent=2))
        return 0
    levels = ", ".join(entry.capability_levels) if entry.capability_levels else "(none)"
    deps = ", ".join(entry.required_dependencies) if entry.required_dependencies else "(none)"
    print(f"{entry.name} ({entry.id})")
    print(f"  Category:      {entry.category}")
    print(f"  Status:        {entry.verification_status} (verified {entry.last_verified})")
    print(f"  Levels:        {levels}")
    print(f"  Platforms:     {', '.join(entry.platforms)}")
    print(f"  Interfaces:    {', '.join(entry.interfaces)}")
    print(f"  Upstream:      {entry.upstream_implementation}")
    print(f"  Version:       {entry.latest_version}")
    print(f"  Dependencies:  {deps}")
    print(f"  License:       {entry.license}")
    print(f"  Redist:        {entry.redistribution_restrictions}")
    print(f"  Privileges:    {entry.privileges} (signing: {entry.driver_signing})")
    print(f"  OS Enum:       {'yes' if entry.os_enumeration else 'no'}")
    print(f"  Source:        {entry.source_url}")
    print(f"  Integration:   {entry.virtrig_integration}")
    print(f"  Install:       {entry.install_instructions}")
    print(f"  Detection:     {entry.detection_procedure}")
    print(f"  Evidence:      {entry.independent_test_evidence}")
    print("  Capabilities:")
    for cap in entry.capabilities:
        print(f"    - {cap}")
    print("  Limitations:")
    for lim in entry.limitations:
        print(f"    - {lim}")
    print(f"  Test:          {entry.test_procedure}")
    return 0


def _finish_recording(recorder: TrafficRecorder) -> None:
    recorder.close()
    print(
        f"RECORDED {recorder.record_count} event(s) to {recorder.output_path} "
        f"(redacted={recorder.redacted_count}, dropped={recorder.dropped_count})",
        flush=True,
    )


async def _run_engine_async(
    config_path: str,
    *,
    scenario_name: str | None,
    seed: int | None,
    log_level: str,
    json_logs: bool,
    duration: float | None,
    exit_after_scenario: bool,
    record_path: str | None = None,
    redact_patterns: Sequence[str] = (),
    record_max_records: int = DEFAULT_MAX_RECORDS,
    record_max_bytes: int = DEFAULT_MAX_FILE_BYTES,
) -> int:
    if duration is not None and duration < 0:
        raise ValueError("--duration must be >= 0")

    configure_logging(level=log_level, json_format=json_logs)
    cfg = EngineConfig.from_file(config_path)
    if seed is not None:
        cfg.seed = seed

    engine = SimulationEngine(cfg)
    loop = asyncio.get_running_loop()
    with contextlib.ExitStack() as cleanup:
        cleanup.enter_context(cleanup_on_exit(attach_event_logger(engine.events)))
        if record_path is not None:
            rules = [RedactionRule(pattern=pat) for pat in redact_patterns]
            recorder = TrafficRecorder(
                engine.events,
                record_path,
                redaction_rules=rules,
                max_records=record_max_records,
                max_file_bytes=record_max_bytes,
            ).start()
            cleanup.enter_context(cleanup_on_exit(partial(_finish_recording, recorder)))

        stop_event = asyncio.Event()
        for sig_name in ("SIGINT", "SIGTERM"):
            sig = getattr(signal, sig_name, None)
            if sig is not None:
                try:
                    loop.add_signal_handler(sig, stop_event.set)
                except (NotImplementedError, RuntimeError):
                    continue
                cleanup.enter_context(cleanup_on_exit(partial(loop.remove_signal_handler, sig)))

        async with engine:
            for dev in engine.devices.all():
                print(
                    f"READY {dev.device_id} -> {dev.address} "
                    f"(protocol={dev.protocol.protocol_name})",
                    flush=True,
                )

            if scenario_name is not None:
                report = await engine.run_scenario(scenario_name)
                print(
                    f"SCENARIO COMPLETED name={report.scenario_name} "
                    f"steps={report.steps_executed} elapsed={report.elapsed_seconds:.3f}s",
                    flush=True,
                )
                if exit_after_scenario:
                    return 0

            if duration is not None:
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(stop_event.wait(), timeout=duration)
            else:
                await stop_event.wait()

    return 0


def _cmd_printing_doctor(*, as_json: bool) -> int:
    from virtrig.printing.os_integration import detect_os_printing_capabilities

    caps = detect_os_printing_capabilities()
    if as_json:
        print(json.dumps(caps.to_dict(), indent=2))
        return 0

    print(f"VirtRig Printing Doctor (platform={caps.platform})")
    thermal_st = "installed" if caps.has_thermal_extra else "missing"
    ipp_st = "installed" if caps.has_ipp_render_extra else "missing"
    print(f"  virtrig[printing] (ZPL/ESC-POS/TSPL): {thermal_st}")
    print(f"  virtrig[printing-ipp] (PDF/IPP): {ipp_st}")
    builtin_ipp = (
        "ready (cross-platform; `virtrig printing ipp --backend builtin`)"
        if caps.has_ipp_render_extra
        else 'missing optional extra (`pip install "virtrig[printing-ipp]"`)'
    )
    print(f"  builtin IPP server (VirtualIppServer): {builtin_ipp}")
    ipp_bin = caps.ippeveprinter_path or "not found"
    cups_ver = caps.cups_version or "n/a"
    print(f"  ippeveprinter: {ipp_bin} ({cups_ver})")
    print(f"  ipptool / ippfind: {caps.ipptool_path or 'none'} / {caps.ippfind_path or 'none'}")
    print(
        f"  CUPS scheduler: {'running' if caps.cups_scheduler_running else 'stopped/unavailable'} "
        f"(queues={len(caps.existing_queues)}, default={caps.default_queue or 'none'})"
    )
    print(f"  Capability hint: {caps.max_local_capability_hint}")
    return 0


def _cmd_printing_ipp(
    *,
    backend: str = "cups",
    printer_name: str,
    host: str = "127.0.0.1",
    port: int,
    default_media: str,
    width_mm: float | None = None,
    height_mm: float | None = None,
    render_dpi: int,
    max_queued_jobs: int = 16,
    max_documents_per_job: int = 16,
    max_job_bytes: int | None = None,
    max_pages_per_job: int | None = None,
    max_render_seconds: float | None = None,
    isolate_render: bool = True,
    monochrome: bool = False,
    out_dir: str | None = None,
    enable_inspector: bool,
    inspector_port: int,
    register_cups_queue: str | None,
    duration: float | None,
) -> int:
    import threading
    import time

    from virtrig.printing import (
        CupsQueueManager,
        IppPrinterConfig,
        IppServerConfig,
        MediaConfig,
        MediaType,
        PrintJobInspectorServer,
        PrintJobStore,
        SecurityLimits,
        VirtualIppPrinter,
        VirtualIppServer,
        format_os_registration_instructions,
    )
    from virtrig.printing.document_renderer import require_ipp_render_extras

    if duration is not None and duration < 0:
        print("Invalid IPP printer configuration: --duration must be >= 0", file=sys.stderr)
        return 1
    if not (0 <= inspector_port <= 65535):
        print(
            "Invalid IPP printer configuration: --inspector-port must be between 0 and 65535",
            file=sys.stderr,
        )
        return 1
    if (width_mm is None) != (height_mm is None):
        print(
            "Invalid IPP printer configuration: specify both --width-mm and --height-mm "
            "together for custom paper sizes.",
            file=sys.stderr,
        )
        return 1
    if host not in ("127.0.0.1", "localhost", "::1"):
        print(
            "Invalid IPP printer configuration: --host only allows loopback addresses "
            "('127.0.0.1', 'localhost', '::1'); non-loopback network exposure is disallowed.",
            file=sys.stderr,
        )
        return 1

    try:
        limit_kwargs: dict[str, Any] = {}
        if max_job_bytes is not None:
            limit_kwargs["max_job_bytes"] = max_job_bytes
        if max_pages_per_job is not None:
            limit_kwargs["max_pages_per_job"] = max_pages_per_job
        if max_render_seconds is not None:
            limit_kwargs["max_render_seconds"] = max_render_seconds
        limits = SecurityLimits(**limit_kwargs)

        custom_media_tuple: tuple[MediaConfig, ...] = ()
        if width_mm is not None and height_mm is not None:
            custom_media_tuple = (
                MediaConfig(
                    name=f"custom_{width_mm:g}x{height_mm:g}mm",
                    width_mm=width_mm,
                    height_mm=height_mm,
                    dpi=render_dpi,
                    media_type=MediaType.SHEET,
                ),
            )

        if backend == "builtin":
            effective_default = "custom" if custom_media_tuple else default_media
            srv_cfg = IppServerConfig(
                printer_name=printer_name,
                host=host,
                port=port,
                default_media=effective_default,
                custom_media=custom_media_tuple,
                render_dpi=render_dpi,
                color_supported=not monochrome,
                max_queued_jobs=max_queued_jobs,
                max_documents_per_job=max_documents_per_job,
                isolate_render_process=isolate_render,
                limits=limits,
            )
            require_ipp_render_extras()
        else:
            cups_cfg = IppPrinterConfig(
                printer_name=printer_name,
                port=port,
                default_media=default_media,
                custom_media=custom_media_tuple,
                render_dpi=render_dpi,
                color_supported=not monochrome,
                isolate_render_process=isolate_render,
                limits=limits,
            )
    except (ValidationError, ValueError, RuntimeError, ImportError) as exc:
        print(f"Invalid IPP printer configuration: {exc}", file=sys.stderr)
        return 1

    export_root: Path | None = None
    if out_dir is not None:
        export_root = Path(out_dir)
        export_root.mkdir(parents=True, exist_ok=True)
    exported_ids: set[str] = set()

    def _export_new_jobs(job_store: PrintJobStore) -> None:
        if export_root is None:
            return
        for job in job_store.list_jobs():
            if job.job_id not in exported_ids:
                job_store.export_job(job.job_id, export_root / job.job_id)
                exported_ids.add(job.job_id)

    stop_event = threading.Event()
    prev_handlers: list[tuple[int, Any]] = []

    def _on_signal(_signum: int, _frame: object) -> None:
        stop_event.set()

    for sig_name in ("SIGINT", "SIGTERM"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            with contextlib.suppress(ValueError, OSError):
                prev_handlers.append((int(sig), signal.getsignal(sig)))
                signal.signal(sig, _on_signal)

    store = PrintJobStore(limits=limits)
    try:
        with contextlib.ExitStack() as stack:
            printer: VirtualIppServer | VirtualIppPrinter
            if backend == "builtin":
                printer = stack.enter_context(VirtualIppServer(srv_cfg, store=store))
                media_label = (
                    custom_media_tuple[0].to_pwg_media_keyword()
                    if custom_media_tuple
                    else default_media
                )
                print(
                    f"READY ipp_uri={printer.uri} backend=builtin "
                    f"printer={srv_cfg.printer_name} media={media_label} "
                    f"dpi={srv_cfg.render_dpi} "
                    f"isolate_render={str(srv_cfg.isolate_render_process).lower()} "
                    f"max_queued_jobs={srv_cfg.max_queued_jobs}",
                    flush=True,
                )
            else:
                try:
                    printer = stack.enter_context(VirtualIppPrinter(cups_cfg, store=store))
                except (FileNotFoundError, RuntimeError) as exc:
                    raise RuntimeError(
                        f"{exc} (Tip: pass `--backend builtin` to run VirtRig's native "
                        "cross-platform RFC 8010/8011 IPP server without CUPS.)"
                    ) from exc
                print(
                    f"READY ipp_uri={printer.uri} backend=cups "
                    f"printer={cups_cfg.printer_name} media={cups_cfg.default_media} "
                    f"dpi={cups_cfg.render_dpi} "
                    f"isolate_render={str(cups_cfg.isolate_render_process).lower()}",
                    flush=True,
                )

            if custom_media_tuple:
                cm = custom_media_tuple[0]
                print(
                    f"CUSTOM_MEDIA pwg={cm.to_pwg_media_keyword()} "
                    f"size_mm={cm.width_mm:g}x{cm.height_mm:g}",
                    flush=True,
                )

            if enable_inspector:
                inspector = stack.enter_context(
                    PrintJobInspectorServer(store, host="127.0.0.1", port=inspector_port)
                )
                print(f"INSPECTOR url={inspector.url}", flush=True)

            if register_cups_queue is not None:
                queue_mgr = stack.enter_context(CupsQueueManager(printer.uri, register_cups_queue))
                print(
                    f"CUPS_QUEUE registered={queue_mgr.queue_name} "
                    "(temporary; auto-removed on exit)",
                    flush=True,
                )
            else:
                cmds = format_os_registration_instructions(printer.uri)
                print(f"L2_LINUX_MACOS_REGISTER: {cmds['linux_cups_register']}", flush=True)
                print(f"L2_WINDOWS_REGISTER: {cmds['windows_ipp_register']}", flush=True)

            deadline = time.monotonic() + duration if duration is not None else None
            while not stop_event.is_set() and printer.is_running:
                _export_new_jobs(store)
                if deadline is not None:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    stop_event.wait(min(0.1, remaining))
                else:
                    stop_event.wait(0.1)
            _export_new_jobs(store)
        print(
            f"STOPPED backend={backend} jobs_completed={len(store.list_jobs())}",
            flush=True,
        )
    except KeyboardInterrupt:
        _export_new_jobs(store)
        return 0
    except (OSError, ValueError, RuntimeError, FileExistsError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        for sig_num, old_handler in prev_handlers:
            with contextlib.suppress(ValueError, OSError):
                signal.signal(sig_num, old_handler)
    return 0


def _resolve_cli_media(
    *,
    protocol: str,
    media_preset: str | None,
    width_mm: float | None,
    height_mm: float | None,
    dpi: int,
    dpmm: float | None,
    orientation: str,
) -> MediaConfig:
    from virtrig.printing.media import MediaConfig, MediaType, Orientation

    if (width_mm is None) != (height_mm is None):
        raise ValueError("Specify both --width-mm and --height-mm together for custom media.")
    if media_preset is not None and width_mm is not None:
        raise ValueError("Specify either --media or --width-mm/--height-mm, not both.")

    orient = Orientation(orientation)
    if width_mm is not None and height_mm is not None:
        media_type = MediaType.RECEIPT_ROLL if protocol == "escpos" else MediaType.GAP
        return MediaConfig(
            name=f"custom_{width_mm:g}x{height_mm:g}mm",
            width_mm=width_mm,
            height_mm=height_mm,
            dpi=dpi,
            dpmm=dpmm,
            media_type=media_type,
            orientation=orient,
        )

    preset_name = (
        media_preset
        if media_preset is not None
        else ("receipt_80mm" if protocol == "escpos" else "50x70")
    )
    return MediaConfig.preset(preset_name, dpi=dpi, dpmm=dpmm, orientation=orient)


def _cmd_printing_render(
    *,
    input_path: str,
    protocol: str,
    media_preset: str | None,
    width_mm: float | None,
    height_mm: float | None,
    dpi: int,
    dpmm: float | None,
    orientation: str,
    out_dir: str | None,
    include_pdf: bool,
    include_svg: bool,
    decode_barcodes: bool,
    as_json: bool,
    max_job_bytes: int | None = None,
) -> int:
    from virtrig.printing.backends import (
        PillowEscPosBackend,
        PillowTsplBackend,
        PillowZplBackend,
        RenderBackend,
    )
    from virtrig.printing.barcodes import decode_barcodes_from_png, require_printing_extras
    from virtrig.printing.models import RenderCompleteness, SecurityLimits

    try:
        require_printing_extras()
        media = _resolve_cli_media(
            protocol=protocol,
            media_preset=media_preset,
            width_mm=width_mm,
            height_mm=height_mm,
            dpi=dpi,
            dpmm=dpmm,
            orientation=orientation,
        )
        limits = (
            SecurityLimits(max_job_bytes=max_job_bytes)
            if max_job_bytes is not None
            else SecurityLimits()
        )

        if input_path == "-":
            raw = sys.stdin.buffer.read(limits.max_job_bytes + 1)
            if len(raw) > limits.max_job_bytes:
                raise ValueError(
                    f"Input from stdin exceeds maximum job size ({limits.max_job_bytes} bytes)."
                )
        else:
            src = Path(input_path)
            if not src.exists():
                raise FileNotFoundError(f"Input file not found: {src}")
            if not src.is_file():
                raise ValueError(f"Input path is not a regular file: {src}")
            file_size = src.stat().st_size
            if file_size > limits.max_job_bytes:
                raise ValueError(
                    f"Input file size ({file_size} bytes) exceeds maximum job size "
                    f"({limits.max_job_bytes} bytes)."
                )
            raw = src.read_bytes()

        if not raw:
            raise ValueError("Input print payload is empty.")

        backend: RenderBackend
        if protocol == "zpl":
            backend = PillowZplBackend()
        elif protocol == "escpos":
            backend = PillowEscPosBackend()
        elif protocol == "tspl":
            backend = PillowTsplBackend()
        else:
            raise ValueError(f"Unsupported thermal protocol: {protocol!r}")
        pages, diagnostics, completeness, copies = backend.render(
            raw,
            media,
            limits=limits,
            include_pdf=include_pdf,
            include_svg=include_svg,
        )

        exported_files: list[str] = []
        if out_dir is not None and pages:
            dest_dir = Path(out_dir)
            dest_dir.mkdir(parents=True, exist_ok=True)
            for page in pages:
                stem = f"page_{page.page_index + 1:03d}"
                png_path = dest_dir / f"{stem}.png"
                png_path.write_bytes(page.png_bytes)
                exported_files.append(str(png_path))
                if include_pdf and page.pdf_bytes is not None:
                    pdf_path = dest_dir / f"{stem}.pdf"
                    pdf_path.write_bytes(page.pdf_bytes)
                    exported_files.append(str(pdf_path))
                if include_svg and page.svg_text is not None:
                    svg_path = dest_dir / f"{stem}.svg"
                    svg_path.write_text(page.svg_text, encoding="utf-8")
                    exported_files.append(str(svg_path))

        page_summaries: list[dict[str, Any]] = []
        for page in pages:
            entry: dict[str, Any] = {
                "page_index": page.page_index,
                "width_px": page.width_px,
                "height_px": page.height_px,
                "width_mm": page.width_mm,
                "height_mm": page.height_mm,
                "dpi": page.dpi,
                "clipped": page.clipped,
                "png_bytes": len(page.png_bytes),
                "has_pdf": page.pdf_bytes is not None,
                "has_svg": page.svg_text is not None,
            }
            if decode_barcodes:
                decoded = decode_barcodes_from_png(page.png_bytes)
                entry["barcodes"] = [
                    {"format": sym.format_name, "text": sym.text} for sym in decoded
                ]
            page_summaries.append(entry)

        payload: dict[str, Any] = {
            "protocol": protocol,
            "backend": backend.backend_name,
            "completeness": completeness.value,
            "copies": copies,
            "media": {
                "name": media.name,
                "width_mm": media.effective_width_mm,
                "height_mm": media.effective_height_mm,
                "orientation": media.orientation.value,
                "dpi": media.effective_dpi,
                "dpmm": round(media.dots_per_mm, 6),
            },
            "pages": page_summaries,
            "diagnostics": [d.to_dict() for d in diagnostics],
            "exported_files": exported_files,
        }
    except (OSError, ValueError, RuntimeError, ImportError, ValidationError) as exc:
        print(f"Render failed: {exc}", file=sys.stderr)
        return 1

    if as_json:
        print(json.dumps(payload, indent=2))
    else:
        print(
            f"RENDER {completeness.value} protocol={protocol} pages={len(pages)} copies={copies} "
            f"media={media.name} ({media.effective_width_mm:g}x{media.effective_height_mm:g}mm "
            f"@ {media.dots_per_mm:.4g} dpmm)"
        )
        for p_info in page_summaries:
            clip_note = " CLIPPED" if p_info["clipped"] else ""
            print(
                f"  page {p_info['page_index'] + 1}: "
                f"{p_info['width_px']}x{p_info['height_px']} px "
                f"({p_info['width_mm']:g}x{p_info['height_mm']:g} mm){clip_note}"
            )
            if decode_barcodes:
                for bc in p_info.get("barcodes", []):
                    print(f"    barcode [{bc['format']}]: {bc['text']}")
        if diagnostics:
            print(f"  diagnostics ({len(diagnostics)}):")
            for d in diagnostics:
                print(f"    [{d.severity.value}] {d.code}: {d.message}")
        if exported_files:
            print(f"  exported ({len(exported_files)}):")
            for path_str in exported_files:
                print(f"    {path_str}")

    return 1 if completeness == RenderCompleteness.FAILED or not pages else 0


async def _run_thermal_printer_async(
    *,
    device_id: str,
    protocol: str,
    host: str,
    port: int,
    media: MediaConfig,
    out_dir: str | None,
    include_pdf: bool,
    include_svg: bool,
    enable_inspector: bool,
    inspector_port: int,
    duration: float | None,
    max_job_bytes: int | None = None,
) -> int:
    from virtrig.printing import PrintJobInspectorServer, SecurityLimits, get_printer_store

    if duration is not None and duration < 0:
        raise ValueError("--duration must be >= 0")
    if not (0 <= port <= 65535):
        raise ValueError("--port must be between 0 and 65535")
    if not (0 <= inspector_port <= 65535):
        raise ValueError("--inspector-port must be between 0 and 65535")

    proto_map = {
        "zpl": "zpl_printer",
        "escpos": "escpos_printer",
        "tspl": "tspl_printer",
    }
    if protocol not in proto_map:
        raise ValueError(f"Unsupported thermal protocol: {protocol!r}")
    proto_name = proto_map[protocol]
    proto_opts: dict[str, Any] = {
        "media": media.model_dump(mode="python"),
        "include_pdf": include_pdf,
        "include_svg": include_svg,
    }
    if out_dir is not None:
        proto_opts["output_dir"] = out_dir
    if max_job_bytes is not None:
        limits = SecurityLimits(max_job_bytes=max_job_bytes)
        proto_opts["limits"] = limits.model_dump(mode="python")

    cfg = EngineConfig(
        devices=[
            DeviceConfig(
                id=device_id,
                protocol=proto_name,
                transport=TransportConfig(type="tcp", host=host, port=port),
                protocol_options=proto_opts,
            )
        ]
    )
    engine = SimulationEngine(cfg)
    loop = asyncio.get_running_loop()

    with contextlib.ExitStack() as cleanup:
        stop_event = asyncio.Event()
        for sig_name in ("SIGINT", "SIGTERM"):
            sig = getattr(signal, sig_name, None)
            if sig is not None:
                try:
                    loop.add_signal_handler(sig, stop_event.set)
                except (NotImplementedError, RuntimeError):
                    continue
                cleanup.enter_context(cleanup_on_exit(partial(loop.remove_signal_handler, sig)))

        async with engine:
            dev = engine.devices.get(device_id)
            print(
                f"READY device_id={dev.device_id} endpoint={dev.address} "
                f"protocol={dev.protocol.protocol_name} media={media.name} "
                f"size_mm={media.effective_width_mm:g}x{media.effective_height_mm:g} "
                f"dpmm={media.dots_per_mm:.4g}",
                flush=True,
            )
            if enable_inspector:
                store = get_printer_store(dev.device_id)
                if store is None:
                    raise RuntimeError(
                        f"Unable to locate active PrintJobStore for device {dev.device_id!r}."
                    )
                inspector = cleanup.enter_context(
                    PrintJobInspectorServer(store, host="127.0.0.1", port=inspector_port)
                )
                print(f"INSPECTOR url={inspector.url}", flush=True)

            if duration is not None:
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(stop_event.wait(), timeout=duration)
            else:
                await stop_event.wait()

    return 0


def _cmd_printing_thermal(
    *,
    protocol: str,
    printer_name: str | None,
    host: str,
    port: int,
    media_preset: str | None,
    width_mm: float | None,
    height_mm: float | None,
    dpi: int,
    dpmm: float | None,
    orientation: str,
    out_dir: str | None,
    include_pdf: bool,
    include_svg: bool,
    enable_inspector: bool,
    inspector_port: int,
    duration: float | None,
    max_job_bytes: int | None = None,
) -> int:
    from virtrig.printing.barcodes import require_printing_extras

    try:
        require_printing_extras()
        media = _resolve_cli_media(
            protocol=protocol,
            media_preset=media_preset,
            width_mm=width_mm,
            height_mm=height_mm,
            dpi=dpi,
            dpmm=dpmm,
            orientation=orientation,
        )
        device_id = printer_name or f"virtual-{protocol}"
        return asyncio.run(
            _run_thermal_printer_async(
                device_id=device_id,
                protocol=protocol,
                host=host,
                port=port,
                media=media,
                out_dir=out_dir,
                include_pdf=include_pdf,
                include_svg=include_svg,
                enable_inspector=enable_inspector,
                inspector_port=inspector_port,
                duration=duration,
                max_job_bytes=max_job_bytes,
            )
        )
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, RuntimeError, ImportError, ValidationError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "init":
        return _cmd_init(args.protocol, args.output, force=args.force)
    if args.command == "validate":
        return _cmd_validate(args.config)
    if args.command == "plugins":
        return _cmd_plugins(as_json=args.as_json)
    if args.command == "hardware":
        if args.hw_command == "list":
            return _cmd_hardware_list(
                category=args.category,
                platform_name=args.platform,
                capability_level=args.level,
                as_json=args.as_json,
            )
        if args.hw_command == "doctor":
            return _cmd_hardware_doctor(as_json=args.as_json)
        if args.hw_command == "show":
            return _cmd_hardware_show(args.solution_id, as_json=args.as_json)
        return 1
    if args.command == "printing":
        if args.print_command == "doctor":
            return _cmd_printing_doctor(as_json=args.as_json)
        if args.print_command == "ipp":
            return _cmd_printing_ipp(
                backend=args.backend,
                printer_name=args.name,
                host=args.host,
                port=args.port,
                default_media=args.media,
                width_mm=args.width_mm,
                height_mm=args.height_mm,
                render_dpi=args.dpi,
                max_queued_jobs=args.max_queued_jobs,
                max_documents_per_job=args.max_documents_per_job,
                max_job_bytes=args.max_job_bytes,
                max_pages_per_job=args.max_pages_per_job,
                max_render_seconds=args.max_render_seconds,
                isolate_render=args.isolate_render,
                monochrome=args.monochrome,
                out_dir=args.out_dir,
                enable_inspector=args.inspector,
                inspector_port=args.inspector_port,
                register_cups_queue=args.register_cups_queue,
                duration=args.duration,
            )
        if args.print_command == "thermal":
            return _cmd_printing_thermal(
                protocol=args.protocol,
                printer_name=args.name,
                host=args.host,
                port=args.port,
                media_preset=args.media,
                width_mm=args.width_mm,
                height_mm=args.height_mm,
                dpi=args.dpi,
                dpmm=args.dpmm,
                orientation=args.orientation,
                out_dir=args.out_dir,
                include_pdf=args.pdf,
                include_svg=args.svg,
                enable_inspector=args.inspector,
                inspector_port=args.inspector_port,
                duration=args.duration,
                max_job_bytes=args.max_job_bytes,
            )
        if args.print_command == "render":
            return _cmd_printing_render(
                input_path=args.input,
                protocol=args.protocol,
                media_preset=args.media,
                width_mm=args.width_mm,
                height_mm=args.height_mm,
                dpi=args.dpi,
                dpmm=args.dpmm,
                orientation=args.orientation,
                out_dir=args.out_dir,
                include_pdf=args.pdf,
                include_svg=args.svg,
                decode_barcodes=args.decode_barcodes,
                as_json=args.as_json,
                max_job_bytes=args.max_job_bytes,
            )
        return 1
    if args.command == "import-trace":
        try:
            rules = [RedactionRule(pattern=pat) for pat in args.redact]
            if args.format == "candump":
                if args.device_port is not None or not args.request_id or not args.response_id:
                    parser.error(
                        "candump requires --request-id and --response-id instead of --device-port"
                    )
                report = import_candump_log(
                    args.input,
                    args.output,
                    request_ids=set(args.request_id),
                    response_ids=set(args.response_id),
                    device_id=args.device_id,
                    redaction_rules=rules,
                    max_records=args.max_records,
                )
            else:
                if args.device_port is None or args.request_id or args.response_id:
                    parser.error("tshark requires --device-port and does not accept CAN IDs")
                report = import_tshark_json(
                    args.input,
                    args.output,
                    device_port=args.device_port,
                    device_id=args.device_id,
                    redaction_rules=rules,
                    max_records=args.max_records,
                )
        except (OSError, ValueError, ValidationError) as exc:
            print(f"Import failed: {exc}", file=sys.stderr)
            return 1
        print(
            f"IMPORTED {report.records_written} record(s) to {report.output_path} "
            f"(redacted={report.redacted_count}, skipped={report.skipped_packets})"
        )
        return 0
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
                    record_path=args.record,
                    redact_patterns=args.redact,
                    record_max_records=args.record_max_records,
                    record_max_bytes=args.record_max_bytes,
                )
            )
        except KeyboardInterrupt:
            return 0
        except ScenarioAssertionError as exc:
            print(f"Scenario assertion failed: {exc}", file=sys.stderr)
            return 1
        except TimeoutError as exc:
            detail = f": {exc}" if str(exc) else ""
            print(f"Error: Timed out waiting for scenario event{detail}", file=sys.stderr)
            return 1
        except (OSError, ValueError, KeyError, RuntimeError, ValidationError) as exc:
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
                    record_path=args.record,
                    redact_patterns=args.redact,
                    record_max_records=args.record_max_records,
                    record_max_bytes=args.record_max_bytes,
                )
            )
        except KeyboardInterrupt:
            return 0
        except ScenarioAssertionError as exc:
            print(f"Scenario assertion failed: {exc}", file=sys.stderr)
            return 1
        except TimeoutError as exc:
            detail = f": {exc}" if str(exc) else ""
            print(f"Error: Timed out waiting for scenario event{detail}", file=sys.stderr)
            return 1
        except (OSError, ValueError, KeyError, RuntimeError, ValidationError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
