# Community Growth & Developer Adoption Strategy

**Date:** 2026-12-07 (UTC)  
**Baseline Release:** `v0.5.0` (First Stable Release on PyPI)  
**Guiding Principle:** *Build an ecosystem engineers genuinely want to use and contribute to—never optimize for artificial stars, vanity metrics, or low-value issue counts.*

---

## 1. Strategic Positioning

VirtRig fills a concrete, documented gap between two flawed extremes in hardware-dependent software testing:
- **In-process mocks** hide real wire framing, byte-order, CRC, socket timeout, and disconnect bugs.
- **Physical test benches and GUI simulators** block parallel CI, cost hardware budget, and cannot deterministically reproduce rare failure modes.

By combining a **lightweight, Apache-2.0, zero-privilege simulation core** with an **evidence-audited 35-provider virtual hardware knowledge base**, VirtRig serves two complementary audiences:
1. **Application & QA Engineers** who want to drop `pip install virtrig` into `pytest` or CI (`virtrig run`) to test Modbus PLCs, serial weighing scales, custom TCP/PTY devices, and Linux `vcan` nodes.
2. **Systems, Embedded, and Multi-Language Contributors** (Python, Rust, C/C++, Go, JS/TS, C#, Java, Linux, Windows, QA, Docs) who can contribute real device profiles, hardware catalog entries, platform verification benches, capture importers, and protocol plugins **without modifying the simulation core**.

---

## 2. Four Pillars of Sustainable Growth

### Pillar 1: Low-Friction, High-Clarity Contribution Paths
- **Keep existing issues `#3`–`#7` untouched** for external contributors.
- **Staged issue pipeline (`docs/issues/08`–`19`):** Maintain a balanced portfolio of **Beginner (4)**, **Intermediate (5)**, and **Advanced (3)** tasks backed by verified upstream GitHub issues and primary specifications.
- **Zero-core-edit contribution tracks:** Explicitly document in `CONTRIBUTING.md` how contributors can land high-value PRs in 30–60 minutes by adding:
  - Declarative YAML device profiles (`examples/profiles/`).
  - Audited external hardware provider entries (`src/virtrig/hardware/catalog.json`, schema 2.0).
  - Platform verification evidence (Windows 11 signed VSP, Linux `dummy_hcd`, SocketCAN CAN FD).
  - Cross-language independent client examples (`scripts/interop/`).
  - Documentation and verified compatibility recipes.
- **Fast, respectful maintainer reviews:** Follow the welcoming review standard established in PR `#8` (`@suirindo`) and PR `#9` (`@qorud02`)—distinguish blocking CI defects from style nits, never rewrite contributor branches uninvited, and attribute every contributor in `README.md`, `CHANGELOG.md`, and `STATUS.md`.

### Pillar 2: Accurate Search-Aligned Discoverability
- Align `README.md`, `pyproject.toml`, and `docs/GITHUB_METADATA.md` with the actual terms developers search for (`virtual serial port testing`, `Modbus simulator`, `PLC simulation`, `virtual CAN bus`, `SocketCAN`, `hardware integration testing in CI`, `traffic recording and replay`).
- Publish an explicit **Capability Maturity Matrix** in `README.md` separating Fully Implemented, Independently Verified, External Provider Integrations, Research-Only, and Explicitly Unsupported features. Honesty builds long-term engineering trust faster than hype.

### Pillar 3: Executable, Problem-First Technical Tutorials
- Ship three copy-paste-runnable tutorials under `docs/tutorials/` backed by executable configs and zero-VirtRig-import clients under `examples/tutorials/`:
  1. **Testing a Modbus application without a physical PLC** (TCP + `pymodbus` + fault recovery).
  2. **Testing a serial weighing scale application without physical hardware** (POSIX PTY + `mt_sics` + failure modes).
  3. **Running virtual CAN integration tests with Linux SocketCAN and `vcan0`** (`socketcan` + `AF_CAN` / `can-utils` + `python-can`).
- Keep concise community-ready technical summaries in `docs/tutorials/README.md` for maintainer review prior to any external sharing.

### Pillar 4: Phased External Discovery (Maintainer-Gated)

| Phase | Trigger / Precondition | Concrete Actions (All Require Maintainer Approval) | Target Outcome |
| :--- | :--- | :--- | :--- |
| **Phase 1: Issue & Metadata Readiness** | Immediately after Milestone 11 merges | Publish 4–6 prioritized drafts from `docs/issues/08`–`19` on GitHub; update GitHub repo topics (add 6 topics); verify `/contribute` shows >= 5 `good first issue` tickets. | Balanced multi-language backlog ready for newcomers. |
| **Phase 2: Contributor Aggregators** | >= 4 open `good first issue` tickets live | Open prepared PR to `up-for-grabs/up-for-grabs.net` (`_data/projects/virtrig.yml`); register `WIKKIwk/VirtRig` on `codetriage.com` via GitHub OAuth. | Organic discovery by active open-source contributors. |
| **Phase 3: Technical Adoption Outreach** | Tutorials verified in CI (`v0.5.0` / next release) | Publish verified tutorial walkthroughs (one at a time, non-promotional, answering real problems) on Python Discuss, embedded/PLC communities, and Show HN. | First genuine external user bug reports and CI integrations. |
| **Phase 4: Established Directories** | >= 10 contributors & next PyPI release (`v0.6.0+`) | Apply to `goodfirstissue.dev` (`DeepSourceCorp/good-first-issue`); submit `SocketCanTransport` listing to `iDoka/awesome-canbus`. | Compounding ecosystem visibility backed by real maturity. |

---

## 3. Anti-Goals & Integrity Guardrails

VirtRig will **never**:
- Buy, trade, or artificially solicit GitHub stars, forks, or dummy PRs.
- Spam unrelated GitHub issues, Stack Overflow threads, or forums with generic advertisements.
- Count PyPI mirror downloads or CI runner clones as unique human users.
- Ship unsigned kernel drivers or tell users to disable Windows Secure Boot, HVCI, or macOS SIP.
- Close or hoard beginner/intermediate community issues internally just to increase commit velocity.

---

## 4. Health Metrics Tracked Honestly

Progress is reviewed periodically in [`docs/research/ADOPTION_BASELINE.md`](ADOPTION_BASELINE.md) using strictly verifiable signals:
- Unique external contributors and merged external PRs (currently: `2` — `@suirindo`, `@qorud02`).
- External user-filed issues, bug reports, and platform verification audits.
- Median time-to-first-review on external PRs (target: `< 48 hours`).
- Public repositories referencing `virtrig` in `pyproject.toml`, `requirements-dev.txt`, or CI workflows.
- Clean separation of PyPI `without_mirrors` downloads and GitHub clones from confirmed external human usage.
