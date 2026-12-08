#!/usr/bin/env python3
"""Deterministic Hardware Hub Markdown & JSON generator from catalog.json.

Single source of truth: ``src/virtrig/hardware/catalog.json`` loaded and schema-validated
through :func:`virtrig.hardware.load_hardware_catalog`.

Usage:
    uv run python scripts/generate_hardware_hub.py          # Generate/update files
    uv run python scripts/generate_hardware_hub.py --check  # Fail if generated files drift
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from virtrig.hardware.catalog import HardwareSolutionEntry, load_hardware_catalog

REPO_ROOT = Path(__file__).resolve().parent.parent
PORTAL_DIR = REPO_ROOT / "docs" / "portal"
HUB_DIR = PORTAL_DIR / "hardware-hub"
CAT_DIR = HUB_DIR / "categories"
PROV_DIR = HUB_DIR / "providers"
ASSETS_DIR = PORTAL_DIR / "assets"

CATEGORY_META: dict[str, tuple[str, str]] = {
    "serial": (
        "Serial & Virtual COM Ports",
        "POSIX pseudo-terminals, external serial port attachments, Linux USB CDC ACM gadgets, "
        "and Microsoft-signed Windows virtual COM architecture.",
    ),
    "usb": (
        "USB Devices",
        "Linux kernel USB gadget frameworks, USB/IP, umockdev, Windows UDE references, "
        "and honest macOS DriverKit limitations.",
    ),
    "network": (
        "Ethernet & Virtual Networking",
        "Local loopback TCP endpoints, Linux network namespaces / veth topologies, "
        "Layer-4 fault proxies, and container lab orchestration.",
    ),
    "bluetooth": (
        "Bluetooth & BLE",
        "Software Bluetooth LE stacks (Google Bumble), virtual HCI controllers (RootCanal), "
        "and Linux BlueZ VHCI research.",
    ),
    "hid": (
        "Human Interface Devices (HID)",
        "Linux /dev/uhid raw HID-POS research, macOS DriverKit HID references, "
        "and archived Windows virtual gamepad status.",
    ),
    "can": (
        "CAN Bus & SocketCAN",
        "Linux SocketCAN (AF_CAN), mainline vcan/vxcan virtual interfaces, "
        "can-utils CLI verifiers, and python-can interoperability.",
    ),
    "gpio_i2c_spi": (
        "GPIO, I2C & SPI",
        "Linux kernel gpio-sim, i2c-stub register emulation, and complementary "
        "firmware/SoC emulators such as Renode.",
    ),
    "industrial": (
        "Industrial & Laboratory Peripherals",
        "Virtual IPP printers (PWG ippsample), SCPI instrument tooling, "
        "and OPC UA server references.",
    ),
}

# Verified GitHub issues mapped to categories / specific providers (preserved open for community)
CATEGORY_ISSUES: dict[str, list[tuple[int, str]]] = {
    "serial": [
        (3, "Add `virtrig init modbus_rtu` starter YAML profile template"),
        (6, "Add zero-dependency `socat -v -x` hexadecimal capture importer"),
        (10, "Add declarative YAML profile for an RS-232 / TCP barcode scanner"),
        (17, "Add independent C++ / Qt (`QSerialPort`) transparent serial client example"),
        (19, "Verify Microsoft-signed Windows 11 virtual COM providers (Secure Boot + HVCI)"),
        (20, "Verify Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) discovery"),
    ],
    "usb": [
        (20, "Verify Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) discovery"),
    ],
    "network": [
        (4, "Add synthetic Modbus energy meter YAML device profile"),
        (5, "Implement optional localhost HTTP/JSON Control API (`virtrig[api]`)"),
        (11, "Add declarative YAML profile for a ZPL TCP port-9100 host-status printer"),
    ],
    "bluetooth": [
        (21, "Prototype optional BLE GATT virtualization plugin (`virtrig[bluetooth]` + Bumble)"),
    ],
    "hid": [
        (18, "Expand read-only `virtrig hardware doctor` probes (including `/dev/uhid`)"),
    ],
    "can": [
        (14, "Add live Linux SocketCAN CAN FD (64-byte) and `vxcan` interoperability tests"),
        (15, "Add virtual CAN ECU profile and `cantools` DBC integration example over `vcan0`"),
        (16, "Add zero-dependency `candump -l` CAN log capture importer"),
    ],
    "gpio_i2c_spi": [
        (13, "Add verified external hardware provider entries and compatibility recipes"),
    ],
    "industrial": [
        (4, "Add synthetic Modbus energy meter YAML device profile"),
        (7, "Add SCPI-1999 / IEEE 488.2 virtual instrument protocol adapter plugin"),
        (10, "Add declarative YAML profile for an RS-232 / TCP barcode scanner"),
        (11, "Add declarative YAML profile for a ZPL TCP port-9100 host-status printer"),
    ],
}

PROVIDER_ISSUES: dict[str, list[tuple[int, str]]] = {
    "virtrig-serial": [
        (19, "Verify Windows 11 signed virtual COM providers with `transport.type: serial`"),
        (20, "Verify Linux `dummy_hcd` Level 3 CDC ACM with `transport.type: serial`"),
    ],
    "virtrig-socketcan": [
        (14, "Add live Linux SocketCAN CAN FD (64-byte) and `vxcan` interoperability tests"),
        (15, "Add virtual CAN ECU profile and `cantools` DBC integration example"),
        (16, "Add zero-dependency `candump -l` CAN log capture importer"),
    ],
    "virtrig-pty": [
        (17, "Add independent C++ / Qt (`QSerialPort`) transparent serial client example"),
    ],
    "socat-pty": [(6, "Add zero-dependency `socat -v -x` hexadecimal capture importer")],
    "win-serialloom": [
        (19, "Verify Microsoft-signed Windows 11 virtual COM providers (Secure Boot + HVCI)")
    ],
    "linux-usb-cdc-acm-gadget": [
        (20, "Verify Linux Level 3 USB CDC ACM (`dummy_hcd` + `configfs` `f_acm`) discovery")
    ],
    "google-bumble": [
        (21, "Prototype optional BLE GATT virtualization plugin (`virtrig[bluetooth]` + Bumble)")
    ],
    "google-rootcanal": [
        (21, "Prototype optional BLE GATT virtualization plugin (`virtrig[bluetooth]` + Bumble)")
    ],
    "pyvisa-sim": [(7, "Add SCPI-1999 / IEEE 488.2 virtual instrument protocol adapter plugin")],
    "linux-can-utils": [
        (14, "Add live SocketCAN CAN FD & `vxcan` tests"),
        (16, "Add zero-dependency `candump -l` capture importer"),
        (18, "Add `can-utils` detection probe to `virtrig hardware doctor`"),
    ],
}

EXTERNAL_INTEGRATION_IDS: frozenset[str] = frozenset(
    {
        "socat-pty",
        "linux-tty0tty",
        "linux-usb-cdc-acm-gadget",
        "win-serialloom",
        "ser2net-rfc2217",
        "linux-vcan",
        "linux-can-utils",
        "python-can",
        "shopify-toxiproxy",
        "srl-containerlab",
        "pwg-ippsample",
        "linux-netns-veth",
        "antmicro-renode",
        "pyvisa-sim",
    }
)


def classify_maturity(entry: HardwareSolutionEntry) -> tuple[str, str]:
    """Return ``(tier_code, human_label)`` clearly separating VirtRig features from research."""
    if entry.verification_status in ("UNSUPPORTED", "NOT APPLICABLE"):
        return ("unsupported", "Unsupported / Not Applicable")
    if entry.id in ("virtrig-tcp", "virtrig-pty", "virtrig-socketcan"):
        return ("implemented_verified", "Implemented & Independently Verified")
    if entry.id == "virtrig-serial":
        return ("implemented_partial", "Implemented (Platform Verification In Progress)")
    if entry.id in EXTERNAL_INTEGRATION_IDS:
        return ("external_integration", "External Provider Integration")
    return ("research_only", "Research-Only Capability")


def classify_privilege_bucket(privileges: str) -> str:
    low = privileges.lower()
    if "unprivileged" in low and "root" not in low and "admin" not in low:
        return "unprivileged"
    if "admin" in low or "root" in low or "kernel" in low or "cap_" in low or "device-node" in low:
        return "elevated_setup"
    return "other"


def badge_html(css_class: str, text: str) -> str:
    return f'<span class="vr-badge {css_class}">{text}</span>'


def status_badge(status: str) -> str:
    cls = {
        "VERIFIED": "vr-badge--verified",
        "PARTIALLY VERIFIED": "vr-badge--partial",
        "UNVERIFIED": "vr-badge--research",
        "UNSUPPORTED": "vr-badge--unsupported",
        "NOT APPLICABLE": "vr-badge--unsupported",
    }.get(status, "vr-badge--research")
    return badge_html(cls, status)


def maturity_badge(tier_code: str, label: str) -> str:
    cls = {
        "implemented_verified": "vr-badge--verified",
        "implemented_partial": "vr-badge--partial",
        "external_integration": "vr-badge--external",
        "research_only": "vr-badge--research",
        "unsupported": "vr-badge--unsupported",
    }[tier_code]
    return badge_html(cls, label)


def _md_escape(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def render_provider_page(entry: HardwareSolutionEntry) -> str:
    cat_title, _ = CATEGORY_META[entry.category]
    tier_code, tier_label = classify_maturity(entry)
    levels = ", ".join(entry.capability_levels) if entry.capability_levels else "None (N/A)"
    platforms = ", ".join(entry.platforms)
    interfaces = ", ".join(f"`{i}`" for i in entry.interfaces)
    deps = (
        "\n".join(f"- `{d}`" for d in entry.required_dependencies)
        if entry.required_dependencies
        else "- None"
    )
    caps = "\n".join(f"- {c}" for c in entry.capabilities)
    lims = "\n".join(f"- {lim}" for lim in entry.limitations)

    issues = PROVIDER_ISSUES.get(entry.id) or CATEGORY_ISSUES.get(entry.category, [])
    issue_lines = "\n".join(
        f"- [Issue #{num}](https://github.com/WIKKIwk/VirtRig/issues/{num}) — {title}"
        for num, title in issues
    )

    admonition_kind = {
        "implemented_verified": "tip",
        "implemented_partial": "info",
        "external_integration": "note",
        "research_only": "warning",
        "unsupported": "danger",
    }[tier_code]

    back_link = (
        f"[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · "
        f"[{cat_title}](../categories/{entry.category}.md)"
    )
    meta_desc = (
        f"{entry.name} ({entry.id}): {entry.verification_status} virtual "
        f"{cat_title.lower()} provider for {platforms} ({levels}, {entry.license})."
    )

    return f"""---
