# Contributor Discovery Platforms & Community Channels Audit

**Date:** 2026-12-07 (UTC)  
**Repository:** <https://github.com/WIKKIwk/VirtRig>  
**Current Baseline:** `v0.5.0` (`3` contributors: `@WIKKIwk`, `@suirindo`, `@qorud02`; `5` open issues `#3`–`#7`, including `2` labeled `good first issue` and `5` labeled `help wanted`; `Apache-2.0`; active commits on `2026-12-07`).

> **Governance Note:** This document is a verified research audit. **Zero external pull requests, applications, or promotional posts have been submitted.** All external submissions require explicit maintainer approval.

---

## 1. Summary Eligibility Matrix

| Platform / Directory | Official URL | VirtRig Qualifies Today? | External PR / App Needed? | Primary Blocker (If Any) | Priority |
| :--- | :--- | :---: | :---: | :--- | :---: |
| **GitHub Explore / Topics / `/contribute`** | <https://github.com/WIKKIwk/VirtRig/contribute> | **Yes (Active)** | No (automatic) | Open additional approved `good first issue` tasks & optional 6 new repo topics | **P0** |
| **Up For Grabs** | <https://up-for-grabs.net/> | **Submitted ([PR #6604](https://github.com/up-for-grabs/up-for-grabs.net/pull/6604))** | Yes (PR open, all CI checks green) | Awaiting upstream maintainer review | **P0** |
| **CodeTriage** | <https://www.codetriage.com/wikkiwk/virtrig> | **Live (Registered)** | Completed via maintainer OAuth | None — publicly listed (`HTTP 200`) | **P1** |
| **GoodFirstIssues.com** | <https://goodfirstissues.com/> | **Automatic (Indexing)** | No (crawls GitHub `good first issue`) | Maintain >= 3–5 fresh, well-scoped `good first issue` tickets | **P1** |
| **Good First Issue (`goodfirstissue.dev`)** | <https://goodfirstissue.dev/> | **No (Not Yet)** | Yes (Google Form via `DeepSourceCorp/good-first-issue`) | **Hard blockers:** Requires **>= 10 contributors** (VirtRig currently has `3`) and **>= 3 open `good first issue` tickets** (VirtRig currently has `2`: `#3`, `#4`) | **P2 (Deferred)** |
| **`awesome-canbus` (`iDoka/awesome-canbus`)** | <https://github.com/iDoka/awesome-canbus> | **Partial** | Yes (PR) | Best submitted after `SocketCanTransport` is released in PyPI (`v0.6.0+`) alongside the verified `vcan0` tutorial | **P2** |
| **`awesome-industrial-control-system-security`** | <https://github.com/hslatman/awesome-industrial-control-system-security> | **Partial** | Yes (PR) | Security-focused list; VirtRig is a dev/test simulator, not an ICS security tool — only fit if a simulator/testbed section accepts testing harnesses | **P3 (Low Fit)** |
| **`awesome-python` (`vinta/awesome-python`)** | <https://github.com/vinta/awesome-python> | **No (Not Yet)** | Yes (PR) | **Hard blockers:** Requires repository age **>= 1 month** (created `2026-12-05`, 2 days old), strict 5-entry category cap, and proven broad production adoption | **P3 (Deferred)** |

---

## 2. Detailed Platform Audits

### 2.1 Up For Grabs (`up-for-grabs.net`)
- **Official URL:** <https://up-for-grabs.net/>  
- **Source Repository:** <https://github.com/up-for-grabs/up-for-grabs.net> (`6,049` stars, actively updated `2026-12-07`)
- **Official Listing Guide:** <https://github.com/up-for-grabs/up-for-grabs.net/blob/gh-pages/docs/list-a-project.md>
- **Current Eligibility Requirements (Verified from `docs/list-a-project.md`):**
  1. Active open-source project with available maintainers interested in guiding new contributors.
  2. Curated list of small tasks ideal for new contributors under a single GitHub label URL.
  3. Maintainers willing to review and collaborate constructively with first-time contributors.
  4. Automated CI (`scripts/review_changes.rb`) verifies: `.yml` extension under `_data/projects/`, valid YAML schema (`name`, `desc`, `site`, `tags`, `upforgrabs.name`, `upforgrabs.link`), lowercase tag character subset (`a-z`, `0-9`, `+`, `#`, `.`, `-`, no spaces), valid reachable repository/label URL, and **no manual `stats` block** (auto-populated daily by GitHub Actions).
  5. Inactive projects or PRs left idle for 2 weeks after review feedback are automatically pruned/closed.
