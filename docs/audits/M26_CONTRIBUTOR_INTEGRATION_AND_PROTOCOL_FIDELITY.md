# Milestone 26 · Contributor integration and protocol fidelity

14 December 2026 · [Starting revision](https://github.com/WIKKIwk/VirtRig/tree/783661050b599616c6c0c156d5cabb64e0a96af1) · [Qualified runtime](https://github.com/WIKKIwk/VirtRig/tree/2d4c4529f2e6139e3e7d1d7ba843e1475895a55b)

**Decision.** The candump importer is on main. The three printing proposals remain separate. The current runtime is suitable for preparing a release candidate. Hold stable publication until the selected scope has a uniquely versioned build and its exact distributions pass qualification. The public [stable release](https://github.com/WIKKIwk/VirtRig/releases/tag/v0.6.0) and [second release candidate](https://github.com/WIKKIwk/VirtRig/releases/tag/v0.7.0-rc.2) are unchanged.

## Integration and ownership

| Contribution | Reviewed head | Result |
| --- | --- | --- |
| [#26](https://github.com/WIKKIwk/VirtRig/pull/26) · @exitliqllm | `c237b9d9e621c541b392d831cf3319626f85d53a` | [Merged](https://github.com/WIKKIwk/VirtRig/commit/55248d22c7521d53b92f8186c9344424f4b50aa8) after qualification. [#16](https://github.com/WIKKIwk/VirtRig/issues/16) closed as completed. |
| [#33](https://github.com/WIKKIwk/VirtRig/pull/33#pullrequestreview-6325516961) · @flaviomartil | `fae8245a3345b2e61ada7151d4de22e8f9b4cb5d` | Approved. Open for a separate merge decision. |
| [#34](https://github.com/WIKKIwk/VirtRig/pull/34#pullrequestreview-6325326679) · @flaviomartil | `b033951ad11b5632be7f565ff530f24d4e7a4e44` | Blocked on process ownership, resource limits, dependencies and optional test isolation. |
| [#35](https://github.com/WIKKIwk/VirtRig/pull/35#pullrequestreview-6325334637) · @flaviomartil | `2df12a2a67ae292ad0f1ba0d3ab818200e868dcf` | Mirror and unit fixes verified. Protocol and resource checks still fail. |
| [#24](https://github.com/WIKKIwk/VirtRig/pull/24) · @kartikbhai23 | `42bc457ecf12a55690f3ac9de5f5e7c025b9ff34` | Open. The previously proposed independent follow-up remains available. |
| [#25](https://github.com/WIKKIwk/VirtRig/pull/25) · @yousseffaouzi | `e6c9f2267694809f1e7e79535d0c48ff3265d321` | Draft. [#4](https://github.com/WIKKIwk/VirtRig/issues/4) remains assigned. |

The [#30 discussion](https://github.com/WIKKIwk/VirtRig/issues/30) still coordinates overlapping work. We kept the proposed fixes with their contributors. The [earlier qualification](SIMULATION_LIFECYCLE_RELIABILITY_REPORT.md) records the original findings.

## CAN import and replay

The approved head was unchanged. Its merge tree on `7836610` was `1c517a6f6f469f08269488622dd053ef9f1f772d`. The final merge commit has that tree and retains both contributor commits, including `60db7a4899243cfaa0c15cab5ac11ed94c2d724f`.

| Check | Observed |
| --- | --- |
| R1 · byte redaction | CLI masking matched expected payloads. Inconsistent hex input was rejected. |
| R2 · bounded JSONL | A 523-byte result fit exactly. A 522-byte cap failed atomically. Input, frame, count, staging and symlink cases passed. The 250,000-line fixture ran at 120,395 lines/s with 49.31 MiB process high-water RSS on this host. |
| R3 · wire format | Repacked 34 records into 17 pairs, covering Classical CAN, extended IDs and all 16 CAN FD lengths. RTR, error frames and eleven malformed cases were rejected. |
| R4 · pairing | Interleaved, unsolicited, repeated and unmatched traffic produced the expected trace and replay pairs. |
| [Live Linux test](https://github.com/WIKKIwk/VirtRig/actions/runs/49219118563/job/151416406048) | Four frames became 1,388 bytes of JSONL and two pairs. Independent receivers saw the expected 16-byte and 72-byte wire structures. All 25 cancellations closed. No child or temporary file remained. The namespace and virtual interface were removed. |
| Regression | macOS arm64 core 266 passed / 40 skipped, full 336 / 5, recording 32 / 0, lifecycle 100 / 1. [Post-merge CI](https://github.com/WIKKIwk/VirtRig/actions/runs/49219410407) passed 16/16 jobs. |

Two interfaces with the same redacted request shared a response sequence of `11, 22, 22`. Interface identity is recorded separately from the `exact_hex` lookup key. See the [attributed clarification](https://github.com/WIKKIwk/VirtRig/commit/18dd5494525c847824d38e0cdefd0b54cb368a42), [usage guide](../TRAFFIC_RECORDING_AND_REPLAY.md) and [acknowledgment](https://github.com/WIKKIwk/VirtRig/pull/26#issuecomment-7688707916).

## #33 · Media, ZPL and ESC/POS

Measured PNG pixels with Pillow, parsed the SVG and rasterized it with resvg, and read PDF page sizes with PDFium. Bounds use exclusive right and lower edges. Shape examples use 50 × 70 mm at 8 dots/mm with zero margins.

| Requirement | Independent observation |
| --- | --- |
| Media | The 4×6-inch, 2×1-inch, 58×40 mm and 70×100 mm presets passed at 203/300/600 DPI and 8/12 dots/mm. All 20 PNG sizes matched rounded dots. PDF sizes were within half a dot plus 0.001 mm. All ten prior preset configurations matched main. |
| [Zebra ^GD](https://docs.zebra.com/us/en/printers/software/zpl-pg/c-zpl-zpl-commands/r-zpl-gd.html) | At (20,30), width 100, height 50 and thickness 3, R crosses (40,69) and L crosses (40,40). The opposite samples were white. Both boxes measured (20,30,120,80). |
| [Zebra ^GE](https://docs.zebra.com/us/en/printers/software/zpl-pg/c-zpl-zpl-commands/r-zpl-ge.html) and SVG | A 16-dot stroke at the same origin yielded SVG ink (12,22,128,88) on `0ca2c1d`. The current inset ellipse has center (70,55), radii (42,17) and bounds (20,30,120,80), matching PNG and the element. The new diagonal clip paths also fix stroke escape. Credit to [@exitliqllm](https://github.com/WIKKIwk/VirtRig/pull/33#pullrequestreview-6321548265). |
| Color and clipping | White shapes changed the black field in both outputs. Moving the origin to x=340 preserved ink and marked clipping. The rising diagonal started at y=49 in PNG and 48 in thresholded SVG. Antialiasing and the existing box underlay affect edge pixels. |
| [Zebra ^FW](https://docs.zebra.com/us/en/printers/software/zpl-pg/c-zpl-zpl-commands/r-zpl-fw.html) | N/R/I/B defaults and explicit N/R overrides passed for text geometry and Code 128 orientation parsing. |
| [Epson ESC *](https://download4.epson.biz/sec_pubs/pos/reference_en/escpos/esc_asterisk.html) | Modes 0 and 32 consumed one and three bytes per column with correct bit order. One-byte chunks containing DLE EOT and GS V produced one job at the real cut. Zero width and truncated headers/data were diagnosed. Modes 1 and 33 are explicitly deferred. |
| Budgets | Ten elements accepted and the eleventh rejected. With 10,000 pixels, 100 × 100 was allocated and 120 × 120 rejected before allocation. With 32,000 pixels ESC * accepted 4,000 × 8 and rejected 4,001 × 8. Two-page totals of 20,000 ZPL and 59,392 ESC/POS pixels passed. One less stopped the second page. |

The [first recheck](https://github.com/WIKKIwk/VirtRig/pull/33#pullrequestreview-6325312966) at `f7060c146ff7eff41f33e87806af62d34e38c5f9` found a repeated suppression and grayscale pixel typing errors. [CI](https://github.com/WIKKIwk/VirtRig/actions/runs/49149692485) passed 15/16. The contributor's revision `fae8245` changed only the tests. Mypy then passed in core, with printing and with resvg installed. All 67 focused tests ran with the rasterizer present. Repeated independent size, shape and binary results were identical. [Revised CI](https://github.com/WIKKIwk/VirtRig/actions/runs/49223568064) passed 16/16. [Strict docs](https://github.com/WIKKIwk/VirtRig/actions/runs/49223568076) passed with deployment skipped. The [final approval](https://github.com/WIKKIwk/VirtRig/pull/33#pullrequestreview-6325516961) corrects the status on the [verification summary](https://github.com/WIKKIwk/VirtRig/pull/33#pullrequestreview-6325513099).

## #34 · Independent renderer

With .NET SDK 8.0.428, locked restore and Release build succeeded with warnings. The actual net8.0 helper ran under local network restrictions. All six dimensions matched. Independent decoding, including multiplicity, matched 22 symbol/payload pairs per renderer. The differing pixel fractions were 4.60–13.96% with center shifts up to 38 dots. Payload parity alone cannot establish geometric identity.

### Process and file ownership

[Cross-platform probe](https://github.com/WIKKIwk/VirtRig/actions/runs/49220085518) · [implementation](../../scripts/interop/printing/probe_processes.py). Each pipe delivered 1 MiB simultaneously and retained 32 KiB before the diagnostic suffix. The table counts live parents, children and reader threads immediately after wrapper return, before independent cleanup.

| Case | Linux | macOS | Windows |
| --- | --- | --- | --- |
| Ordinary timeout | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 1 / 2 |
| Parent exits while child holds pipes | 0 / 1 / 2 | 0 / 1 / 2 | 0 / 1 / 2 |
| Cancellation injected into the process wait | 1 / 1 / 2 | 1 / 1 / 2 | 1 / 1 / 2 |

Joins returned within a bounded interval. The probe cleaned up the remaining resources on each runner. A green measurement job means the probe completed. The proposed wrapper still needs verified containment on every enabled platform.

- On macOS, manifest, PNG and PDF links and FIFOs were rejected. Unsafe PDF output fell back to PNG with a warning. Temporary directories disappeared after success, timeout and cancellation. Unrelated and proxy variables were removed. Loader-path overrides remained in a synthetic environment.
- Synthetic file reads accepted 1,048,576 manifest bytes, 1,944,576 bytes per page and 2,840,576 cumulative bytes at the tested settings. Each extra byte was rejected. The total is checked after the bounded individual read.
- Python skipped launch for excess pages, full-canvas pixels and cumulative pixels. The helper rejected excess page counts and single-page area. With two 400 × 560 pages and a 447,999-pixel total, it wrote the first PNG before rejecting the second. The CLI accepted 500 × 5 mm at 8 dots/mm within 160,000 pixels. Area alone leaves each dimension unconstrained by the wrapper's media rules.
- For `^XA^FO10,10^GB50,40,2^FS^XZ` on 50 × 70 mm stock at 8 dots/mm, PNG 2,106 B, PDF 2,310 B and combined 4,416 B passed. Reducing any cap by one returned exit 3. The helper compares full encoded arrays after drawing and excludes the manifest from this count. Early allocation and encoding limits remain necessary.

### Dependency and build gates

Checked the lock metadata and package archive SHA-512 values for all 13 entries. [Viewer 1.3.1](https://www.nuget.org/packages/BinaryKits.Zpl.Viewer/1.3.1) and [Label 3.3.1](https://www.nuget.org/packages/BinaryKits.Zpl.Label/3.3.1) were the latest available NuGet versions. Both declare MIT. SkiaSharp 3.119.1, its HarfBuzz bridge, HarfBuzzSharp 8.3.1.2 and their Linux, macOS and Windows asset packages declare MIT. ZXing.Net 0.16.11 declares Apache-2.0. Native redistribution still requires checking bundled notices.

[ImageSharp 3.1.12](https://www.nuget.org/packages/SixLabors.ImageSharp/3.1.12) carries the Six Labors Split License 1.0 with an open-source provision. NuGet and OSV agreed on four high and two moderate advisories, including [GHSA-j3p4-wp97-rph4](https://osv.dev/vulnerability/GHSA-j3p4-wp97-rph4) and [GHSA-gwg2-r3hj-4w44](https://osv.dev/vulnerability/GHSA-gwg2-r3hj-4w44). Separate net8.0 trials with direct [3.2.1](https://www.nuget.org/packages/SixLabors.ImageSharp/3.2.1) and [4.1.4](https://www.nuget.org/packages/SixLabors.ImageSharp/4.1.4) references restored with no NuGet vulnerability matches. Both builds stopped at the [license check](https://sixlabors.com/pricing/). Neither trial establishes supported runtime compatibility. No keys, suppressions or dependency overrides were added to the project.

An upstream supported graph or an independently provisioned, licensed renderer could be requalified with the same budgets, provenance, containment and parity checks. [PR CI](https://github.com/WIKKIwk/VirtRig/actions/runs/49072380254) currently fails in 12 jobs. Project discovery runs an unprovisioned helper with missing assets (NETSDK1004). The Ubuntu external printf fixture also failed. Base installations must work without a prepared helper.

## #35 · TSPL/TSPL2

Reference the [TSC programming manual](https://fs.tscprinters.com/en/dl/1/2541), printed pages 1, 3, 9, 17–18, 31, 54–58, 67, 96 and 114–115. The scope covers the advertised command subset.

- All twelve combinations of SIZE with GAP or BLINE, inch/mm/dot operands and both pitches produced expected sizes and separate sensing metadata with zero ink. For example, 24 and 12 dots gave 3 and 1.5 mm at 8 dots/mm, then 2 and 1 mm at 12. Unsupported mixed units gave diagnostics. Six physical PNG/PDF fixtures decoded correctly. The source conflict is resolved.
- Over TCP, SIZE 40 × 30 mm produced a 320 × 240 page at 8 dots/mm, while job metadata still said 50 × 70 mm. A following job without SIZE returned to 400 × 560. DIRECTION 0 and 1 produced identical reference origins. Direction 3 was accepted and 1.5 raised ValueError.
- TEXT at all four quarter turns stayed horizontal. X/Y scales (1,2) and (2,1) produced the same bounds. ZXing returned rotations 0/180/0/180 for Code 128 and QR requested at 0/90/180/270°. HRI 0 retained a caption. Code 128 had two-dot modules and the original unrotated fixture had 24 blank dots on the left. QR module sizes 1, 3 and 10 preserved four quiet modules. Auto, manual and invalid mode X produced identical HELLO symbols without diagnostics. Manual mode support remains unverified.
- The one-byte adapter and TCP tests sent `BITMAP 4,6,1,2,0,` followed by two raw bytes and CR/LF, then PRINT. Payloads `80 01`, `0a 01`, `0d 0a` and truncated data all produced unsupported-command errors. PRINTER and ENDLESS each flushed a job. Interrupted jobs were marked and disconnect cleared queues.
- PRINT 2,3 consumed two of ten labels instead of six. With one label in stock the printer reported two printed. Zero and malformed counts silently became one. The first operand was clamped independently of the product.
- At a 1,024-byte limit, 300 separate CLS lines left 1,200 bytes pending with zero accounted. After overflow the next job retained stale content and failed as blocked. A one-page cap allowed three pages, ten elements allowed eleven, and a 100 × 101 temporary raster exceeded a 10,000-pixel limit. Cumulative output limits did stop a second page at 447,999 pixels.
- [CI](https://github.com/WIKKIwk/VirtRig/actions/runs/49157409928) passed 15/16 jobs. Three test imports of MediaConfig use an implicit re-export.

### Independent mirror reproduction

[Community finding](https://github.com/WIKKIwk/VirtRig/pull/35#pullrequestreview-6320451250) by @exitliqllm. Render with zero margins and origin, enable SVG and threshold independent resvg output at 128 on white.

```python
data = (
    b"SIZE 80 dot,48 dot\n"
    b"DIRECTION 1,1\n"
    b"CLS\n"
    b"BOX 5,7,16,16,1\n"
    b"PRINT 1,1\n"
)
```

| Revision and mirror | PNG | SVG ink | Element |
| --- | --- | --- | --- |
| `af4d2f3` off | (5,7,16,16) | (5,7,17,17) | (5,7,16,16) |
| `af4d2f3` on | (64,7,75,16) | (5,7,17,17) | (5,7,16,16) |
| `2df12a2` off | (5,7,16,16) | (5,7,16,16) | (5,7,16,16) |
| `2df12a2` on | (64,7,75,16) | (64,7,75,16) | (64,7,75,16) |

Both pitches gave these results. The measured reflected interval agrees with `[80 − 16, 80 − 5)`. With REFERENCE 10,20, bounds became (15,27,26,36) and (54,27,65,36). The regression added by @flaviomartil covers the original mirror case. Direction-dependent origin remains a separate issue.

## Shared runtime fixes and controls

[Runtime change](https://github.com/WIKKIwk/VirtRig/commit/2d4c4529f2e6139e3e7d1d7ba843e1475895a55b) · [regressions](../../tests/test_printing_scheduling.py)

A renderer waiting on a callback posted to its own event loop could never observe the callback while rendering. An actual 100 × 150 mm PDF job at 12 dots/mm delayed a scheduled pulse for 77.4 ms on the original ZPL path. In a repeat after the change the pulse ran in 0.046 ms while rendering took 68.6 ms. These are individual measurements. The regression test checks the callback handshake directly.

- ZPL and ESC/POS adapters run rendering in a worker, serialize jobs per printer and join accepted work on cancellation. Stock, events and store writes stay on the owning loop. A fault injected during rendering is rechecked before publication. The direct rendering API remains synchronous. This does not provide forced termination of a blocked native call.
- Overflow on one ZPL connection had reported zero pending bytes while three bytes remained on another connection. It now reports three.
- A final 80-dot ESC/POS image starting at y=16 on a 64-dot receipt was reported as unclipped. On the 58 mm preset with 16 top and 32 bottom dots, 16 rows fit exactly. Both 17 and 80 rows now set the clipping flag and diagnostic. Completeness continues to describe supported commands independently of clipping.

The existing shared encoder already sets `micro=False`. [Zebra ^BQ](https://docs.zebra.com/us/en/printers/software/zpl-pg/c-zpl-zpl-commands/r-zpl-bq.html) and [Epson model selection](https://download4.epson.biz/sec_pubs/pos/reference_en/escpos/gs_lparen_lk_fn165.html) were checked with explicit Model 2 requests. Independent ZXing decoding returned standard QR and the exact bytes for lengths 1, 5 and 320 at both pitches on both paths. Ink began four modules inside each edge at scale 3. Existing linear and Data Matrix fixtures passed. Other model variants and complete firmware equivalence are outside this result.

## Integration matrix

Private Git indexes were based on `2d4c4529f2e6139e3e7d1d7ba843e1475895a55b`, which includes #26. Individual three-way merges were tested before applying the same deltas together. The combined orders 33→35→34 and 34→35→33 produced the same tree, `805f5f20a69999bb6a20e45966b4b2c13659b0bb`. No contribution was rewritten. All rows ran Ruff, formatting, core, printing with IPP, and 1,600 lifecycle cycles. Printing included independent resvg where applicable. The optional helper was prebuilt for the local live tests. Counts are passed / skipped.

| Candidate | Core | Full | Type checks |
| --- | --- | --- | --- |
| Main | 266 / 41 | 343 / 5 | Clean |
| #33 | 266 / 41 | 385 / 5 | Clean |
| #35 | 266 / 42 | 372 / 5 | Three #35 errors |
| #34 | 288 / 44 | 368 / 5 | Clean |
| #33 + #35 | 266 / 42 | 414 / 5 | Three #35 errors |
| All three | 288 / 45 | 439 / 5 | Three #35 errors |

Inspector access, per-device store isolation and the established public backend calls remained usable. The combined tree retained the independent TSPL failures. A provisioned local build cannot replace the clean optional-install check. No dependency on BinaryKits was needed for #33 or #35. Integrate #33 first after maintainer authorization, then #35 once its protocol issues pass. Reconsider #34 independently when the renderer can be supported safely.

## TCP burst on macOS arm64

CPython 3.12.13, loopback, three listeners, 500 clients distributed round-robin, no retries. The VirtRig benchmark waits for all connection attempts before exercising each connected client five times. The file descriptor soft limit was 1,048,575. The kernel listen limit was 128. Neither was changed.

| Controlled experiment | Result |
| --- | --- |
| Plain sockets, defer accept until all calls finish | At requested backlog 100, queue lengths were 100/100/100 and 300 connected. At 512 the observed queues capped at 128/128/128 and 384 connected. Remaining calls timed out at 250 ms. |
| Plain asyncio, three initial trials, backlog 100 | 458, 380 and 454 clients opened. The other 42, 120 and 46 failed with ECONNRESET (54). A separate repeat at requested backlog 512 still had 86 resets in one trial. |
| VirtRig, ten instrumented bursts, backlog 100 | One trial had 381 connections, 119 resets (54) and three full queues at first accept. The other nine had 500 connections. All 24,405 attempted exchanges completed. |
| VirtRig, ten bursts, backlog 512 in the harness | 25,000 exchanges passed. Actual queue depth was limited to 128. |
| VirtRig, ten trials admitting 50 at a time, backlog 100 | All 500 clients were held open together in every trial. All 25,000 exchanges passed. First accept saw 17/17/16 pending in the observed control. |

A preliminary repeat also sampled EINVAL (22). Its exact cause remains unresolved. A separate rapid plain-asyncio loop eventually produced EADDRNOTAVAIL (49) on the client connect path even with staged admission. After loopback TIME_WAIT drained, a fresh run had no 49s. This is consistent with transient client address pressure and distinct from the full-queue resets. No descriptor exhaustion was observed. Open descriptors returned to baseline.

The single-loop launch pattern can fill listen queues before accept callbacks run, including without VirtRig. Increasing a requested backlog cannot override the OS cap. No VirtRig-specific transport defect was isolated. Keep the default burst visible and use `--connect-window 50` when measuring sustained concurrency separately.

## Release evidence

- [Runtime CI](https://github.com/WIKKIwk/VirtRig/actions/runs/49221891684) passed 16/16. Core on Python 3.11–3.13 passed 265 / 42 skipped on Linux, 266 / 41 on macOS and 255 / 52 on Windows per version. Python 3.12 printing passed 343 / 5, 343 / 5 and 327 / 21 respectively. Separate disposable printing checks passed 7 / 0 on Linux and 6 / 1 on macOS.
- Local wheel checks passed 100 lifecycle cases with one platform skip. A focused printing, IPP and ownership run passed 102 tests. Ruff and formatting passed. Mypy covered 93 files in core and 132 in the extended run.
- The extended lifecycle run completed 30,000 normal and 3,000 fault cycles. Start and finish both had seven descriptors, one task and one native thread. No child, listener, established connection or temporary entry remained. The [previous soak evidence](SIMULATION_LIFECYCLE_RELIABILITY_REPORT.md) remains historical coverage for unchanged paths. Its three `ecec326` runs recorded 22,675,774 operations and 42,794 fault cycles. No new hour-long campaign was run.
- The first stress run overlapped another IPP test and its host-wide process count saw one provider. That result was inconclusive. An isolated repeat completed 1,000 ZPL jobs in 4.685 s, 1,000 ESC/POS jobs in 5.600 s and 100 two-page IPP jobs in 32.728 s. All descriptor deltas were zero. No spool PDFs or providers remained after the mixed and restart trials.
- [Linux interoperability](https://github.com/WIKKIwk/VirtRig/actions/runs/49221936023) passed four Modbus clients and seven serial clients, with live vcan, can-utils and python-can. [Application tests](https://github.com/WIKKIwk/VirtRig/actions/runs/49221932113) ran the checkout wheel three times each with Node-RED 5.0.10, headless Home Assistant Core 2026.12.1 and FUXA v1.3.6. All nine passed.
- OSV returned zero matches for 39 locked Python versions and nine direct workflow commits. The license audit returned zero failures and retained notices for pathspec and PDFium. The [separate client and supply-chain audit](SUPPLY_CHAIN_AUDIT.md) still applies to the scope of these results. Functional client tests do not certify their dependency trees.
- The locally built wheel and the wheel rebuilt from sdist were byte-identical. Both installed in clean core environments and passed package, CLI and runtime smoke checks. Upgrading a verified public 0.6.0 wheel retained all 55 top-level exports and added `import_candump_log`. The signature scan found no removed parameters, newly required parameters or reordered positional prefixes among 176 inspected entries. Fourteen legacy YAML examples validated before and after. This is bounded compatibility evidence.
- The checkout still identifies itself as `0.7.0rc2`. Its wheel SHA-256 is `e46dc91c00785df9d645155072c5152292cc039bce19d95c030cc49ea3c41666`, distinct from the public RC2. The local sdist SHA-256 is `58fc62ffa127bf99408f313a055f182484f59fc6e0be1764d9c90a76bd4afc20`. A future stable build needs its own version, release notes, install and upgrade checks, cross-platform tests and provenance verification. Open proposals only gate features selected for that build.

### Reproduction on a clean checkout

Use a disposable environment with Python 3.12. Run the IPP stress command separately from other IPP tests and only with a local virtual provider. The burst test may record connection failures.

```sh
uv sync --locked --dev
uv run --no-sync pytest -q
uv run --no-sync mypy src tests
uv sync --locked --dev --extra printing --extra printing-ipp
uv run --no-sync pytest -q
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync mypy src tests scripts examples
uv run --no-sync python scripts/audit_licenses.py
uv run --no-sync python scripts/audit_security.py
uv run --no-sync python scripts/lifecycle_stress.py --cycles 30000 --trials 500
uv run --no-sync python scripts/printing_stress_qualification.py --zpl-jobs 1000 --escpos-jobs 1000 --ipp-jobs 100
uv run --no-sync python scripts/soak_benchmark.py --mode stress --connect-window 50
```

The linked reviews include exact fixtures and expected results. The [manual process workflow](../../.github/workflows/renderer-ownership.yml) is pinned to the reviewed wrapper. Reassess source and digest before testing a different revision.
