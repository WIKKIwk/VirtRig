# Windows Native Virtual COM Port Providers (`docs/research/WINDOWS_VIRTUAL_COM_PROVIDERS.md`)

**Date:** `2026-12-07`  
**Scope:** Milestone 10 (P0) — Deep solution archaeology of Windows virtual COM port providers, driver architectures (WDM/KMDF vs. UMDF 2 vs. UDE + `usbser.sys`), actual release signatures, Secure Boot & HVCI (Memory Integrity) compatibility, licensing, and VirtRig integration strategy.

---

## 1. Windows Serial Driver & Signing Constraints (2026 Baseline)

On modern 64-bit **Windows 10 (1607+), Windows 11 (x64 & ARM64), and Windows Server 2019/2022/2025** with default security settings (**Secure Boot** + **HVCI / Core Isolation Memory Integrity**):

1. **Driver Signing:** Microsoft requires kernel-mode drivers (`.sys`) — and release-grade PnP driver packages — to be signed through the **Microsoft Partner Center (Hardware Dev Center)** via either **Attestation Signing** (requires an organization EV Code Signing certificate) or full **WHCP / WHQL (HLK)** certification. Legacy cross-signed root certificates no longer satisfy modern Windows 11 Secure Boot / HVCI policy.
2. **HVCI / Memory Integrity:** Drivers must pass Hypervisor-Protected Code Integrity readiness (no `W+X` pages, `NonPagedPoolNx`, `0x1000` page alignment). Legacy WDM drivers such as `com0com` fail HVCI and/or Secure Boot with **Device Manager Error Code 52** (*"Windows cannot verify the digital signature"*).
3. **Win32 Enumeration & Interoperability:** Unmodified Windows applications discover COM ports through:
   - **Windows SetupAPI** (`SetupDiGetClassDevs` on `GUID_DEVINTERFACE_COMPORT` / `PORTS` setup class — used by `pyserial`, Node.js `serialport`, Rust `serialport-rs`, Java `jSerialComm`), and/or
   - **Registry** `HKLM\HARDWARE\DEVICEMAP\SERIALCOMM` (used directly by `.NET System.IO.Ports.SerialPort.GetPortNames()`).
   - Applications then open `\\.\COMx` via Win32 `CreateFileW`, configure line settings with `SetCommState` / `SetCommTimeouts`, and perform `ReadFile` / `WriteFile` / `WaitCommEvent`.
4. **VirtRig Security Policy:** VirtRig will **never** disable Secure Boot, disable HVCI / Memory Integrity, enable `bcdedit /set testsigning on`, bundle unsigned drivers, or silently install privileged drivers.

---

## 2. Candidate-by-Candidate Verification

All GitHub repositories, release assets, licenses, and documentation below were verified directly on `2026-12-07`.