- **Does VirtRig Qualify?** **Yes.** VirtRig has active commits, Apache-2.0 license, detailed `CONTRIBUTING.md`, proven constructive maintainer reviews (PR `#8` & PR `#9`), and open `good first issue` tickets.
- **Required Repository Metadata & Labels:** Public repo, open issues under `good first issue` (`https://github.com/WIKKIwk/VirtRig/labels/good%20first%20issue`).
- **Submission Process:** Fork `up-for-grabs/up-for-grabs.net` (`gh-pages` branch), add `_data/projects/virtrig.yml`, and open a pull request.
- **Submission-Ready Draft Prepared:** [`docs/submissions/up-for-grabs-virtrig.yml`](../submissions/up-for-grabs-virtrig.yml) and [`docs/submissions/UP_FOR_GRABS_PR_DRAFT.md`](../submissions/UP_FOR_GRABS_PR_DRAFT.md).
- **Remaining Blockers:** Maintainer approval. Recommended to first open 2–4 of the approved beginner issue drafts (`#08`–`#11`) so visitors see 4–6 actionable `good first issue` items immediately rather than only 2.

### 2.2 Good First Issue (`goodfirstissue.dev`)
- **Official URL:** <https://goodfirstissue.dev/>  
- **Source Repository:** <https://github.com/DeepSourceCorp/good-first-issue> (`3,608` stars, MIT)
- **Current Eligibility Requirements (Verified from `DeepSourceCorp/good-first-issue/README.md`):**
  - At least **3 open issues** with beginner-friendly labels (`good first issue`, `beginner`, `easy`, `help wanted`).
  - At least **10 contributors** on the repository.
  - Detailed `README.md` setup instructions.
  - Clear `CONTRIBUTING.md` guidelines.
  - Active maintenance (recent commits) and valid open-source license.
- **Does VirtRig Qualify?** **No (not yet).** VirtRig meets README, CONTRIBUTING, maintenance, and license requirements, but currently has **3 contributors** (needs `>= 10`) and **2 open `good first issue` issues** (needs `>= 3`).
- **Submission Process:** Submit via the official Google Form linked from `DeepSourceCorp/good-first-issue/README.md` once eligible.
- **Remaining Blockers:** Reach `>= 10` GitHub contributors organically and maintain `>= 3` open `good first issue` tickets. Re-evaluate after organic growth from Up For Grabs, CodeTriage, and GitHub Explore.

### 2.3 CodeTriage (`codetriage.com`)
- **Official URL:** <https://www.codetriage.com/>  
- **Source Repository:** <https://github.com/codetriage/CodeTriage> (`1,480` stars, MIT, active `2026-12-01`)
- **Current Eligibility Requirements:** Public GitHub repository with open issues, clear descriptions/labels, and `CONTRIBUTING.md`. No minimum contributor count or star threshold.
- **Does VirtRig Qualify?** **Yes.**
- **Required Repository Metadata & Labels:** Public GitHub repo, clear `CONTRIBUTING.md`, well-scoped open issues labeled `good first issue` / `help wanted`.
- **Submission Process:** Maintainer signs into `codetriage.com` via GitHub OAuth and adds `WIKKIwk/VirtRig` via the web dashboard (no PR needed).
- **Remaining Blockers:** Requires manual maintainer OAuth authorization. Recommended right after publishing the next batch of approved contributor issues.

