# ADR-0001: Open-Source License Evaluation (MIT vs. Apache-2.0)

- **Status:** Accepted — **Apache-2.0** approved by project maintainer
- **Date:** 2026-12-05

## Context

VirtRig is intended to be an independent, community-driven open-source hardware integration testing platform used by individual developers, startups, industrial automation teams, and enterprise engineering organizations.

Our ecosystem research (`docs/research/COMPETITOR_MATRIX.md`) revealed two licensing anti-patterns in this domain:
1. **Copyleft friction:** `sinstruments` (GPL-3.0) and `conpot` (GPL-2.0) introduce compliance hurdles when commercial organizations want to embed or extend a simulator inside proprietary CI tooling.
2. **Missing license:** `ics-mockery` omits a `LICENSE` file altogether, defaulting to "all rights reserved" and blocking safe open-source or enterprise adoption.

To maximize adoption and community contributions, VirtRig should adopt a well-known OSI-approved **permissive** license. The two primary candidates are **MIT** and **Apache-2.0**.

---

## Trade-Off Analysis

| Criterion | MIT License | Apache License 2.0 |
| :--- | :--- | :--- |
| **Simplicity & Readability** | Very short (~170 words); immediately understood by individual developers and hobbyists. | Longer legal text; standard in enterprise open source (CNCF, Apache, WireMock). |
| **Explicit Patent Grant** | **No** explicit patent license grant (relies on implied patent license theories). | **Yes** (Section 3): Explicit royalty-free patent grant from contributors to users, plus a patent retaliation clause if a user initiates patent litigation over the software. |
| **Trademark Protection** | Silent on trademarks. | **Explicit** (Section 6): Clarifies that the license does not grant permission to use project trade names or trademarks. |
| **Change Attribution / `NOTICE`** | Requires preserving copyright & permission notice only. | Requires documenting significant modifications to files and preserving any `NOTICE` file. |
| **Compatibility with Ecosystem Dependencies** | Compatible with BSD-3-Clause (`pymodbus`), MIT (`pydantic`, `PyYAML`, `pytest`, `toxiproxy`), PSF (Python). | Compatible with BSD-3-Clause, MIT, PSF, and GPLv3 (note: Apache-2.0 is compatible with GPLv3, though incompatible with GPLv2-only). |
| **Enterprise Legal Review Speed** | Fast for small tools; some hardware/industrial enterprises prefer Apache-2.0 specifically for patent clarity. | Frequently the preferred default in enterprise/industrial legal policies because of explicit patent and contributor protections. |

---

## Recommendation

**Recommended option: Apache-2.0** (with **MIT** as a strong, low-friction alternative).

**Rationale:** Because VirtRig targets industrial automation, medical/laboratory instrumentation, and embedded hardware ecosystems—sectors with dense patent portfolios—**Apache-2.0** provides stronger legal safety for both contributors and enterprise adopters via its explicit patent grant and trademark boundary, while remaining fully permissive (no copyleft obligations) and compatible with every planned dependency (`pydantic` MIT, `PyYAML` MIT, `pymodbus` BSD-3-Clause, `pytest` MIT).

If the project prefers maximal minimalism and zero `NOTICE`/modification-notice friction for hobbyist contributors, **MIT** is a completely viable alternative.

---

## Decision

**Accepted license: Apache-2.0.**

Implemented in Milestone 2:
1. Added canonical [`LICENSE`](../../LICENSE) and [`NOTICE`](../../NOTICE) files to the repository root.
2. Updated `license = "Apache-2.0"` and `license-files` metadata in [`pyproject.toml`](../../pyproject.toml).
3. Verified all runtime dependencies (`pydantic` MIT, `PyYAML` MIT, `pymodbus` BSD-3-Clause, `typing-extensions` PSF-2.0) are compatible with Apache-2.0 via `scripts/audit_licenses.py`.