description: {json.dumps(meta_desc)}
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# {entry.name}

{maturity_badge(tier_code, tier_label)} {status_badge(entry.verification_status)}

!!! {admonition_kind} "Integration Boundary"
    **VirtRig Integration:** {entry.virtrig_integration}

## Provider Summary

| Field | Value |
| :--- | :--- |
| **Provider ID** | `{entry.id}` |
| **Category** | [{cat_title}](../categories/{entry.category}.md) (`{entry.category}`) |
| **Maturity Classification** | {tier_label} |
| **Verification Status** | `{entry.verification_status}` |
| **Supported Operating Systems** | `{platforms}` |
| **Capability Levels** | `{levels}` |
| **OS Auto-Enumeration** | `{"Yes" if entry.os_enumeration else "No"}` |
| **Interfaces** | {interfaces} |
| **Official Upstream Project** | [{entry.source_url}]({entry.source_url}) |
| **Upstream Implementation** | {entry.upstream_implementation} |
| **Latest Verified Version** | `{entry.latest_version}` |
| **License** | `{entry.license}` |
| **Redistribution Policy** | {entry.redistribution_restrictions} |
| **Required Privileges** | `{entry.privileges}` |
| **Driver Signing** | `{entry.driver_signing}` |
| **Last Verified** | `{entry.last_verified}` |

