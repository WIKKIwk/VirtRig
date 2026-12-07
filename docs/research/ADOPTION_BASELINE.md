# Honest Public Adoption Baseline

**Snapshot Date:** 2026-12-07 (UTC)  
**Repository:** <https://github.com/WIKKIwk/VirtRig>  
**PyPI Project:** <https://pypi.org/project/virtrig/>  
**Latest Published Release:** `v0.5.0` (`virtrig==0.5.0`, first stable release published `2026-12-07`)

---

## 1. Executive Summary

VirtRig is a newly published public repository (created `2026-12-05`, 2 days old as of this baseline). As of `2026-12-07`, VirtRig has published its first stable release (`v0.5.0`) and received and merged **two confirmed external contributor pull requests**: [@suirindo](https://github.com/suirindo) ([PR #8](https://github.com/WIKKIwk/VirtRig/pull/8), closing [Issue #2](https://github.com/WIKKIwk/VirtRig/issues/2)) and [@qorud02](https://github.com/qorud02) ([PR #9](https://github.com/WIKKIwk/VirtRig/pull/9), closing [Issue #1](https://github.com/WIKKIwk/VirtRig/issues/1)). There are still zero confirmed external production integrations, and recorded download/clone numbers remain predominantly attributable to PyPI mirrors, package indexers/bots, GitHub Actions CI matrix runs, and maintainer acceptance verification.

This document establishes an honest, uninflated baseline for tracking future genuine community adoption.

---

## 2. GitHub Repository Metrics (Collected via GitHub REST API, 2026-12-07)

| Metric | Observed Value | Interpretation / Attribution |
| :--- | :---: | :--- |
| Stars | `1` | Early baseline (not an indicator of external adoption) |
| Forks | `2` (`suirindo/VirtRig`, `qorud02/VirtRig`) | **2 confirmed external forks** created for [PR #8](https://github.com/WIKKIwk/VirtRig/pull/8) and [PR #9](https://github.com/WIKKIwk/VirtRig/pull/9) |
| Watchers (`subscribers_count`) | `1` | Maintainer subscription (`WIKKIwk`) |
| Total Contributors | `3` (`WIKKIwk`, `qorud02`, `suirindo`) | **2 confirmed external contributors** ([@suirindo](https://github.com/suirindo), [PR #8](https://github.com/WIKKIwk/VirtRig/pull/8); [@qorud02](https://github.com/qorud02), [PR #9](https://github.com/WIKKIwk/VirtRig/pull/9)) |
| Issues (Open / Closed) | `5` open / `2` closed | `#3`–`#7` open for contributors; `#1` closed by PR `#9` and `#2` closed by PR `#8` |
| Pull Requests (Open / Merged) | `0` / `2` | **2 merged external PRs** ([PR #8](https://github.com/WIKKIwk/VirtRig/pull/8) by `@suirindo`, [PR #9](https://github.com/WIKKIwk/VirtRig/pull/9) by `@qorud02`) |
| Traffic Views (14-day window) | `27` total / `23` unique | Mostly initial post-launch indexing and repo checks (`2026-12-05`; `2026-12-06/07` daily rollups pending) |
| Traffic Clones (14-day window) | `178` total / `46` unique | **Predominantly automated CI runners** (13-job GitHub Actions matrix × multiple pushes) and maintainer dry runs—**not 46 external developers** |
| Top Referrers | `github.com` (`1` view / `1` unique) | No external blog, forum, or aggregator referrals yet |

### GitHub Release Asset Downloads

| Release Tag | Pre-Release | Asset Downloads (`whl` / `tar.gz` / `SHA256SUMS.txt`) | Attribution |
| :--- | :---: | :---: | :--- |
| `v0.3.0-rc.1` | Yes | `1` / `1` / `1` | Automated/maintainer verification |
| `v0.4.0-rc.1` | Yes | `2` / `2` / `2` | Automated/maintainer verification |
| `v0.5.0-rc.1` | Yes | `1` / `1` / `1` | Newly published (`2026-12-07`) |

---

## 3. PyPI Download Metrics (`pypistats.org` API, 2026-12-07)

*(Note: `api.pepy.tech` requires an API key (`HTTP 401`) and was not queried; public `pypistats.org` data covers `2026-12-05` through `2026-12-06`, with `2026-12-07` (`0.5.0rc1`) not yet rolled up into daily aggregates.)*

| Date (UTC) | Total Downloads (`with_mirrors`) | Downloads (`without_mirrors`) | Notes |
| :--- | :---: | :---: | :--- |
| `2026-12-05` | `713` | `238` | Initial `0.3.0rc1` & `0.4.0rc1` release day: PyPI mirrors (`bandersnatch`/CDNs), security scanners, dependency indexers, and maintainer clean-venv acceptance runs |
| `2026-12-06` | `65` | `25` | Post-release tail (automated scanners/mirrors + potential exploratory installs) |
| **Cumulative (`last_week`)** | **`778`** | **`263`** | **Downloads != unique users** |

### Why Raw PyPI Counts Must Not Be Treated as User Adoption
- **Mirrors & scanners:** Over 66% of downloads (`515 / 778`) came from known mirrors (`with_mirrors - without_mirrors`), and newly published PyPI packages routinely receive 100–250 automated downloads on day 1 from malware scanners, package-analysis pipelines, and metadata crawlers even with zero human users.
- **Maintainer & CI runs:** Isolated PyPI acceptance testing (`uv pip install --no-cache virtrig==...`) directly accounts for a portion of `without_mirrors` installs.
- **Confirmed independent external integrations:** **`0`** as of `2026-12-07`.

---

## 4. What Genuine External Adoption Looks Like Going Forward

Future progress will be measured by **verifiable human engineering signals**, not raw download counts:
1. External issues or bug reports opened by non-maintainer GitHub accounts.
2. External pull requests closing any of issues `#1`–`#7` or adding real device profiles/adapters.
3. Public external repositories declaring `virtrig` in `pyproject.toml`, `requirements-dev.txt`, or CI workflows.
4. Independent technical feedback from industrial automation, embedded, or Python testing engineers.
