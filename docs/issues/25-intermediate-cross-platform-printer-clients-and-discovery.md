# Draft Issue 25: Add Cross-Language IPP Client Interoperability & Controlled mDNS/AirPrint Discovery Tests

> **Status:** Local draft — publication-ready, awaiting maintainer approval before opening remotely on GitHub.

**Difficulty:** Intermediate  
**Target Expertise:** Go / Java / Node.js / .NET IPP Clients, DNS-SD / Avahi / Bonjour, Testing  
**Recommended GitHub Labels:** `help wanted`, `testing`, `printing`, `interop`

---

## Problem Statement

VirtRig's `VirtualIppPrinter` is verified live with CUPS `ipptool`, CUPS `lp`/`lpr`, and Python `pyipp==0.17.2`, plus controlled Linux Avahi L3 discovery (`_ipp._tcp`). However, enterprise ERP, WMS, and billing services frequently submit IPP jobs directly from **Node.js** (`ipp`), **Java** (`jipp` / `javax.print`), **Go**, or **.NET**, and macOS/iOS desktop/mobile print testing relies on controlled **`_universal._sub._ipp._tcp` (AirPrint-compatible TXT record)** discovery in isolated lab networks.

Contributors can significantly strengthen VirtRig's driverless printing interoperability matrix by adding reproducible non-Python IPP client tests and verifying controlled `_universal` DNS-SD TXT attributes without compromising VirtRig's loopback-first security defaults.

## Verified Upstream References

- **RFC 8010 / RFC 8011 (IPP/1.1 & IPP/2.0):** <https://datatracker.ietf.org/doc/html/rfc8011>
- **Apple Bonjour Printing Specification (`_ipp._tcp`, `_universal._sub._ipp._tcp` TXT keys):** <https://developer.apple.com/bonjour/printing-specification/bonjourprinting-1.2.1.pdf>
- **Open-Source IPP Clients:** Node.js `ipp` (MIT), Java `HPInc/jipp` (MIT), Go `phin1x/go-ipp` (MIT)
- **VirtRig Relevant Files:**
  - `src/virtrig/printing/ipp.py` (`IppPrinterConfig`: `enable_mdns`, `allow_network_discovery`, `mdns_subtypes`)
  - `src/virtrig/printing/os_integration.py` (`discover_ipp_services_ippfind()`)
  - `tests/test_native_os_printing.py` (disposable L2/L3 opt-in test patterns)
  - `docs/audits/OS_PRINTING_COMPATIBILITY_REPORT.md`

## Implementation Boundaries & Non-Goals

- **In scope:** At least one reproducible, unmodified non-Python IPP client script (e.g., under `scripts/interop/`) submitting a synthetic multi-page PDF to `VirtualIppPrinter` and verifying rendered output via `PrintAssertions`; controlled opt-in `_universal` DNS-SD TXT verification (`pdl`, `rp`, `ty`, `UUID`) in an isolated test environment with confirmed service withdrawal on shutdown.
- **Non-goals:** Do **not** add Node.js/Java/Go as mandatory core dependencies; do **not** claim PWG IPP Everywhere™ or Apple AirPrint™ certification; do **not** change VirtRig's default `enable_mdns=False` / `allow_network_discovery=False` / `-n localhost` safety defaults.

## Reproduction & Verification Workflow

1. Start `VirtualIppPrinter` on an ephemeral loopback port (`ipp://localhost:<port>/ipp/print`).
2. From the unmodified non-Python IPP client, invoke `Get-Printer-Attributes`, submit a synthetic multi-page PDF (`Print-Job`), query `Get-Job-Attributes`, verify `Cancel-Job` or `MEDIA_OUT` error handling, and assert rendered page count + `/MediaBox` dimensions in VirtRig's `PrintJobStore`.
3. In an isolated lab environment (e.g., Linux `avahi-daemon` with `VIRTRIG_ALLOW_DISPOSABLE_MDNS_L3=1`), opt into `enable_mdns=True, allow_network_discovery=True, mdns_subtypes=("_universal",)` and verify `avahi-browse` / `ippfind` sees the expected TXT keys and removes the service cleanly after `printer.stop()`.

## Measurable Acceptance Criteria

1. Unmodified non-Python IPP client successfully queries capabilities, submits a synthetic multi-page PDF, and passes VirtRig `PrintAssertions` (exact page count, physical media dimensions, and zero orphan processes).
2. Controlled opt-in `_universal` DNS-SD TXT attributes (`pdl`, `rp`, `ty`, `UUID`) and clean teardown withdrawal are verified in an isolated test environment (skipped safely by default unless explicit opt-in env var is set).
3. `docs/audits/OS_PRINTING_COMPATIBILITY_REPORT.md` is updated with exact client library versions, licenses, commands, actual results, and honest non-certification boundaries.
4. All security defaults (`enable_mdns=False`, `allow_network_discovery=False`, loopback-only binding) remain strictly preserved.

## Testing Instructions

```bash
uv sync --dev --extra printing --extra printing-ipp
uv run pytest tests/test_ipp_virtual_printing.py tests/test_native_os_printing.py -v
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
```

## Security & Privilege Restrictions

- Never broadcast mDNS/DNS-SD advertisements by default or on production/public LANs.
- Require explicit double opt-in (`enable_mdns=True` + `allow_network_discovery=True`) and environment opt-in for any live discovery test.
- Synthetic documents only; zero elevated privileges required.
