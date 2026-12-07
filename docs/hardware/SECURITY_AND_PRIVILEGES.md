# Security, Privileges & Operating-System Boundaries (`docs/hardware/SECURITY_AND_PRIVILEGES.md`)

**Last Audited:** `2026-12-07`  
**Policy Status:** Mandatory for VirtRig Core, Hardware Providers, CLI Diagnostics, and Community Contributions

---

## 1. Non-Negotiable Security Principles

Virtual hardware operates close to operating-system trust boundaries (device nodes, kernel modules, input queues, network interfaces). VirtRig enforces strict least-privilege boundaries:

1. **Zero Silent Privilege Escalation:** VirtRig must never invoke `sudo`, UAC elevation, `modprobe`, `insmod`, `ip link`, or firewall commands silently behind the user's back. Any privileged prerequisite must be printed as an explicit, inspectable command for the user or CI pipeline to run deliberately.
2. **Never Weaken OS Platform Security:**
   - Never ask users to disable **Windows Secure Boot**, **Driver Signature Enforcement**, **HVCI / Core Isolation**, or enable **Test Signing Mode**.
   - Never ask users to disable **macOS System Integrity Protection (SIP)** or Gatekeeper.
   - Never ship unsigned kernel drivers or proprietary binaries inside VirtRig wheels/sdists.
3. **Never Silently Download and Execute Third-Party Binaries:** VirtRig's `hardware doctor` / capability probes are strictly **read-only** (`shutil.which`, `/dev/*`, `/sys/*` existence checks). Users install optional external tools (`socat`, `ser2net`, `tshark`, `can-utils`, `ippsample`) through their own OS package manager.
4. **Strict Resource Ownership & Zero Interference with Physical Hardware:**
   - VirtRig must **never** open, reconfigure, reset, or unlink physical device endpoints or user-owned regular files.
   - `PosixPtyTransport` refuses to overwrite any existing non-symlink file (`FileExistsError`), rolls back and closes `master_fd`/`slave_fd` on any startup error, and removes only symlinks it created.
5. **Localhost-Only Defaults:** All network-exposed virtual devices and optional bridges (`tcp`, future `virtrig[api]`, external `ser2net`/RFC 2217, future Linux `USB/IP` server) must default strictly to `127.0.0.1` because industrial protocols (Modbus, MT-SICS, RFC 2217, USB/IP) are cleartext and unauthenticated.
6. **Anti-Spoofing & Authorized-Use Policy:**
   - VirtRig must **never** be used to impersonate security tokens, FIDO2/U2F/WebAuthn authenticators (HID Usage Page `0xF1D0`), smart cards, hardware security modules (HSMs), or trusted identity hardware.
   - Traffic recording and capture import (`virtrig import-trace`) are strictly for simulated devices or explicitly authorized lab captures—never unauthorized capture of production OT/ICS networks.
7. **License Hygiene:** Core VirtRig remains **Apache-2.0** with minimal permissive runtime dependencies (`pydantic`, `PyYAML`, `pymodbus`). GPL/LGPL system utilities (`socat`, `ser2net`, `can-utils`, `bluez`, `tty0tty`, `umockdev`) may be documented or invoked only as optional external OS tools, never statically linked or vendored into VirtRig core.

---

## 2. Privilege Tier Reference

| Tier | Description | Examples | VirtRig Policy |
| :---: | :--- | :--- | :--- |
| **Tier 0 — Unprivileged** | Standard user process, zero OS modifications | VirtRig `tcp`, VirtRig `pty` (Linux/macOS), `socat` (user dir), `umockdev`, `ippsample`, `Bumble`+`rootcanal`, `toxiproxy` | **Preferred default** for core & CI |
| **Tier 1 — User-Pre-Provisioned OS Resource** | Admin/CI creates a virtual kernel interface once; VirtRig opens it unprivileged | Linux SocketCAN `vcan0`, Linux `/dev/gpiochip*` (`gpio-sim`), Linux `/dev/uhid` / `/dev/vhci` with udev group | **Acceptable for future opt-in Linux providers** with read-only probe + explicit user setup docs |
| **Tier 2 — Privileged Host Mutation** | Modifies kernel modules, host network tables, or USB host controllers | `modprobe dummy_hcd`, `usbip attach`, `ip netns`, `tc netem` | **User/CI-managed only** — VirtRig documents recipes and probes readiness without mutating host state |
| **Tier 3 — Signed Driver / Restricted Entitlement** | Requires WHQL attestation signing or Apple-approved DriverKit entitlements | Windows `com0com` / `VirtualSerial2` / `UDE` / `VHF`; macOS DriverKit USB/HID | **Out of scope for VirtRig distribution** — documented honestly in the Knowledge Base |
