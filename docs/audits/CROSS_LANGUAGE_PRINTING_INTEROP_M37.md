# Cross-Language Thermal Printing Interoperability Report (Milestone 37)

- **Date:** 2026-12-22
- **Verified Commit:** `a928b52` (`main`)
- **Live Execution Evidence:** GitHub Actions `ubuntu-latest` Run [`#51000356110`](https://github.com/WIKKIwk/VirtRig/actions/runs/51000356110) (`24 s`, `PASS`, artifact `app-compat-cross-lang-printing`)
- **Protocols Covered:** Zebra **ZPL II**, TSC **TSPL2**, Epson **ESC/POS** over real loopback TCP sockets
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

## 3. Reproducible Commands

```bash
# Local execution (runs all installed toolchains; skips missing ones explicitly)
uv run --extra printing python scripts/cross_lang_printing_interop.py

# Strict CI mode (requires Go, JDK 17+, and .NET SDK)
uv run --extra printing python scripts/cross_lang_printing_interop.py --require-all

# Manual GitHub Actions trigger
gh workflow run app-compat.yml -f suite=cross_lang_printing -f package=checkout -f repeats=1
```

## 4. Verified vs. Theoretical Boundaries

- **Verified:** Real TCP socket framing, status polling (`~HI`, `~HS`, `<ESC>!?`, `DLE EOT 1/4`), fault detection, `~JA~PS` pause recovery, interrupted-job recovery, `zxing-cpp` barcode readability, and bit-identical (`MAE = 0.0`) rendered output across Go, Java, and C#/.NET on Linux (`ubuntu-latest`).
- **Not Verified Locally on macOS:** The maintainer macOS host does not have Go, JDK, or .NET SDK installed; `tests/test_cross_language_printing_clients.py` explicitly reports `missing_toolchains: ["go", "java", "dotnet"]` locally rather than faking results, while Ubuntu CI `#51000356110` executes all three compiled toolchains with `--require-all`.
- **Not Claimed:** Physical Zebra, TSC, or Epson firmware equivalence, or third-party vendor printing SDKs.