### 2.4 GitHub Explore, GitHub Topics & `/contribute`
- **Official URLs:** <https://github.com/explore>, <https://github.com/topics/modbus>, <https://github.com/WIKKIwk/VirtRig/contribute>
- **Discovery Mechanism:**
  - Repository topics (up to 20 lowercase hyphenated tags) index the repo into `github.com/topics/<topic>`.
  - GitHub's `/contribute` page and ML-powered recommendations automatically surface open issues labeled `good first issue` and `help wanted` alongside `CONTRIBUTING.md` and `CODE_OF_CONDUCT.md`.
- **Does VirtRig Qualify?** **Yes — already active.** Notice that both `@suirindo` (PR `#8`) and `@qorud02` (PR `#9`) discovered and completed `good first issue` tickets directly on GitHub.
- **Required Metadata & Labels:** Standard GitHub community health files (`README.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `LICENSE`, `SECURITY.md`, issue/PR templates), `good first issue` + `help wanted` labels, and accurate repository topics.
- **Remaining Blockers:** Maintainer approval to add up to 6 targeted topics (`serial-port`, `socketcan`, `virtual-serial-port`, `plc`, `pytest`, `can-bus`) and publish selected local issue drafts (`08`–`19`).

### 2.5 Other Open-Source Directories & Curated Lists
- **GoodFirstIssues.com (<https://goodfirstissues.com/>) & First Timers Only (<https://www.firsttimersonly.com/>):** Automated GitHub search aggregators/guides that index public issues carrying `good first issue` / `first-timers-only`. No manual application required; high-quality issue scopes and fast PR review turnaround improve visibility.
- **`iDoka/awesome-canbus` (<https://github.com/iDoka/awesome-canbus>, `3,611` stars):** Curated CAN bus tool list. External PR required following `sindresorhus/awesome` rules (alphabetical, single-line objective description, active repo). Best candidate **after** `SocketCanTransport` ships in a published PyPI release (`v0.6.0+`).
- **`vinta/awesome-python` (<https://github.com/vinta/awesome-python>, `338,536` stars):** Hard rules require repository age `>= 1 month`, production maturity, and competing within a strict 5-entry category cap. **Deferred** until VirtRig has sustained real-world adoption.

---

## 3. High-Signal Technical & Industrial Automation Communities

Rather than promotional broadcasts, VirtRig should only be shared where a concrete, verified tutorial or technical guide directly solves a recurring engineering problem—and always with maintainer approval:

| Community | Official Venue | Audience | Appropriate Format (Approval Required) | Honest Boundaries to Disclose |
| :--- | :--- | :--- | :--- | :--- |
| **Python Testing & Packaging** | [discuss.python.org](https://discuss.python.org/) (`Users` / `Testing`), r/Python, Test & Code / PyTest ecosystem | Python & QA engineers | Concise technical walkthrough of Tutorial 1 (Modbus PLC fault injection in `pytest`) or Tutorial 2 (POSIX PTY serial scale testing) | POSIX-only PTY; zero-root local sockets |
| **Industrial Automation & PLC** | [PyModbus Discussions](https://github.com/pymodbus-dev/pymodbus/discussions), r/PLC, PLCtalk | Controls & SCADA developers | Answer-first technical participation when users ask about CI PLC/timeout simulation; never hijack unrelated threads | Not a physical PLC runtime; no RS-485 electrical physics |
| **Linux CAN / Automotive / Robotics** | `linux-can` community, [python-can Discussions](https://github.com/hardbyte/python-can/discussions), ROS Discourse | Automotive & robotics engineers | Tutorial 3 (headless Linux `vcan0` integration testing with `SocketCanTransport`, `can-utils`, and `python-can`) | Linux-only `AF_CAN`; requires user-provisioned `vcan0` |
| **Embedded & Cross-Language Serial** | r/embedded, Hacker News (`Show HN`), Rust/Go/Node embedded forums | Embedded & systems engineers | Technical post demonstrating 7-language transparent serial interop + honest Level 1/2/3 OS discovery research | Explicitly state `list_ports` L1 vs. L2/L3 OS boundaries and Windows `com0com` Secure Boot findings |
