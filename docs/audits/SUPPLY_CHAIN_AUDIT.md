# Supply-chain audit

**12 December 2026 UTC · Milestone 25**
Baseline [d6b7e4c](https://github.com/WIKKIwk/VirtRig/tree/d6b7e4c) ·
[Reviewed code and lock](https://github.com/WIKKIwk/VirtRig/tree/ecec326e8378f9abe74340d6fa036aae70bc258c) ·
[Lifecycle qualification](SIMULATION_LIFECYCLE_RELIABILITY_REPORT.md)

The previous audit covered a subset of the environment installed on one host.
The repository now checks **39 distinct Python package-version pairs** across
the universal lock, including platform and Python-version alternatives. OSV
returned **zero matches** for those exact versions and the nine distinct direct
Action commits. Two license notices need attention. The external renderer proposal
and the application clients have separate findings below.

## What changed

### Test tooling

The baseline installed `pytest 8.4.2` with `pytest-asyncio 0.26.0`. The
development constraint excluded pytest 9. Both
[GHSA-6w46-j5rx-g56g](https://github.com/advisories/GHSA-6w46-j5rx-g56g)
and [PYSEC-2026-1845](https://osv.dev/vulnerability/PYSEC-2026-1845) refer
to **one finding**, CVE-2025-71176. The affected range is below 9.0.3.
Predictable temporary directory handling on UNIX exposes a local denial-of-service
risk and possible privilege escalation. The version match is confirmed.
Exploitability in any particular runner or developer account was not tested.

The development group now requires `pytest>=9.0.3,<10`. The lock selects
`pytest 9.2.0` and `pytest-asyncio 1.5.0`. The isolated application runner
also checks the new requirement as part of its environment fingerprint.
The core wheel has no pytest requirement. Its pytest plugin is available to
users who install pytest separately. Updating this repository does not update
other projects' test environments.

### Python dependencies

[scripts/_dependency_inventory.py](../../scripts/_dependency_inventory.py)
walks the roots in [uv.lock](../../uv.lock), follows transitive edges, checks
registry and artifact hash declarations and rejects unclassified packages.
Counts overlap across roots. Each package and version is queried once.

| Root | Direct | Transitive | Locked contents or purpose |
| --- | ---: | ---: | --- |
| Core | 3 | 4 | Pydantic 2.14.4, PyYAML 6.0.4, pymodbus 3.16.3. The closure adds annotated-types 0.8.0, pydantic-core 2.50.5, typing-extensions 4.16.0 and typing-inspection 0.4.5. |
| `printing` | 4 | 0 | Pillow 13.0.0, python-barcode 0.16.1, Segno 1.6.6 and zxing-cpp 3.2.1 |
| `printing-ipp` | 2 | 0 | Pillow 13.0.0 and pypdfium2 5.15.2. CUPS tools come from the host. |
| Development | 7 | 9 | pytest, pytest-asyncio, Ruff, mypy, PyYAML stubs, psutil and its stubs. psutil 7.2.2 measures process resources on all three CI platforms. |
| Documentation | 1 | 11 | Zensical 0.1.5 and its tooling, including two marker-dependent pymdown-extensions versions |
| Build | 1 | 5 | Hatchling 1.33.0, packaging 26.4, pathspec 1.1.1, pluggy 1.7.0, tomlkit 0.15.3 and trove-classifiers 2026.9.21.13 |

The build group mirrors `build-system.requires`. uv's build constraints pin the
backend closure. CI builds from the locked build group without a second isolated
resolution. The sdist carries the lock. A third-party installer can still resolve
different versions within the published metadata ranges. The lock describes the
reviewed environment. Re-audit an independently resolved environment.

### License review

The [license check](../../scripts/audit_licenses.py) uses exact-version
distribution metadata or PyPI metadata for an absent version after matching
an artifact digest in the lock. Missing or unrecognized declarations fail.
The local review classified 37 declarations as accepted and two as notices.

- **pathspec 1.1.1** declares MPL-2.0. The exception is scoped to build,
  development and documentation tools. A move into a runtime group requires review.
- **pypdfium2 5.15.2** declares BSD-3-Clause, Apache-2.0 and bundled dependency
  terms. The inspected macOS wheel contained 37 license files. Retain and review
  the notices for the exact PDFium and native binaries shipped on each platform.
  This check reads declarations. It cannot grant redistribution rights.

## Workflows and trust boundaries

All 12 checkout sites in six workflows use `persist-credentials: false`.
Direct external `uses` references are pinned to full commits. The security check
rejects floating references, persisted checkout credentials, missing results and
incomplete advisory pages. The [GitHub security guidance](https://docs.github.com/en/actions/reference/security/secure-use)
explains the privilege and pinning model.

| Direct action | Reviewed release | Commit prefix |
| --- | --- | --- |
| `actions/checkout` | v7.0.1 | `3d3c42e5` |
| `astral-sh/setup-uv` | v10.4.2 | `36300bab` |
| `actions/setup-node` | v7.2.0 | `8fccf151` |
| `actions/configure-pages` | v6.0.0 | `45bfe019` |
| `actions/upload-pages-artifact` | v5.0.0 | `fc324d35` |
| `actions/deploy-pages` | v5.0.1 | `368f8252` |
| `actions/upload-artifact` | v7.0.2 | `cf430e03` |
| `actions/download-artifact` | v8.0.2 | `9000827c` |
| `pypa/gh-action-pypi-publish` | v1.14.3 | `7245906f` |

The six workflow files contain the full IDs. The review checked the resolved
release commits and the composite manifests. The Pages upload action additionally
pins `actions/upload-artifact` v7.0.0. The PyPI action pins `actions/setup-python`
v6.2.0. A separate OSV lookup of all eleven commits and eleven Action package
versions returned no matches. The automated check queries the nine direct commits.
Revisit nested actions and generated Docker steps when updating the pins.

- CI discovers the complete test tree with both printing extras enabled.
  Only trusted main pushes opt into disposable CUPS queue and mDNS tests.
  The [CI run](https://github.com/WIKKIwk/VirtRig/actions/runs/49013061604)
  and [Pages run](https://github.com/WIKKIwk/VirtRig/actions/runs/49013061589)
  passed with the new pins.
- Only the deployment job gets the [Pages permissions](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages).
  The [PyPI OIDC](https://docs.pypi.org/trusted-publishers/using-a-publisher/)
  permission remains confined to the manually opted-in publish job and its
  `pypi` environment. Publication was not exercised.
- The separate [candump verifier](../../.github/workflows/qualify-candump.yml)
  has no token permissions. It checks the exact reviewed head and tree, verifies
  the uv archive digest, provisions a disposable network namespace and drops
  privileges before running the candidate with a clean environment. Its
  integration mode also restricts the changed paths. A changed head fails closed.
- Hosted images, OS packages, runtime downloads, actions' bundled code and native
  libraries remain separate trust inputs. Pinning the workflow does not freeze
  those inputs. The [cross-language workflow](../../.github/workflows/interop.yml)
  also resolves packages outside the Python lock, including Go and npm clients,
  Rust crates and a Java download. The application inventory below excludes
  those independent interoperability tools.

## External applications and renderer

**Independent client inventory.** The real application tests use separate
environments outside the VirtRig lock. A local macOS inventory read installed
Python metadata and each npm client's `node_modules/.package-lock.json`, checked
versions against the installed manifests and queried OSV by ecosystem, name and
version. Counts describe that snapshot only. The clients can resolve differently
on Linux. Passing interoperability tests is independent of this review.

| Environment | Distinct dependency versions | Versions with OSV matches |
| --- | ---: | ---: |
| Wheel test environment excluding VirtRig | 12 | 0 |
| Home Assistant Core 2026.12.1 environment | 110 | 1 |
| Node-RED 5.0.10 client | 440 | 5 |
| FUXA v1.3.6-3098 server dependencies | 744 | 41 |

Home Assistant pins `orjson==3.13.0`. See [PYSEC-2026-4403](https://osv.dev/vulnerability/PYSEC-2026-4403).
One example in the Node-RED tree is [ws 7.5.13](https://github.com/advisories/GHSA-37g9-w4hg-h9qr).
Across the four environments the inventory found 1,076 distinct combinations
of ecosystem, package and version. Of these, 46 matched 141 distinct advisory
IDs. Several clients share packages. A single vulnerability can have multiple
advisory IDs and affect more than one version. A package match alone does
not establish reachability or exploitability. Keep test inputs synthetic and
clients disposable, with no production credentials or public exposure. Review upstream client upgrades and
capture platform-specific locks before treating those environments as reproducible.
This review preserved the application versions and their dependency contracts.

**Proposed renderer.** [PR #34 at a0c5b87](https://github.com/WIKKIwk/VirtRig/pull/34#pullrequestreview-6314579748)
resolved BinaryKits.Zpl.Viewer 1.3.1 → BinaryKits.Zpl.Label 3.3.1 →
[SixLabors.ImageSharp 3.1.12](https://www.nuget.org/packages/SixLabors.ImageSharp/3.1.12).
The .NET 8 transitive audit returned four high and two moderate advisories.
The six genuine comparisons and all 22 decoded format/payload pairs per backend
passed again on a local integration of the [revised head 8b8cbe3](https://github.com/WIKKIwk/VirtRig/pull/34#pullrequestreview-6315661302).
That change shortened the two diagnostic strings separately. In a bounded
probe of the exact head, [subprocess capture](https://docs.python.org/3/library/subprocess.html#subprocess.Popen.communicate)
still returned both 65,536-character streams in full before truncation.
The same measurement held for a valid render with exit code zero.

The revision did not change the project dependencies. There was no NuGet
lock. A separate 3.2.1 trial failed its build-time license check. An acceptable
revision needs a [locked restore](https://learn.microsoft.com/en-us/nuget/consume-packages/package-references-in-project-files#locking-dependencies),
an independent [transitive audit](https://learn.microsoft.com/en-us/nuget/concepts/auditing-packages),
verified [license eligibility](https://sixlabors.com/pricing/) and resource
bounds on both sides of the subprocess boundary. No renderer dependency,
advisory suppression or license override was added to VirtRig.

## Reproduce the repository checks

Run in a clean checkout with uv 0.11.32. The metadata and advisory checks
require outbound access to PyPI and OSV. A service failure fails the audit.

```sh
uv sync --locked --all-groups --all-extras --python 3.12
uv tree --locked --universal --all-groups
uv run --no-sync python scripts/audit_security.py
uv run --no-sync python scripts/audit_licenses.py
uv run --no-sync python -m pytest -q tests/test_supply_chain.py
```

Use the [security reporting process](../../SECURITY.md) for suspected
vulnerabilities. Recheck the lock and workflow pins whenever either changes.