### 2.1 `com0com` & GitHub Forks — **`UNSUPPORTED` on Secure Boot / HVCI Windows 11**
- **Upstream:** <https://sourceforge.net/projects/com0com/> (`v3.0.0.0` core); GitHub mirrors/forks inspected via GitHub API: `tanvir-ahmed-m4/com0com` (`189` stars, `GPL-2.0`, last push `2015-02-20`), `paulakg4/com0com` (`155` stars, `GPL-2.0`, last push `2012-10-10`), `vovsoft/com0com` (`69` stars, no license file, last push `2026-05-23`, `0` GitHub releases).
- **Signing & Security Findings:**
  - Neither SourceForge `v3.0.0.0` nor any mainstream open-source GitHub fork ships a modern Microsoft WHQL / Partner Center attestation-signed `com0com.sys` compliant with Windows 11 Secure Boot + HVCI.
  - Older community-signed builds (e.g., Pete Batard's `2.2.2.0` / CyberCircuits `3.0.0.0` cross-signed packages) fail with **Code 52** when Secure Boot and/or HVCI Memory Integrity are enabled, and lack native ARM64 binaries.
  - License is **`GPL-2.0`** (incompatible with bundling inside Apache-2.0 VirtRig).
- **Verdict:** **`UNSUPPORTED`** under VirtRig's security policy.

### 2.2 Microsoft `VirtualSerial2` (Official UMDF 2 Sample) — **`PARTIALLY VERIFIED` (Architectural Reference Only)**
- **Upstream:** <https://github.com/microsoft/Windows-driver-samples> (`serial/VirtualSerial2/`, pushed `2026-12-03`, `MS-PL`).
- **Official Docs:** Microsoft Learn — *Virtual serial driver sample (V2)* & *Serial Controller Driver Design Guide (`SerCx2`)*.
- **Architecture:** Uses **UMDF 2** (`WudfHost.exe`), avoiding kernel BSODs and supporting both x64 and ARM64. Registers `GUID_DEVINTERFACE_COMPORT` and `SERIALCOMM`.
- **Critical Blocker:** Microsoft distributes **source code only** (explicitly documented as non-production educational sample, no pre-signed binaries). Deploying on standard Windows 10/11 without Test Signing requires WDK compilation, an organization EV certificate, and Microsoft Partner Center attestation signing.
- **Verdict:** **`PARTIALLY VERIFIED`** — valuable architectural reference, not a directly installable user provider.

### 2.3 `vadimgrn/usbip-win2` (Microsoft WHLK-Signed Windows UDE Controller) — **`PARTIALLY VERIFIED` (Major Update vs. Milestone 9!)**
- **Upstream:** <https://github.com/vadimgrn/usbip-win2> (`v.0.9.8.1`, released `2026-09-27`, `1,782` stars, pushed `2026-12-06`, **`BSD-2-Clause`**).
- **Verified Release Artifacts:** `USBip-0.9.8.1-x64.exe` and `USBip-0.9.8.1-arm64.exe`.
- **Actual Signing Status (Verified from `v.0.9.8.1` Release Notes & README):**
  - Contrary to historical assumptions that open-source Windows UDE drivers require Test Signing Mode, `usbip-win2` `v.0.9.8.1` ships **`usbip2_ude.sys` and `usbip2_filter.sys` certified through Microsoft WHLK / signed by *Microsoft Windows Hardware Compatibility Publisher*** (timestamped) via the **Open Source Codesigning Initiative (`github.com/OSSign`)**, with a public Microsoft Partner Center Hardware Certification Report link in the release notes!
  - Works on **Windows 10/11 (x64 & ARM64)** with **Secure Boot and HVCI enabled** (requires Administrator rights to install/uninstall via Windows Settings → Installed apps).
- **Why It Matters for Virtual COM:** Because `usbip-win2` creates a Microsoft-signed virtual USB host controller (`UdeCx`), a user-space loopback USB/IP server presenting a software **USB CDC-ACM** device triggers Windows' own inbox Microsoft-signed **`usbccgp.sys` + `usbser.sys`** drivers — creating genuine Level 3 Windows `COMx` ports without writing or signing a custom serial driver!
- **Caveats:** Release `v.0.9.8.1` explicitly notes it underwent a large 100-commit refactor with possible regressions and recommends creating a Windows restore point before installing. Not yet empirically tested by VirtRig on a live Windows host with Secure Boot enabled (hence **`PARTIALLY VERIFIED`** until independently tested on Windows 11).

### 2.4 `RahulP5/SerialLoom` (Open-Source MIT Windows Virtual COM via `usbip-win2` + `usbser.sys`) — **`PARTIALLY VERIFIED` (Emerging OSS Solution)**
- **Upstream:** <https://github.com/RahulP5/SerialLoom> (`v0.5.0`, released `2026-11-28`, `27` stars, created `2026-10-26`, pushed `2026-12-04`, **`MIT`**).
- **Verified Release Artifact:** `SerialLoom_0.5.0_x64-setup.exe` (x64 Windows 10/11).
- **How It Works (Verified in `docs/USB_PORTS.md`):**
  - Bundles the unmodified Microsoft-signed `usbip-win2` UDE driver (`BSD-2-Clause`, verified signed by *Microsoft Windows Hardware Compatibility Publisher*).
  - Runs a local `127.0.0.1` USB/IP server exposing virtual USB CDC-ACM devices (VID `0x1209`, fixed serial number per port) so Windows' built-in `usbser.sys` creates real `COMx` ports (`Ports (COM & LPT)` → `USB Serial Device (COMn)`).
  - Supports **virtual null-modem pairs** (`COM20` ↔ `COM21`), **COM ↔ TCP bridges** (can bridge directly to VirtRig's `127.0.0.1:<port>`!), and CLI automation (`serialloom-cli pair COM41 COM42`).
  - **No Test Signing Mode; Secure Boot and HVCI stay enabled.** Administrator rights are required for controller installation and COMDB port renaming/deletion.
- **Verified Limitations (from upstream `docs/USB_PORTS.md`):**
  - **Project maturity:** Very young project (`2026-10-26`, `27` stars, `v0.5.0`, x64 installer only, still using test PID `0x0001` pending dedicated pid.codes allocation).
  - **`usbser.sys` `ReadIntervalTimeout` quirk:** Windows' inbox `usbser.sys` can complete reads prematurely with 0 bytes when `ReadIntervalTimeout` (e.g., `pyserial`'s `inter_byte_timeout`) is set; clients should use total timeouts (`inter_byte_timeout=None`).
  - **Modem-line limitations of USB CDC-ACM / `usbser.sys`:** DTR↔DSR/DCD work in pairs, but **CTS** always reads high (CDC `SERIAL_STATE` has no CTS bit), `usbser.sys` does not throttle writes on DSR flow control, and serial **Break** / **RI** are not propagated.
  - **Lifecycle:** Ports exist while SerialLoom runs (unplugged on exit, re-assigned same COM number via serial number on restart); uninstalling cleans up SerialLoom's COMDB entries.
- **Verdict:** **`PARTIALLY VERIFIED`** — the strongest emerging **open-source (`MIT`)** Windows 10/11 virtual COM provider compatible with Secure Boot & HVCI, suitable as an **optional, user-installed external provider** paired with VirtRig's `serial` or `tcp` transport once independently tested on Windows 11.

### 2.5 Commercial & Freeware Reference Providers

| Provider | Driver Arch | Win 10/11 (x64/ARM64) | Win Server | Secure Boot & HVCI | Signing Status | License / Redistribution | Admin Required? | Stable COMx & Cleanup |
| :--- | :--- | :---: | :---: | :---: | :--- | :--- | :---: | :--- |
| **Electronic Team / Eltima VSPD** | Signed KMDF/WDF | Yes (x64 & ARM64) | Yes | Yes (latest builds) | Microsoft WHQL/Attestation signed | Commercial proprietary (14-day trial; no redistribution) | Yes (install/manage) | Full persistent pairs, modem lines, clean uninstall |
| **FabulaTech Virtual Serial Port Kit** | Signed WDF | Yes (x64 & ARM64) | Yes | Yes (latest builds) | Microsoft WHQL/Attestation signed | Commercial proprietary (no redistribution) | Yes (install/manage) | Full persistent pairs, modem lines, clean uninstall |
| **Eterlogic VSPE** | Signed KMDF | Yes (x64 & ARM64) | Yes | Latest signed builds | Digitally signed (x64/ARM64 paid) | Commercial 64-bit / free 32-bit (proprietary) | Yes (install) | Pairs, splitters, TCP bridges |
| **HHD Free Virtual Serial Ports** | **UMDF 2** | Yes (x64 & ARM64) | Yes | Yes (UMDF2 + signed) | Digitally signed (GlobalSign / Microsoft WDF) | Proprietary freeware: **strictly non-commercial**, no persistent devices or custom naming in free tier | Yes (install) | Non-persistent in free tier; clean uninstall |
| **Tibbo VSPD (TDST)** | Signed driver | Yes (Win 10/11) | Yes | Modern signed builds | Digitally signed | Proprietary freeware tied to Tibbo serial-over-IP ecosystem | Yes (install) | Designed for Tibbo device servers, not generic null-modem |

---

## 3. Summary Comparison Matrix (Open-Source & Reference Candidates)

| Provider | Maint. Status (2026) | Win 10/11 | Win Server | Secure Boot + HVCI | Signing | License | Admin Needed | Capability Level | Verification Status |
| :--- | :--- | :---: | :---: | :---: | :--- | :--- | :---: | :---: | :---: |
| **`com0com` (`v3.0.0.0` / forks)** | Stale / mirrors only | Fails Code 52 | Fails Code 52 | **No** | Unsigned / legacy cross-cert | `GPL-2.0` | Yes | L2 (if security weakened) | **`UNSUPPORTED`** |
| **Microsoft `VirtualSerial2`** | Active sample (`2026-12-03`) | Source only | Source only | Only if EV+WHQL signed | None (source only) | `MS-PL` | Yes + WDK | L2 (if built & signed) | **`PARTIALLY VERIFIED`** |
| **`vadimgrn/usbip-win2` (`v.0.9.8.1`)** | Active (`2026-12-06`) | Yes (x64/ARM64) | Unverified | **Yes** (WHLK via OSSign) | **Microsoft WHLK** | `BSD-2-Clause` | Yes (install) | L3 (with CDC-ACM server) | **`PARTIALLY VERIFIED`** |
| **`RahulP5/SerialLoom` (`v0.5.0`)** | Active, young (`2026-12-04`) | Yes (x64) | Unverified | **Yes** (via `usbip-win2` + `usbser.sys`) | **Microsoft WHLK** (`usbip-win2`) + inbox `usbser.sys` | **`MIT`** | Yes (install/rename) | **L3** (`usbser.sys` quirks) | **`PARTIALLY VERIFIED`** |
| **Eltima / FabulaTech / HHD** | Active commercial | Yes (x64/ARM64) | Yes | **Yes** (latest versions) | Vendor WHQL / UMDF2 | Proprietary | Yes | **L2–L3** | **`NOT APPLICABLE`** (ref only) |

---

## 4. VirtRig Integration Strategy for Windows Virtual COM

Based on verified evidence, VirtRig adopts a **clean separation of concerns**:

1. **Do NOT bundle, build, or install any Windows driver.** VirtRig remains pure Python (`py3-none-any`), Apache-2.0, and strictly unprivileged.
2. **Connect VirtRig to an already-installed, user-configured COM pair via `transport.type: serial` (`SerialPortTransport`):**
   - Uses Python stdlib only (**zero new runtime dependencies**): Win32 `ctypes` (`CreateFileW` on `\\.\COMx`, `SetCommState`, `SetCommTimeouts`, `ReadFile`/`WriteFile`) on Windows, and POSIX `os.open` + `termios` on Linux/macOS.
   - Example Windows workflow with an external user-installed signed provider (`SerialLoom`, `Eltima`, `FabulaTech`, or `HHD`):
     1. User creates a virtual null-modem pair `COM20` ↔ `COM21` using their chosen signed Windows provider.
     2. User configures VirtRig with `transport: { type: serial, options: { port: "COM20", baudrate: 115200 } }`.
     3. Any unmodified Windows application (`pyserial`, `.NET SerialPort`, `jSerialComm`, `serialport-rs`, Node.js `serialport`, vendor HMI/SCADA software) discovers `COM21` via SetupAPI/`SERIALCOMM` and communicates transparently with VirtRig!
   - Alternatively, users running `SerialLoom` (or a TCP-to-COM redirector) can bridge `COM21` directly to VirtRig's built-in `transport.type: tcp` (`127.0.0.1:<port>`).
3. **Read-only Windows COM discovery in `virtrig hardware doctor`:**
   - On Windows, `virtrig hardware doctor` safely reads `HKLM\HARDWARE\DEVICEMAP\SERIALCOMM` (read-only, zero privilege escalation) to report whether any user-provisioned COM ports are present, without falsely claiming a virtual COM driver is verified or operational merely because a port name exists.
4. **Honest Verification Boundary:** GitHub-hosted `windows-latest` runners do not pre-install third-party virtual COM drivers, and VirtRig will never silently download or install drivers in CI. Windows `SerialPortTransport` path normalization (`COM20` → `\\.\COM20`), Win32 error diagnostics, and read-only `SERIALCOMM` probing are verified on `windows-latest` CI, while live two-port Windows COM pair testing is documented as a genuine community verification opportunity on Windows 11 with Secure Boot enabled.
