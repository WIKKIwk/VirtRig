# Add Cross-Language IPP Client Interoperability & Controlled mDNS/AirPrint Discovery Tests

**Difficulty:** Intermediate  
**Target Expertise:** Go / Java / Node.js / .NET IPP Clients, DNS-SD / Avahi / Bonjour, Testing  
**Recommended GitHub Labels:** `help wanted`, `testing`, `printing`, `interop`

---

## Actual Developer Problem
VirtRig's `VirtualIppPrinter` is verified live with CUPS `ipptool`, CUPS `lp`/`lpr`, and Python `pyipp`. ERP, WMS, and enterprise backends frequently print over IPP from **Java** (`javax.print` / `jipp`), **Node.js** (`ipp`), **Go**, or **.NET**, and macOS/Linux desktop workflows rely on controlled **DNS-SD / AirPrint (`_universal._sub._ipp._tcp`)** TXT records in isolated lab networks.

## Relevant Files and Architecture
- `src/virtrig/printing/ipp.py` — `IppPrinterConfig` (`enable_mdns`, `allow_network_discovery`, `mdns_subtypes`).
- `src/virtrig/printing/os_integration.py` — `discover_ipp_services_ippfind()`.
- `tests/test_native_os_printing.py` — Disposable L2/L3 integration test patterns.
- `docs/audits/OS_PRINTING_COMPATIBILITY_REPORT.md`.

## Acceptance Criteria
1. Add at least one reproducible, unmodified non-Python IPP client example (e.g., Node.js `ipp`, Java `jipp`, or Go IPP client) submitting a multi-page synthetic PDF to `VirtualIppPrinter` and verifying output via `PrintAssertions`.
2. Verify controlled opt-in `_universal` DNS-SD TXT record attributes (`pdl`, `rp`, `ty`, `UUID`) in an isolated test environment without broadcasting on production LANs, confirming clean withdrawal on shutdown.
3. Document any OS or client-library transformations (e.g., PDF vs. PWG Raster negotiation, copy collation) honestly without claiming PWG IPP Everywhere or Apple AirPrint certification.
4. Preserve all existing security defaults (`enable_mdns=False`, `allow_network_discovery=False`, loopback-only `-n localhost`).