## Supported Functionality

{caps}

## Prerequisites & Installation

**Required Dependencies:**

{deps}

**Installation Guidance:**

> {entry.install_instructions}

## Detection & Reproducible Verification

**Host Detection (`virtrig hardware doctor`):**

> {entry.detection_procedure}

**Reproducible Test Procedure:**

```bash
{entry.test_procedure}
```

**Independent Test Evidence:**

> {entry.independent_test_evidence}

## Known Limitations

{lims}

## Related Contribution Opportunities

{issue_lines}

---

{back_link}
"""


def render_category_page(category: str, entries: list[HardwareSolutionEntry]) -> str:
    title, desc = CATEGORY_META[category]
    rows: list[str] = []
    for e in entries:
        _, tier_label = classify_maturity(e)
        levels = ", ".join(e.capability_levels) if e.capability_levels else "—"
        os_str = ", ".join(e.platforms)
        rows.append(
            f"| [{_md_escape(e.name)}](../providers/{e.id}.md) (`{e.id}`) "
            f"| `{os_str}` | `{levels}` | `{e.verification_status}` "
            f"| {_md_escape(tier_label)} | `{e.privileges}` |"
        )
    table = "\n".join(rows)
    issues = CATEGORY_ISSUES.get(category, [])
    issue_lines = "\n".join(
        f"- [Issue #{num}](https://github.com/WIKKIwk/VirtRig/issues/{num}) — {label}"
        for num, label in issues
    )

    footer = (
        "[:octicons-arrow-left-16: Back to Hardware Hub](../index.md) · "
        "[How to Add a Provider](../../contributing/hardware-hub.md)"
    )
    cat_meta_desc = (
        f"Compare {len(entries)} audited {title.lower()} virtualization providers "
        f"in VirtRig's Hardware Hub: {desc}"
    )

    return f"""---
