# Honest Public Adoption Baseline

**Snapshot Date:** 2026-12-09 (UTC, updated during Milestone 15 Real-World Application Compatibility)  
**Repository:** <https://github.com/WIKKIwk/VirtRig>  
**Documentation Portal:** <https://wikkiwk.github.io/VirtRig/> (live HTTPS via GitHub Pages Actions; `74` canonical pages)  
**PyPI Project:** <https://pypi.org/project/virtrig/>  
**Latest Published Stable Release:** **`v0.6.0`** (`pip install virtrig`, published `2026-12-08` via OIDC Run `#47973850066`; supersedes `v0.6.0-rc.1`; previous stable `v0.5.0`)

---

## 1. Executive Summary

VirtRig is a newly published public repository (created `2026-12-05T06:32:14Z`, 3 days old as of this baseline). As of `2026-12-08`:
- Stable release **`v0.6.0`** (`pip install virtrig`, no `--pre` needed) is live on PyPI and GitHub Releases (`Latest`), with PyPI's `Documentation` metadata pointing directly to <https://wikkiwk.github.io/VirtRig/>.
- VirtRig has received and merged **three confirmed external contributor pull requests** from **three unique external contributors**:
  - [@suirindo](https://github.com/suirindo) — [PR #8](https://github.com/WIKKIwk/VirtRig/pull/8) (closing [Issue #2](https://github.com/WIKKIwk/VirtRig/issues/2), MT-SICS formatting boundary tests)
  - [@qorud02](https://github.com/qorud02) — [PR #9](https://github.com/WIKKIwk/VirtRig/pull/9) (closing [Issue #1](https://github.com/WIKKIwk/VirtRig/issues/1), Modbus V1.1b3 quantity & bit-packing boundary tests)
  - [@Tarun160706](https://github.com/Tarun160706) — [PR #22](https://github.com/WIKKIwk/VirtRig/pull/22) (closing [Issue #12](https://github.com/WIKKIwk/VirtRig/issues/12), CLI transport validation fixes & 17 regression tests)
- **Confirmed independent external production/CI integrations:** **`0`** as of `2026-12-08`.
- **Documentation Portal Search Indexing & Traffic:** `73/73` canonical pages are publicly accessible (`HTTP 200` HTTPS) and discoverable via GitHub, PyPI, and `sitemap.xml`, with **`0` confirmed search-indexed pages** yet (`site:wikkiwk.github.io/VirtRig` = `0` on launch day) and no portal analytics traffic yet (zero third-party tracking scripts; Google Search Console setup instructions prepared in `docs/audits/SEARCH_DISCOVERABILITY_REPORT.md`).
- Recorded PyPI downloads and GitHub clones remain predominantly attributable to PyPI mirrors, package scanners/indexers, GitHub Actions CI matrix runs, and maintainer acceptance verification—**not** unique human users.

---

## 2. GitHub Repository Metrics (Collected via GitHub REST API, `2026-12-08`)

- **Source URLs:** `https://api.github.com/repos/WIKKIwk/VirtRig`, `/traffic/views`, `/traffic/clones`, `/traffic/popular/referrers`, `/traffic/popular/paths`, `/releases`

| Metric | Observed Value | Interpretation / Attribution |
| :--- | :---: | :--- |
| Stars | `2` (`WIKKIwk`, `oydin-din-din`) | `1` external star (`@oydin-din-din`) |
| Forks | `5` (`suirindo/VirtRig`, `qorud02/VirtRig`, `Tarun160706/VirtRig`, `oydin-din-din/VirtRig`, `yousseffaouzi/VirtRig`) | **5 confirmed external forks** (`3` resulted in merged PRs `#8`, `#9`, `#22`; `@yousseffaouzi` volunteered on [Issue #4](https://github.com/WIKKIwk/VirtRig/issues/4) on `2026-12-09`) |
| Watchers (`subscribers_count`) | `1` | Maintainer subscription (`WIKKIwk`) |
| Total Contributors | `4` (`WIKKIwk`, `qorud02`, `suirindo`, `Tarun1607-TT` / `@Tarun160706`) | **3 confirmed unique external contributors** |
| External Merged PRs | `3` (`#8`, `#9`, `#22`) | All independently verified through `13/13` CI and merged cleanly |
| Open Community Issues | `16` (`#3`–`#7`, `#10`–`#11`, `#13`–`#21`) | All preserved open for external contributors (`5` labeled `good first issue`, `16` labeled `help wanted`); `3` issues closed (`#1`, `#2`, `#12`) |
| Open Pull Requests | `0` | No pending external PRs as of `2026-12-08` |
| Repository Topics | `18 / 20` | Updated in Milestone 12 (`+serial-port`, `+virtual-serial-port`, `+socketcan`, `+can-bus`, `+plc`, `+pytest`) |
| Repository Website (`homepage`) | `https://wikkiwk.github.io/VirtRig/` | Live HTTPS portal via GitHub Pages Actions (`has_pages: true`) |
| Contributor Discovery Directories | **Up For Grabs:** **LIVE** ([PR #6604](https://github.com/up-for-grabs/up-for-grabs.net/pull/6604) **merged**, `_data/projects/virtrig.yml` `HTTP 200`); **CodeTriage:** **LIVE** (<https://www.codetriage.com/wikkiwk/virtrig>, `HTTP 200`) | Both P0/P1 contributor discovery directories are live; `goodfirstissue.dev` remains deferred until `>= 10` contributors |
| Traffic Views (`2026-11-23`–`2026-12-06` 14-day API window) | `27` total / `23` unique (`2026-12-05`) | GitHub Traffic API daily rollups lag 24–48h (`2026-12-07`/`08` not yet aggregated in API response) |
| Traffic Clones (`2026-11-23`–`2026-12-06` 14-day API window) | `189` total / `53` unique (`2026-12-05`: `178`/`46`; `2026-12-06`: `11`/`7`) | **Predominantly automated CI runners** (13-job CI matrix + interop workflows across pushes) and maintainer runs—**not 53 external developers** |
| Top Referrers | `github.com` (`1` view / `1` unique) | No external search, blog, or forum referrals yet |
| Top Paths | Overview (`8`), `ci.yml` (`5`), `/issues` (`4`), `/docs` (`4`), `CHANGELOG.md` (`3`) | Shows visitors checking CI health and open issues first |

### GitHub Release Asset Downloads (Observed `2026-12-08` via GitHub API)

| Release Tag | Pre-Release | Published (UTC) | Asset Downloads (`whl` / `tar.gz` / `SHA256SUMS.txt`) | Attribution |
| :--- | :---: | :--- | :---: | :--- |
| **`v0.6.0`** | **No (Stable / Latest)** | `2026-12-08` | Newly published (`GitHub == PyPI == SHA256SUMS.txt` verified) | Post-publish checksum verification |
| `v0.6.0-rc.1` | Yes (Superseded RC) | `2026-12-07` | `2` / `2` / `2` | Post-publish verification + automated indexers |
| `v0.5.0` | No (Previous Stable) | `2026-12-07` | `3` / `4` / `2` | Maintainer checksum/acceptance verification + automated release indexers |
| `v0.5.0-rc.1` | Yes | `2026-12-07` | `2` / `2` / `1` | Automated/maintainer verification |
| `v0.4.0-rc.1` | Yes | `2026-12-05` | `3` / `3` / `2` | Automated/maintainer verification |
| `v0.3.0-rc.1` | Yes | `2026-12-05` | `2` / `2` / `1` | Automated/maintainer verification |

---

## 3. PyPI Download Metrics (`pypistats.org` API, Observed `2026-12-08`)

- **Source URLs:** `https://pypistats.org/api/packages/virtrig/recent`, `https://pypistats.org/api/packages/virtrig/overall`
- **Reporting Window Available:** `2026-12-05` through `2026-12-07` UTC (`2026-12-08` `v0.6.0` installs are not yet in `pypistats.org` daily rollups).

| Date (UTC) | Total Downloads (`with_mirrors`) | Downloads (`without_mirrors`) | Attribution Notes |
| :--- | :---: | :---: | :--- |
| `2026-12-05` | `713` | `238` | Launch day (`0.3.0rc1` & `0.4.0rc1`): PyPI mirrors (`bandersnatch`/CDNs), automated malware/metadata scanners, and maintainer clean-venv acceptance runs |
| `2026-12-06` | `65` | `25` | Post-release tail (automated scanners/mirrors + possible exploratory installs) |
| `2026-12-07` | `968` | `265` | `v0.5.0-rc.1`, `v0.5.0` stable, and `v0.6.0-rc.1` publication day: mirror sync bursts, security/dependency indexers, and isolated acceptance tests |
| **Cumulative (`2026-12-05`–`2026-12-07`)** | **`1,746`** | **`528`** | **Downloads != unique human users** |

### Separating Automated Activity from Genuine Adoption
- **Mirrors & automated indexers:** `69.8%` (`1,218 / 1,746`) of total downloads came from PyPI mirrors, and every release day triggers `~200–270` automated `without_mirrors` downloads from security scanners, dependency graph bots, and archival crawlers.
- **CI & maintainer runs:** GitHub Actions matrix checkouts (`13` CI jobs + `2` interop jobs + `2` docs jobs per commit) directly inflate GitHub clone counts (`189` clones / `53` unique runner IPs).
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
