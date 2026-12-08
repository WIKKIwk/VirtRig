---
description: "How to add or update a virtual hardware provider in VirtRig's catalog.json Hardware Hub with verified upstream evidence and least-privilege documentation."
---
# Contributing to the Hardware Hub

The [VirtRig Hardware Hub](../hardware-hub/index.md) is generated **automatically** from [`src/virtrig/hardware/catalog.json`](https://github.com/WIKKIwk/VirtRig/blob/main/src/virtrig/hardware/catalog.json) (schema `2.0`). You never edit generated provider pages by hand—update `catalog.json` once and regenerate the portal deterministically.

---

## 1. Adding or Updating a Hardware Provider Entry

1. Verify upstream details directly from primary sources: repository URL, SPDX license, latest release version, privilege requirements, driver-signing status, and OS enumeration behavior.
2. Add or update an object in `src/virtrig/hardware/catalog.json` using this minimal template:

```json
{
  "id": "example-provider",
  "name": "Example Virtual Hardware Provider",
  "category": "serial",
  "platforms": ["linux"],
  "interfaces": ["/dev/example0"],
  "upstream_implementation": "Short description of upstream mechanism",
  "source_url": "https://github.com/org/repo",
  "latest_version": "1.2.3",
  "capability_levels": ["L1", "L2"],
  "required_dependencies": ["example-cli"],
  "license": "MIT",
  "redistribution_restrictions": "Permissive MIT; freely redistributable.",
  "privileges": "unprivileged",
  "driver_signing": "none",
  "install_instructions": "How users install it safely without weakening OS security.",
  "detection_procedure": "Read-only check to detect presence.",
  "os_enumeration": true,
  "verification_status": "PARTIALLY VERIFIED",
  "independent_test_evidence": "Exact evidence observed (or state clearly if source-audited only).",
  "virtrig_integration": "How it composes with VirtRig (never claim built-in if external).",
  "capabilities": ["Verified capability 1"],
  "limitations": ["Honest limitation 1"],
  "test_procedure": "Reproducible command to verify behavior",
  "last_verified": "2026-12-08"
}
```

3. Keep `verification_status` strictly honest:
   - `VERIFIED`: Only when independently executed and observed on the target OS.
   - `PARTIALLY VERIFIED`: Source-audited or tested on a subset of platforms.
   - `UNSUPPORTED` / `NOT APPLICABLE`: Incompatible with default OS security (e.g., requires disabling Secure Boot, HVCI, or SIP) or archived upstream.

4. Regenerate the Hardware Hub and run validation:

```bash
uv sync --dev --group docs
uv run python scripts/generate_hardware_hub.py
uv run pytest tests/test_hardware_catalog.py -v
uv run zensical build --clean --strict
uv run python scripts/verify_docs_site.py
```

---

## 2. Submitting Platform Compatibility Evidence

Have access to a physical **Windows 11 (Secure Boot + HVCI)** machine or a local **Linux `dummy_hcd`** host? You can contribute high-impact verification reports without writing core Python code:
- Use the [Hardware Catalog Entry / Verification Report](https://github.com/WIKKIwk/VirtRig/issues/new?template=hardware_catalog_entry.yml) issue template, or open a PR updating `independent_test_evidence` in `catalog.json`.
- See open verification tasks [Issue #19](https://github.com/WIKKIwk/VirtRig/issues/19) (Windows 11 signed VCOM) and [Issue #20](https://github.com/WIKKIwk/VirtRig/issues/20) (Linux `dummy_hcd` Level 3 CDC ACM).

---

## 3. Adding Device Recipes, Troubleshooting, or Client Examples

- **New Device Recipe:** Only add recipes under `docs/portal/recipes/` backed by an existing, passing automated test (`tests/`). Validate every YAML profile via `virtrig validate`.
- **Troubleshooting or Docs Fixes:** Edit Markdown directly under `docs/portal/` and verify with `uv run zensical build --clean --strict` and `uv run python scripts/verify_docs_site.py`.
- **Independent Client Examples:** Place zero-VirtRig-import clients under `scripts/interop/` (see open [Issue #17](https://github.com/WIKKIwk/VirtRig/issues/17) for C++ / Qt `QSerialPort`).