description: {json.dumps(cat_meta_desc)}
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# {title}

{desc}

**Cataloged providers in `{category}`:** `{len(entries)}`

| Provider | Operating Systems | Levels | Verification | Maturity | Privileges |
| :--- | :--- | :--- | :--- | :--- | :--- |
{table}

## Related Open Community Issues

{issue_lines}

---

{footer}
"""


def render_hub_index(
    schema_version: str,
    last_verified: str,
    entries: list[HardwareSolutionEntry],
) -> str:
    tier_counts: dict[str, int] = {}
    for e in entries:
        code, _ = classify_maturity(e)
        tier_counts[code] = tier_counts.get(code, 0) + 1

    cat_cards: list[str] = []
    for cat_key, (cat_title, cat_desc) in CATEGORY_META.items():
        count = sum(1 for e in entries if e.category == cat_key)
        cat_cards.append(
            f"- **[{cat_title}](categories/{cat_key}.md)** (`{count}` providers) — {cat_desc}"
        )

    static_rows: list[str] = []
    for e in entries:
        _, tier_label = classify_maturity(e)
        levels = ", ".join(e.capability_levels) if e.capability_levels else "—"
        static_rows.append(
            f"| [{_md_escape(e.name)}](providers/{e.id}.md) "
            f"| `{e.category}` | `{', '.join(e.platforms)}` | `{levels}` "
            f"| `{e.verification_status}` | {_md_escape(tier_label)} |"
        )

    catalog_url = "https://github.com/WIKKIwk/VirtRig/blob/main/src/virtrig/hardware/catalog.json"
    intro = (
        "Discover verified virtual hardware providers, OS-level discovery boundaries "
        "(**L1 / L2 / L3**), privilege requirements, and honest platform limitations—generated "
        f"automatically from [`src/virtrig/hardware/catalog.json`]({catalog_url}) "
        f"(schema `{schema_version}`, last verified `{last_verified}`, "
        f"**`{len(entries)}` audited providers**)."
    )
    b_ver = maturity_badge("implemented_verified", "Implemented & Independently Verified")
    b_par = maturity_badge("implemented_partial", "Implemented (Platform Verification In Progress)")
    b_ext = maturity_badge("external_integration", "External Provider Integration")
    b_res = maturity_badge("research_only", "Research-Only Capability")
    b_uns = maturity_badge("unsupported", "Unsupported / Not Applicable")
    c_ver = tier_counts.get("implemented_verified", 0)
    c_par = tier_counts.get("implemented_partial", 0)
    c_ext = tier_counts.get("external_integration", 0)
    c_res = tier_counts.get("research_only", 0)
    c_uns = tier_counts.get("unsupported", 0)
    maturity_lines = "\n".join(
        [
            f"    - {b_ver} (`{c_ver}`) — Built into VirtRig and verified on all declared target "
            "OSes with unmodified external clients.",
            f"    - {b_par} (`{c_par}`) — Built into VirtRig (`transport.type: serial`); POSIX "
            "verified, Windows 11 signed VCOM bench open in "
            "[Issue #19](https://github.com/WIKKIwk/VirtRig/issues/19).",
            f"    - {b_ext} (`{c_ext}`) — User-managed OS or third-party tools that compose "
            "cleanly with VirtRig (`vcan`, `dummy_hcd`, `socat`, `SerialLoom`, `ippsample`, "
            "`toxiproxy`, etc.).",
            f"    - {b_res} (`{c_res}`) — Upstream solutions audited in VirtRig's Knowledge Base "
            "without built-in VirtRig adapters yet.",
            f"    - {b_uns} (`{c_uns}`) — Explicitly rejected or incompatible with default OS "
            "security (e.g., unsigned Windows `com0com` under Secure Boot/HVCI, archived "
            "`ViGEmBus`).",
        ]
    )
    filter_intro = (
        f"Filter all `{len(entries)}` providers client-side "
        "(zero backend, works offline on static GitHub Pages):"
    )
    search_input = (
        '      <input id="vr-filter-q" type="search" '
        'placeholder="Filter by name, interface, license, protocol..." '
        'aria-label="Filter hardware providers by keyword" />'
    )
    summary_p = (
        '  <p id="vr-hub-summary" class="vr-hub-summary" aria-live="polite">'
        f"Loading interactive filter for {len(entries)} providers…</p>"
    )
    hub_footer = (
        "Need to add a new virtual hardware provider or submit OS verification evidence? "
        "See [Contributing to the Hardware Hub](../contributing/hardware-hub.md)."
    )
    hub_meta_desc = (
        f"Search and filter {len(entries)} audited virtual hardware providers across "
        f"{len(CATEGORY_META)} categories by OS, L1-L3 capability level, privileges, "
        "and verification status."
    )

    return f"""---
