# Cross-Language Thermal Printing Interoperability Report (Milestones 37–39)

- **Date:** 2026-12-23
- **Verified Commits:** `a928b52` (Milestone 37), `5135056` (Milestone 38), and `22f35c3` (Milestone 39 — pinned `actions/setup-go` `v7.1.0` + Go `1.26.12` + `--require-all` across all 3 OSes + post-await fault-race fix)
- **Live Execution Evidence:**
  - Milestone 37 `ubuntu-latest`: Run [`#51000356110`](https://github.com/WIKKIwk/VirtRig/actions/runs/51000356110) (`24 s`, `PASS`)
  - Milestone 38 3-OS Matrix (`ubuntu-latest`, `macos-latest`, `windows-latest`): Run [`#51044018550`](https://github.com/WIKKIwk/VirtRig/actions/runs/51044018550) (`PASS`, macOS lacked preinstalled Go)
  - Milestone 39 Full **9/9** 3-OS × 3-Language Matrix (`--require-all` on Linux, macOS, and Windows): Run [`#51225882296`](https://github.com/WIKKIwk/VirtRig/actions/runs/51225882296) (`PASS`, `missing_toolchains: []` on all 3 OSes)
- **Protocols Covered:** Zebra **ZPL II**, TSC **TSPL2** (including `CIRCLE`, `ELLIPSE`, `DIAGONAL`, `DMATRIX`), Epson **ESC/POS** over real loopback TCP sockets
- **Scope Boundary:** Raw-TCP thermal printing only. Cross-language **IPP** clients and controlled mDNS/AirPrint discovery remain reserved for community [Issue `#32`](https://github.com/WIKKIwk/VirtRig/issues/32).

---

## 1. Audited Clients & License / Dependency Hygiene

All three independently executable clients use **pure language standard libraries** with zero third-party packages, zero transitive dependency CVEs, and full Apache-2.0 compatibility:

| Language | Client Path | Verified Runtime (Ubuntu CI `#51000356110`) | External Dependencies | License |
| :--- | :--- | :--- | :--- | :--- |
| **Go** | `examples/cross_language/printing_go/` (`go.mod`, `main.go`) | `go version go1.26.12 linux/amd64` | None (`net`, `bytes`, `encoding/json`) | Apache-2.0 |
| **Java** | `examples/cross_language/printing_java/ThermalPrintingClient.java` | `openjdk version "25.0.5.1" 2026-11-17 LTS` | None (`java.net.Socket`, `java.io`) | Apache-2.0 |
| **C# / .NET** | `examples/cross_language/printing_dotnet/` (`PrintingClient.csproj`, `Program.cs`) | `.NET SDK 11.0.101 (net11.0)` | None (`System.Net.Sockets.TcpClient`, `System.Text.Json`) | Apache-2.0 |

The automated orchestrator (`scripts/cross_lang_printing_interop.py`) compiles `.NET` inside an isolated temporary directory matching the host SDK's major TargetFramework with `--disable-build-servers`, preventing workspace pollution or orphan MSBuild processes.

---

## 2. Live Execution Results (`ubuntu-latest`, Run `#51000356110`)

Every compiled client executed four full TCP workflows against live VirtRig `zpl_printer` (`50 × 70 mm` @ `8 dpmm`), `tspl_printer` (`100 × 150 mm` @ `8 dpmm`), and `escpos_printer` (`80 mm` @ `203 DPI`) devices:

| Metric | Go (`go1.26.12`) | Java (`OpenJDK 25.0.5.1`) | C# / .NET (`11.0.101`) |
| :--- | :---: | :---: | :---: |
| Overall Status | **PASS** | **PASS** | **PASS** |
| End-to-End Duration | `0.316 s` | `0.454 s` | `0.329 s` |
| ZPL `~HI` Reply | `VirtRig-ZPL,V0.7,8,4096KB` | `VirtRig-ZPL,V0.7,8,4096KB` | `VirtRig-ZPL,V0.7,8,4096KB` |
| ZPL `50×70 mm` Rendered PNG | `400 × 560 px` | `400 × 560 px` | `400 × 560 px` |
| TSPL `100×150 mm` Rendered PNG | `800 × 1200 px` | `800 × 1200 px` | `800 × 1200 px` |
| ESC/POS `80 mm` Rendered PNG | `639 × 379 px` | `639 × 379 px` | `639 × 379 px` |
| `zxing-cpp` ZPL Decoded Symbols | `CANON-M37-001`, `https://virtrig.invalid/zpl/CANON-M37-001` | Same (`2/2`) | Same (`2/2`) |
| `zxing-cpp` TSPL Decoded Symbols | `SHIP-CANON-M37-001`, `https://virtrig.invalid/tspl/CANON-M37-001` | Same (`2/2`) | Same (`2/2`) |
| `zxing-cpp` ESC/POS Decoded QR | `https://virtrig.invalid/esc/CANON-M37-001` | Same (`1/1`) | Same (`1/1`) |
| Cross-Language Visual Parity (`MAE`) | `0.0` (reference) | **`0.0`** (ZPL / TSPL / ESC/POS) | **`0.0`** (ZPL / TSPL / ESC/POS) |
| Fault Detection (`media_out` / `cover_open` / `media_out`) | ZPL `paper_out="1"`, TSPL `0x01`, ESC/POS `0x72` | Same (`3/3`) | Same (`3/3`) |
| Pause Recovery (`~JA~PS` -> `~HS paused="0"`) | **PASS** | **PASS** | **PASS** |
| Interrupted Job (`interrupted=True`) + Recovery | **PASS** | **PASS** | **PASS** |

- **Resource Teardown:** `fd_delta = 0`, `task_delta = 0`, `0` orphan processes.
- **Complement to Existing Python/Rust Interop:** Combined with `tests/test_printing_interoperability.py` (`simple-zpl2==0.3.0`, `python-escpos==3.1`, Rust `tspl2==0.3.0`), VirtRig's thermal printing layer is now independently verified across **5 programming languages (Python, Rust, Go, Java, C#/.NET)**.

---

## 2b. Milestone 38 — 3-OS Execution Results (`#51044018550`, Commit `5135056`)

In Milestone 38, all three clients were extended with TSPL2 `CIRCLE`, `ELLIPSE`, `DIAGONAL`, and `DMATRIX` (`DM-CANON-M37-001` decoded via `zxing-cpp`) plus `refused-check` outage/reconnect recovery (`outage_reconnect_verified = true`) and executed across Linux, macOS, and Windows GitHub-hosted runners:

| Runner OS | Go | Java | C# / .NET | Missing Toolchains | Visual Parity (`MAE`) | TSPL `DMATRIX` & Outage Reconnect | Cleanup |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :---: |
| **`ubuntu-latest`** | **PASS** (`go1.26.12 linux/amd64`, `0.339 s`) | **PASS** (`OpenJDK 25.0.5.1 LTS`, `0.451 s`) | **PASS** (`.NET 11.0.101`, `0.381 s`) | None (`[]`) | **`0.0`** (`3/3` protocols) | `DM-CANON-M37-001` + `true` | `fd_delta=0`, `task_delta=0` |
| **`windows-latest`** | **PASS** (`go1.26.12 windows/amd64`, `1.297 s`) | **PASS** (`OpenJDK 17.0.21.1`, `2.094 s`) | **PASS** (`.NET 11.0.101`, `2.844 s`) | None (`[]`) | **`0.0`** (`3/3` protocols) | `DM-CANON-M37-001` + `true` | `task_delta=0` |
| **`macos-latest`** | *Not preinstalled* | **PASS** (`OpenJDK 21.0.13.1 LTS`, `0.899 s`) | **PASS** (`.NET 11.0.101`, `0.535 s`) | `["go"]` *(explicitly reported)* | **`0.0`** (`3/3` protocols) | `DM-CANON-M37-001` + `true` | `fd_delta=0`, `task_delta=0` |

## 2c. Milestone 39 — Full 9/9 3-OS Execution with Pinned Go `1.26.12` (`#51225882296`, Commit `22f35c3`)

In Milestone 39, `.github/workflows/app-compat.yml` pinned `actions/setup-go@d8cbb8045d7f43706b9177cceb36c1f91a6644d5` (`v7.1.0`, `0` OSV advisories) with `go-version: "1.26.12"` and enabled `--require-all` unconditionally across all three operating systems. During initial Ubuntu validation (`#51076750989`), Go's tight `fault-check` caught a genuine post-await stale state-publish race in `TsplPrinterAdapter.handle_frame` and `ZplPrinterAdapter.handle_frame`/`on_disconnect`, which was fixed in `22f35c3` with a 15-iteration deterministic regression test (`test_tspl_post_render_fault_injection_not_clobbered`).

| Runner OS | Go (`1.26.12`) | Java | C# / .NET | Missing Toolchains | Visual Parity (`MAE`) | TSPL `DMATRIX` & Outage Reconnect | Cleanup |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **`ubuntu-latest`** | **PASS** (`linux/amd64`, `0.335 s`) | **PASS** (`OpenJDK 25.0.5.1 LTS`, `0.836 s`) | **PASS** (`.NET 11.0.101`, `0.421 s`) | **`[]`** | **`0.0`** (`3/3` protocols) | `DM-CANON-M37-001` + `true` | `fd_delta=0`, `task_delta=0` |
| **`macos-latest`** | **PASS** (`darwin/arm64`, `0.646 s`) | **PASS** (`OpenJDK 21.0.13.1 LTS`, `0.856 s`) | **PASS** (`.NET 11.0.101`, `0.763 s`) | **`[]`** | **`0.0`** (`3/3` protocols) | `DM-CANON-M37-001` + `true` | `fd_delta=0`, `task_delta=0` |
| **`windows-latest`** | **PASS** (`windows/amd64`, `0.578 s`) | **PASS** (`OpenJDK 17.0.21.1`, `0.641 s`) | **PASS** (`.NET 11.0.101`, `2.640 s`) | **`[]`** | **`0.0`** (`3/3` protocols) | `DM-CANON-M37-001` + `true` | `task_delta=0` |

---

## 3. Reproducible Commands

```bash
# Local execution (runs all installed toolchains; skips missing ones explicitly)
uv run --extra printing python scripts/cross_lang_printing_interop.py

# Strict CI mode (requires Go, JDK 17+, and .NET SDK)
uv run --extra printing python scripts/cross_lang_printing_interop.py --require-all

# Manual GitHub Actions trigger (runs Linux, macOS, and Windows matrix with --require-all)
gh workflow run app-compat.yml -f suite=cross_lang_printing -f package=checkout -f repeats=1
```

## 4. Verified vs. Theoretical Boundaries

- **Verified:** Real TCP socket framing, status polling (`~HI`, `~HS`, `<ESC>!?`, `DLE EOT 1/4`), fault detection, `~JA~PS` pause recovery, `refused-check` outage/reconnect recovery, interrupted-job recovery, TSPL2 `CIRCLE`/`ELLIPSE`/`DIAGONAL`/`DMATRIX` rendering, `zxing-cpp` barcode readability, and bit-identical (`MAE = 0.0`) rendered output across **all 3 compiled languages (Go, Java, C#/.NET) on all 3 operating systems (Linux, macOS, and Windows)** (`9/9` PASS).
- **Not Claimed:** Physical Zebra, TSC, or Epson firmware equivalence, or third-party vendor printing SDKs.
