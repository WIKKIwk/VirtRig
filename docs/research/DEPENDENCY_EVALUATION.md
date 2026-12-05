# Dependency Evaluation (Milestone 4)

> Every candidate dependency was checked live against PyPI JSON metadata (`pypi.org/pypi/<pkg>/json`) and the OSV vulnerability database (`api.osv.dev/v1/querybatch`) on `2026-12-05`.

## 1. Candidate Comparison Table

| Package | Latest Version | Last Release | License | Apache-2.0 Compatible | Python Req | OSV Vulns | Maintenance Status | Cross-Platform | Adoption Decision |
| :--- | :--- | :--- | :--- | :---: | :--- | :---: | :--- | :--- | :--- |
| **`pymodbus`** *(existing)* | `3.16.3` | `2026-12-04` | `BSD-3-Clause` | Yes | `>=3.10.0` | `0` | **Active** | Linux / macOS / Windows | **KEEP & REUSE** (`convert_to_registers`, `FramerRTU`, CRC-16) |
| **`pydantic`** *(existing)* | `2.14.4` | Active | `MIT` | Yes | `>=3.9` | `0` | **Active** | Linux / macOS / Windows | **KEEP** (config validation) |
| **`PyYAML`** *(existing)* | `6.0.4` | Active | `MIT` | Yes | `>=3.8` | `0` | **Active** | Linux / macOS / Windows | **KEEP** (YAML profiles) |
| **`pyserial`** | `3.5` | `2020-11-23` | `BSD` | Yes | Unspecified | `0` | **Low / Stale (6 yrs)** | Linux / macOS / Windows | **REJECT as runtime dep** (optional dev/test client only; stdlib `pty` needs no `pyserial`) |
| **`pyserial-asyncio`** | `0.6` | `2021-09-30` | `BSD` | Yes | Unspecified | `0` | **Abandoned** | POSIX-biased; Windows issues | **REJECT** (unmaintained upstream) |
| **`pyserial-asyncio-fast`** | `0.16` | `2025-03-27` | `BSD-3-Clause` | Yes | `>=3.9` | `0` | Active (Home Assistant fork) | Linux / macOS / Windows | **DEFER** (not needed for POSIX PTY server; evaluate only if physical serial bridge is added later) |
| **`dpkt`** | `1.9.8` | `2022-08-18` | `BSD-3-Clause` | Yes | Legacy classifiers (`<=3.9`) | `0` | **Stale (4+ yrs)** | Pure Python | **REJECT** (low maintenance; raw L2/L3 packet format adds unnecessary overhead over framed JSONL) |
| **`python-pcapng`** | `2.1.1` | `2022-08-23` | `Apache-2.0` | Yes | `~=3.5` | `0` | **Stale (4+ yrs)** | Pure Python | **REJECT** (unmaintained since 2022; JSONL via stdlib `json` has zero dep risk) |
| **`scapy`** | `2.8.0` | `2026-10-02` | **`GPL-2.0-only`** | **NO** | `>=3.7,<4` | `0` | Active | Linux / macOS / Windows | **REJECT (License Incompatible)** |
| **`umockdev`** | Native C/Vala | Active | `LGPL-2.1+` | Dynamic link only | System binary | N/A | Active (Linux) | **Linux-only** (`sysfs`/`udev`) | **REJECT** (non-Python, Linux-only `LD_PRELOAD`) |
| **`mitmproxy`** | Active | Active | `MIT` | Yes | `>=3.10` | N/A | Active | Cross-platform | **REJECT as runtime dep** (heavy dependency tree; raw TCP mode still lacks protocol framing) |

---

## 2. Key Conclusion

**Zero new runtime dependencies are required for Milestone 4.**
- VirtRig's runtime dependency set stays minimal, actively maintained, Apache-2.0 compatible, and 0-vulnerability: `pydantic`, `PyYAML`, `pymodbus`.
- All Milestone 4 capabilities reuse either **`pymodbus==3.16.3`** (typed register encoding + `FramerRTU` + CRC-16) or the **Python 3.11+ standard library** (`pty`, `termios`, `tty`, `json`, `re`, `argparse`).