description: {json.dumps(hub_meta_desc)}
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# VirtRig Hardware Hub

{intro}

!!! info "Honest Maturity Classification"
    VirtRig strictly separates built-in transports from external tools and research references:

{maturity_lines}

## Interactive Provider Filter

{filter_intro}

<div id="vr-hub-app" class="vr-hub-app" data-catalog-url="../assets/hardware-catalog.json">
  <div class="vr-hub-controls">
    <label class="vr-filter">
      <span>Search</span>
{search_input}
    </label>
    <label class="vr-filter">
      <span>Category</span>
      <select id="vr-filter-category" aria-label="Filter by hardware category">
        <option value="">All categories</option>
        <option value="serial">Serial / COM</option>
        <option value="usb">USB</option>
        <option value="network">Ethernet & Networking</option>
        <option value="bluetooth">Bluetooth & BLE</option>
        <option value="hid">HID</option>
        <option value="can">CAN Bus</option>
        <option value="gpio_i2c_spi">GPIO / I2C / SPI</option>
        <option value="industrial">Industrial</option>
      </select>
    </label>
    <label class="vr-filter">
      <span>Operating System</span>
      <select id="vr-filter-os" aria-label="Filter by operating system">
        <option value="">All OSes</option>
        <option value="linux">Linux</option>
        <option value="macos">macOS</option>
        <option value="windows">Windows</option>
      </select>
    </label>
    <label class="vr-filter">
      <span>Verification Status</span>
      <select id="vr-filter-status" aria-label="Filter by verification status">
        <option value="">All statuses</option>
        <option value="VERIFIED">VERIFIED</option>
        <option value="PARTIALLY VERIFIED">PARTIALLY VERIFIED</option>
        <option value="UNSUPPORTED">UNSUPPORTED</option>
        <option value="NOT APPLICABLE">NOT APPLICABLE</option>
      </select>
    </label>
    <label class="vr-filter">
      <span>Capability Level</span>
      <select id="vr-filter-level" aria-label="Filter by capability level">
        <option value="">All levels</option>
        <option value="L1">L1 (Explicit Path)</option>
        <option value="L2">L2 (OS Enumerated)</option>
        <option value="L3">L3 (Metadata + Hotplug)</option>
      </select>
    </label>
    <label class="vr-filter">
      <span>Privileges</span>
      <select id="vr-filter-priv" aria-label="Filter by privilege requirement">
        <option value="">Any privilege model</option>
        <option value="unprivileged">Unprivileged user-space</option>
        <option value="elevated_setup">Requires elevated OS/kernel setup</option>
      </select>
    </label>
    <label class="vr-filter">
      <span>Maturity Tier</span>
      <select id="vr-filter-maturity" aria-label="Filter by maturity tier">
        <option value="">All maturity tiers</option>
        <option value="implemented_verified">Implemented & Verified</option>
        <option value="implemented_partial">Implemented (Partial OS)</option>
        <option value="external_integration">External Integration</option>
        <option value="research_only">Research-Only</option>
        <option value="unsupported">Unsupported / N/A</option>
      </select>
    </label>
    <button id="vr-filter-reset" type="button" class="vr-btn-reset">Reset Filters</button>
  </div>
{summary_p}
  <div id="vr-hub-results" class="vr-hub-grid"></div>
</div>

