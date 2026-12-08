# Honest Public Adoption Baseline

**Snapshot Date:** 2026-12-08 (UTC, updated after PR #22 merge & GitHub Pages public launch)  
**Repository:** <https://github.com/WIKKIwk/VirtRig>  
**Documentation Portal:** <https://wikkiwk.github.io/VirtRig/> (live HTTPS via GitHub Pages Actions)  
**PyPI Project:** <https://pypi.org/project/virtrig/>  
**Latest Published Releases:** Stable **`v0.5.0`** (`pip install virtrig`, published `2026-12-07T10:32:12Z`) + Pre-Release **`v0.6.0-rc.1`** (`pip install --pre "virtrig==0.6.0rc1"`, published `2026-12-07T14:51:23Z` via OIDC Run `#47846360027`)

---

## 1. Executive Summary

VirtRig is a newly published public repository (created `2026-12-05T06:32:14Z`, 3 days old as of this baseline). As of `2026-12-08`:
- Stable release **`v0.5.0`** (`pip install virtrig`) and pre-release **`v0.6.0-rc.1`** (`pip install --pre "virtrig==0.6.0rc1"`) are live on PyPI and GitHub Releases.
- VirtRig has received and merged **three confirmed external contributor pull requests** from **three unique external contributors**:
  - [@suirindo](https://github.com/suirindo) — [PR #8](https://github.com/WIKKIwk/VirtRig/pull/8) (closing [Issue #2](https://github.com/WIKKIwk/VirtRig/issues/2), MT-SICS formatting boundary tests)
  - [@qorud02](https://github.com/qorud02) — [PR #9](https://github.com/WIKKIwk/VirtRig/pull/9) (closing [Issue #1](https://github.com/WIKKIwk/VirtRig/issues/1), Modbus V1.1b3 quantity & bit-packing boundary tests)
  - [@Tarun160706](https://github.com/Tarun160706) — [PR #22](https://github.com/WIKKIwk/VirtRig/pull/22) (closing [Issue #12](https://github.com/WIKKIwk/VirtRig/issues/12), CLI transport validation fixes & 17 regression tests)
- **Confirmed independent external production/CI integrations:** **`0`** as of `2026-12-08`.
- Recorded PyPI downloads and GitHub clones remain predominantly attributable to PyPI mirrors, package scanners/indexers, GitHub Actions CI matrix runs, and maintainer acceptance verification—**not** unique human users.

---

## 2. GitHub Repository Metrics (Collected via GitHub REST API, 2026-12-08)

| Metric | Observed Value | Interpretation / Attribution |
| :--- | :---: | :--- |
| Stars | `2` (`WIKKIwk`, `oydin-din-din`) | `1` external star (`@oydin-din-din`) |
| Forks | `4` (`suirindo/VirtRig`, `qorud02/VirtRig`, `Tarun160706/VirtRig`, `oydin-din-din/VirtRig`) | **4 confirmed external forks** (`3` resulted in merged PRs `#8`, `#9`, `#22`) |
| Watchers (`subscribers_count`) | `1` | Maintainer subscription (`WIKKIwk`) |
| Total Contributors | `4` (`WIKKIwk`, `qorud02`, `suirindo`, `Tarun160706`) | **3 confirmed unique external contributors** |
| External Merged PRs | `3` (`#8`, `#9`, `#22`) | All independently verified through `13/13` CI and merged cleanly |
| Open Community Issues | `16` (`#3`–`#7`, `#10`–`#11`, `#13`–`#21`) | All preserved open for external contributors (`5` labeled `good first issue`, `16` labeled `help wanted`); `3` issues closed (`#1`, `#2`, `#12`) |
| Repository Topics | `18 / 20` | Updated in Milestone 12 (`+serial-port`, `+virtual-serial-port`, `+socketcan`, `+can-bus`, `+plc`, `+pytest`) |
| Contributor Discovery Submissions | **Up For Grabs:** **LIVE** ([PR #6604](https://github.com/up-for-grabs/up-for-grabs.net/pull/6604) **merged**, `_data/projects/virtrig.yml` live `HTTP 200`); **CodeTriage:** **LIVE** (<https://www.codetriage.com/wikkiwk/virtrig>, verified `HTTP 200`, `1` subscriber, open issues synced) | Both P0/P1 contributor discovery directories are live; `goodfirstissue.dev` remains deferred until `>= 10` contributors |
| Traffic Views (14-day window) | `27` total / `23` unique | Recorded on `2026-12-05`; `2026-12-06`/`07` daily rollups pending GitHub aggregation |
| Traffic Clones (14-day window) | `189` total / `53` unique (`2026-12-05`: `178`/`46`; `2026-12-06`: `11`/`7`) | **Predominantly automated CI runners** (13-job GitHub Actions CI matrix + interop workflows across pushes) and maintainer runs—**not 53 external developers** |
| Top Referrers | `github.com` (`1` view / `1` unique) | No external blog, aggregator, or forum referrals yet |
| Top Paths | Overview (`8`), `ci.yml` (`5`), `/issues` (`4`), `/docs` (`4`), `CHANGELOG.md` (`3`) | Shows visitors checking CI health and open issues first |

### GitHub Release Asset Downloads (Observed 2026-12-07)

| Release Tag | Pre-Release | Published (UTC) | Asset Downloads (`whl` / `tar.gz` / `SHA256SUMS.txt`) | Attribution |
| :--- | :---: | :--- | :---: | :--- |
| `v0.6.0-rc.1` | Yes (RC) | `2026-12-07` | Newly published (`GitHub == PyPI == SHA256SUMS.txt` verified) | Post-publish verification |
| `v0.5.0` | **No (Stable / Latest)** | `2026-12-07T10:32:12Z` | `3` / `4` / `2` | Maintainer checksum/acceptance verification + automated release indexers |
| `v0.5.0-rc.1` | Yes | `2026-12-07T07:32:05Z` | `2` / `2` / `1` | Automated/maintainer verification |
| `v0.4.0-rc.1` | Yes | `2026-12-05T10:57:14Z` | `3` / `3` / `2` | Automated/maintainer verification |
| `v0.3.0-rc.1` | Yes | `2026-12-05T08:59:47Z` | `2` / `2` / `1` | Automated/maintainer verification |

---

## 3. PyPI Download Metrics (`pypistats.org` API, 2026-12-07)

*(Public `pypistats.org` aggregates currently cover `2026-12-05` through `2026-12-06`; `2026-12-07` `v0.5.0` installs are not yet reflected in daily rollups.)*

| Date (UTC) | Total Downloads (`with_mirrors`) | Downloads (`without_mirrors`) | Attribution Notes |
| :--- | :---: | :---: | :--- |
| `2026-12-05` | `713` | `238` | Launch day (`0.3.0rc1` & `0.4.0rc1`): PyPI mirrors (`bandersnatch`/CDNs), automated malware/metadata scanners, and maintainer clean-venv acceptance runs |
| `2026-12-06` | `65` | `25` | Post-release tail (automated scanners/mirrors + possible exploratory installs) |
| **Cumulative (`last_week` / `last_month`)** | **`778`** | **`263`** | **Downloads != unique human users** |

### Separating Automated Activity from Genuine Adoption
- **Mirrors & automated indexers:** `66.2%` (`515 / 778`) of total downloads came from PyPI mirrors, and new PyPI packages routinely observe `100–250` automated `without_mirrors` downloads on release days from security scanners, dependency graph bots, and archival crawlers.
- **CI & maintainer runs:** GitHub Actions matrix checkouts (`13` CI jobs + `2` interop jobs per commit) directly inflate GitHub clone counts (`189` clones / `53` unique runner IPs).
- **Confirmed external human signals to date:** `3` external GitHub accounts (`@suirindo`, `@qorud02`, `@Tarun160706`) forked the repo, solved real issues (`#2`, `#1`, `#12`), and merged verified PRs (`#8`, `#9`, `#22`); `@oydin-din-din` starred and forked the repo.
- **Confirmed independent external user integrations:** **`0`**.

---

## 4. Verification Criteria for Future Adoption Updates

Subsequent baseline snapshots will explicitly track:
1. Unique external contributors and merged PRs (excluding maintainer commits).
2. External user-opened issues (bugs, feature requests, hardware verification audits).
3. External stars, forks, and non-`github.com` traffic referrers (e.g., `up-for-grabs.net`, `codetriage.com`, technical forums).
4. Public external repositories depending on `virtrig` in `pyproject.toml`, `requirements*.txt`, or CI workflows.
5. `pypistats.org` `without_mirrors` trend lines *only* as secondary telemetry, always caveated against bots and CI caches.