## Browse by Hardware Category

{chr(10).join(cat_cards)}

## Complete Catalog Table (Static Fallback)

| Provider | Category | OS | Levels | Verification | Maturity |
| :--- | :--- | :--- | :--- | :--- | :--- |
{chr(10).join(static_rows)}

---

{hub_footer}
"""


def build_static_json(
    schema_version: str,
    last_verified: str,
    entries: list[HardwareSolutionEntry],
) -> str:
    payload = {
        "schema_version": schema_version,
        "last_verified": last_verified,
        "count": len(entries),
        "providers": [],
    }
    providers_list: list[dict[str, object]] = []
    for e in entries:
        tier_code, tier_label = classify_maturity(e)
        providers_list.append(
            {
                "id": e.id,
                "name": e.name,
                "category": e.category,
                "category_title": CATEGORY_META[e.category][0],
                "platforms": e.platforms,
                "interfaces": e.interfaces,
                "capability_levels": e.capability_levels,
                "verification_status": e.verification_status,
                "maturity_code": tier_code,
                "maturity_label": tier_label,
                "privileges": e.privileges,
                "privilege_bucket": classify_privilege_bucket(e.privileges),
                "license": e.license,
                "latest_version": e.latest_version,
                "virtrig_integration": e.virtrig_integration,
                "os_enumeration": e.os_enumeration,
                "last_verified": e.last_verified,
                "url": f"providers/{e.id}/",
                "search_blob": " ".join(
                    [
                        e.id,
                        e.name,
                        e.category,
                        " ".join(e.platforms),
                        " ".join(e.interfaces),
                        e.license,
                        e.virtrig_integration,
                        e.upstream_implementation,
                        " ".join(e.capabilities),
                    ]
                ).lower(),
            }
        )
    payload["providers"] = providers_list
    return json.dumps(payload, indent=2) + "\n"


def generate_all(*, check_only: bool = False) -> int:
    catalog = load_hardware_catalog()
    expected: dict[Path, str] = {}

    expected[HUB_DIR / "index.md"] = render_hub_index(
        catalog.schema_version, catalog.last_verified, catalog.solutions
    )
    expected[ASSETS_DIR / "hardware-catalog.json"] = build_static_json(
        catalog.schema_version, catalog.last_verified, catalog.solutions
    )

    by_category: dict[str, list[HardwareSolutionEntry]] = {k: [] for k in CATEGORY_META}
    for entry in catalog.solutions:
        by_category[entry.category].append(entry)
        expected[PROV_DIR / f"{entry.id}.md"] = render_provider_page(entry)

    for cat_key, cat_entries in by_category.items():
        expected[CAT_DIR / f"{cat_key}.md"] = render_category_page(cat_key, cat_entries)

    if check_only:
        drifted: list[str] = []
        for path, content in sorted(expected.items()):
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                drifted.append(str(path.relative_to(REPO_ROOT)))
        # Also detect stale generated provider/category files
        for directory in (CAT_DIR, PROV_DIR):
            if directory.exists():
                for existing in sorted(directory.glob("*.md")):
                    if existing not in expected:
                        drifted.append(f"STALE: {existing.relative_to(REPO_ROOT)}")
        if drifted:
            print(
                "Hardware Hub generated files are out of sync with catalog.json:", file=sys.stderr
            )
            for item in drifted:
                print(f"  - {item}", file=sys.stderr)
            print("Run: uv run python scripts/generate_hardware_hub.py", file=sys.stderr)
            return 1
        print(
            f"Hardware Hub check PASSED: {len(expected)} generated files match "
            f"catalog.json ({len(catalog.solutions)} providers, schema {catalog.schema_version})."
        )
        return 0

    for path, content in sorted(expected.items()):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    # Remove stale generated markdown files if any provider ID was renamed/removed
    for directory in (CAT_DIR, PROV_DIR):
        if directory.exists():
            for existing in directory.glob("*.md"):
                if existing not in expected:
                    existing.unlink()

    print(
        f"Generated {len(expected)} Hardware Hub files from catalog.json "
        f"({len(catalog.solutions)} providers across {len(CATEGORY_META)} categories)."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate VirtRig Hardware Hub pages from src/virtrig/hardware/catalog.json"
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify generated files match catalog.json without modifying disk",
    )
    args = parser.parse_args(argv)
    return generate_all(check_only=args.check)


if __name__ == "__main__":
    raise SystemExit(main())
