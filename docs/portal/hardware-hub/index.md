---
description: "Search and filter 35 audited virtual hardware providers across 8 categories by OS, L1-L3 capability level, privileges, and verification status."
---
<!-- AUTO-GENERATED FROM src/virtrig/hardware/catalog.json — DO NOT EDIT MANUALLY -->
# VirtRig Hardware Hub

Discover verified virtual hardware providers, OS-level discovery boundaries (**L1 / L2 / L3**), privilege requirements, and honest platform limitations—generated automatically from [`src/virtrig/hardware/catalog.json`](https://github.com/WIKKIwk/VirtRig/blob/main/src/virtrig/hardware/catalog.json) (schema `2.0`, last verified `2026-12-07`, **`35` audited providers**).

!!! info "Honest Maturity Classification"
    VirtRig strictly separates built-in transports from external tools and research references:

    - <span class="vr-badge vr-badge--verified">Implemented & Independently Verified</span> (`3`) — Built into VirtRig and verified on all declared target OSes with unmodified external clients.
    - <span class="vr-badge vr-badge--partial">Implemented (Platform Verification In Progress)</span> (`1`) — Built into VirtRig (`transport.type: serial`); POSIX verified, Windows 11 signed VCOM bench open in [Issue #19](https://github.com/WIKKIwk/VirtRig/issues/19).
    - <span class="vr-badge vr-badge--external">External Provider Integration</span> (`14`) — User-managed OS or third-party tools that compose cleanly with VirtRig (`vcan`, `dummy_hcd`, `socat`, `SerialLoom`, `ippsample`, `toxiproxy`, etc.).
    - <span class="vr-badge vr-badge--research">Research-Only Capability</span> (`14`) — Upstream solutions audited in VirtRig's Knowledge Base without built-in VirtRig adapters yet.
    - <span class="vr-badge vr-badge--unsupported">Unsupported / Not Applicable</span> (`3`) — Explicitly rejected or incompatible with default OS security (e.g., unsigned Windows `com0com` under Secure Boot/HVCI, archived `ViGEmBus`).

## Interactive Provider Filter

Filter all `35` providers client-side (zero backend, works offline on static GitHub Pages):

<div id="vr-hub-app" class="vr-hub-app" data-catalog-url="../assets/hardware-catalog.json">
  <div class="vr-hub-controls">
    <label class="vr-filter">
      <span>Search</span>
      <input id="vr-filter-q" type="search" placeholder="Filter by name, interface, license, protocol..." aria-label="Filter hardware providers by keyword" />
    </label>
    <label class="vr-filter">
      <span>Category</span>
      <select id="vr-filter-category" aria-label="Filter by hardware category">
        <option value="">All categories</option>
        <option value="serial">Serial / COM</option>
        <option value="usb">USB</option>
        <option value="network">Ethernet & Networking</option>
        <option value="bluetooth">Bluetooth & BLE</option>
        <option value="hid">HID</option>
        <option value="can">CAN Bus</option>
        <option value="gpio_i2c_spi">GPIO / I2C / SPI</option>
        <option value="industrial">Industrial</option>
      </select>
    </label>
    <label class="vr-filter">
      <span>Operating System</span>
      <select id="vr-filter-os" aria-label="Filter by operating system">
        <option value="">All OSes</option>
        <option value="linux">Linux</option>
        <option value="macos">macOS</option>
        <option value="windows">Windows</option>
      </select>
    </label>
    <label class="vr-filter">
      <span>Verification Status</span>
      <select id="vr-filter-status" aria-label="Filter by verification status">
        <option value="">All statuses</option>
        <option value="VERIFIED">VERIFIED</option>
        <option value="PARTIALLY VERIFIED">PARTIALLY VERIFIED</option>
        <option value="UNSUPPORTED">UNSUPPORTED</option>
        <option value="NOT APPLICABLE">NOT APPLICABLE</option>
      </select>
    </label>
    <label class="vr-filter">
      <span>Capability Level</span>
      <select id="vr-filter-level" aria-label="Filter by capability level">
        <option value="">All levels</option>
        <option value="L1">L1 (Explicit Path)</option>
        <option value="L2">L2 (OS Enumerated)</option>
        <option value="L3">L3 (Metadata + Hotplug)</option>
      </select>
    </label>
    <label class="vr-filter">
      <span>Privileges</span>
      <select id="vr-filter-priv" aria-label="Filter by privilege requirement">
        <option value="">Any privilege model</option>
        <option value="unprivileged">Unprivileged user-space</option>
        <option value="elevated_setup">Requires elevated OS/kernel setup</option>
      </select>
    </label>
    <label class="vr-filter">
      <span>Maturity Tier</span>
      <select id="vr-filter-maturity" aria-label="Filter by maturity tier">
        <option value="">All maturity tiers</option>
        <option value="implemented_verified">Implemented & Verified</option>
        <option value="implemented_partial">Implemented (Partial OS)</option>
        <option value="external_integration">External Integration</option>
        <option value="research_only">Research-Only</option>
        <option value="unsupported">Unsupported / N/A</option>
      </select>
    </label>
    <button id="vr-filter-reset" type="button" class="vr-btn-reset">Reset Filters</button>
  </div>
  <p id="vr-hub-summary" class="vr-hub-summary" aria-live="polite">Loading interactive filter for 35 providers…</p>
  <div id="vr-hub-results" class="vr-hub-grid"></div>
</div>

## Browse by Hardware Category

- **[Serial & Virtual COM Ports](categories/serial.md)** (`9` providers) — POSIX pseudo-terminals, external serial port attachments, Linux USB CDC ACM gadgets, and Microsoft-signed Windows virtual COM architecture.
- **[USB Devices](categories/usb.md)** (`6` providers) — Linux kernel USB gadget frameworks, USB/IP, umockdev, Windows UDE references, and honest macOS DriverKit limitations.
- **[Ethernet & Virtual Networking](categories/network.md)** (`4` providers) — Local loopback TCP endpoints, Linux network namespaces / veth topologies, Layer-4 fault proxies, and container lab orchestration.
- **[Bluetooth & BLE](categories/bluetooth.md)** (`3` providers) — Software Bluetooth LE stacks (Google Bumble), virtual HCI controllers (RootCanal), and Linux BlueZ VHCI research.
- **[Human Interface Devices (HID)](categories/hid.md)** (`3` providers) — Linux /dev/uhid raw HID-POS research, macOS DriverKit HID references, and archived Windows virtual gamepad status.
- **[CAN Bus & SocketCAN](categories/can.md)** (`4` providers) — Linux SocketCAN (AF_CAN), mainline vcan/vxcan virtual interfaces, can-utils CLI verifiers, and python-can interoperability.
- **[GPIO, I2C & SPI](categories/gpio_i2c_spi.md)** (`3` providers) — Linux kernel gpio-sim, i2c-stub register emulation, and complementary firmware/SoC emulators such as Renode.
- **[Industrial & Laboratory Peripherals](categories/industrial.md)** (`3` providers) — Virtual IPP printers (PWG ippsample), SCPI instrument tooling, and OPC UA server references.

## Complete Catalog Table (Static Fallback)

| Provider | Category | OS | Levels | Verification | Maturity |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [VirtRig AsyncioTcpTransport](providers/virtrig-tcp.md) | `network` | `linux, macos, windows` | `L1` | `VERIFIED` | Implemented & Independently Verified |
| [VirtRig PosixPtyTransport](providers/virtrig-pty.md) | `serial` | `linux, macos` | `L1` | `VERIFIED` | Implemented & Independently Verified |
| [VirtRig SerialPortTransport (External OS Port Attachment)](providers/virtrig-serial.md) | `serial` | `linux, macos, windows` | `L1, L2, L3` | `VERIFIED` | Implemented (Platform Verification In Progress) |
| [VirtRig SocketCanTransport (Linux AF_CAN)](providers/virtrig-socketcan.md) | `can` | `linux` | `L1, L2` | `VERIFIED` | Implemented & Independently Verified |
| [socat Virtual PTY Relay](providers/socat-pty.md) | `serial` | `linux, macos` | `L1` | `VERIFIED` | External Provider Integration |
| [Linux tty0tty Kernel Null-Modem](providers/linux-tty0tty.md) | `serial` | `linux` | `L1, L2` | `PARTIALLY VERIFIED` | External Provider Integration |
| [Linux dummy_hcd + configfs USB CDC ACM (Level 3 Virtual Serial)](providers/linux-usb-cdc-acm-gadget.md) | `serial` | `linux` | `L1, L2, L3` | `PARTIALLY VERIFIED` | External Provider Integration |
| [com0com Windows Null-Modem Emulator](providers/win-com0com.md) | `serial` | `windows` | `—` | `UNSUPPORTED` | Unsupported / Not Applicable |
| [Microsoft VirtualSerial2 (UMDF2 Sample)](providers/win-virtualserial2.md) | `serial` | `windows` | `L1, L2` | `PARTIALLY VERIFIED` | Research-Only Capability |
| [SerialLoom Windows Virtual COM (via WHLK-signed usbip-win2 + usbser.sys)](providers/win-serialloom.md) | `serial` | `windows` | `L1, L2, L3` | `PARTIALLY VERIFIED` | External Provider Integration |
| [ser2net RFC 2217 Serial-over-TCP Daemon](providers/ser2net-rfc2217.md) | `serial` | `linux, macos` | `L1` | `PARTIALLY VERIFIED` | External Provider Integration |
| [Linux USB Gadget (dummy_hcd + configfs + FunctionFS)](providers/linux-usb-gadget.md) | `usb` | `linux` | `L1, L2, L3` | `PARTIALLY VERIFIED` | Research-Only Capability |
| [Linux USB Raw Gadget](providers/linux-raw-gadget.md) | `usb` | `linux` | `L1, L2, L3` | `PARTIALLY VERIFIED` | Research-Only Capability |
| [Linux USB/IP (vhci_hcd + User-Space Server)](providers/linux-usbip.md) | `usb` | `linux` | `L1, L2, L3` | `PARTIALLY VERIFIED` | Research-Only Capability |
| [umockdev Userspace Device Mocking](providers/linux-umockdev.md) | `usb` | `linux` | `—` | `PARTIALLY VERIFIED` | Research-Only Capability |
| [usbip-win2 (Windows UDE USB/IP Client)](providers/win-usbip-win2.md) | `usb` | `windows` | `L1, L2, L3` | `PARTIALLY VERIFIED` | Research-Only Capability |
| [macOS DriverKit IOUserUSBHostDevice](providers/macos-driverkit-usb.md) | `usb` | `macos` | `—` | `UNSUPPORTED` | Unsupported / Not Applicable |
| [Linux Network Namespaces, veth & tc netem](providers/linux-netns-veth.md) | `network` | `linux` | `L1, L2` | `PARTIALLY VERIFIED` | External Provider Integration |
| [Shopify Toxiproxy](providers/shopify-toxiproxy.md) | `network` | `linux, macos, windows` | `L1` | `VERIFIED` | External Provider Integration |
| [Containerlab Network Topology Orchestrator](providers/srl-containerlab.md) | `network` | `linux` | `L1, L2` | `PARTIALLY VERIFIED` | External Provider Integration |
| [Linux BlueZ /dev/vhci & btvirt](providers/bluez-vhci-btvirt.md) | `bluetooth` | `linux` | `L1, L2, L3` | `PARTIALLY VERIFIED` | Research-Only Capability |
| [Google Bumble Python Bluetooth Stack](providers/google-bumble.md) | `bluetooth` | `linux, macos, windows` | `L1, L3` | `PARTIALLY VERIFIED` | Research-Only Capability |
| [Google rootcanal Virtual Bluetooth Controller](providers/google-rootcanal.md) | `bluetooth` | `linux, macos` | `L1` | `PARTIALLY VERIFIED` | Research-Only Capability |
| [Linux /dev/uhid User-Space HID](providers/linux-uhid.md) | `hid` | `linux` | `L1, L2, L3` | `PARTIALLY VERIFIED` | Research-Only Capability |
| [Karabiner DriverKit VirtualHIDDevice](providers/macos-karabiner-vhid.md) | `hid` | `macos` | `L2, L3` | `PARTIALLY VERIFIED` | Research-Only Capability |
| [nefarius/ViGEmBus (Archived/EOL)](providers/win-vigembus.md) | `hid` | `windows` | `—` | `NOT APPLICABLE` | Unsupported / Not Applicable |
| [Linux SocketCAN vcan / vxcan](providers/linux-vcan.md) | `can` | `linux` | `L1, L2` | `VERIFIED` | External Provider Integration |
| [Linux can-utils (candump / cansend / cangen)](providers/linux-can-utils.md) | `can` | `linux` | `L1, L2` | `VERIFIED` | External Provider Integration |
| [python-can Library](providers/python-can.md) | `can` | `linux, macos, windows` | `L1, L2` | `VERIFIED` | External Provider Integration |
| [Linux gpio-sim + libgpiod v2](providers/linux-gpio-sim.md) | `gpio_i2c_spi` | `linux` | `L1, L2, L3` | `PARTIALLY VERIFIED` | Research-Only Capability |
| [Linux i2c-stub Kernel Module](providers/linux-i2c-stub.md) | `gpio_i2c_spi` | `linux` | `L1, L2` | `PARTIALLY VERIFIED` | Research-Only Capability |
| [Antmicro Renode SoC & Peripheral Emulator](providers/antmicro-renode.md) | `gpio_i2c_spi` | `linux, macos, windows` | `L1` | `PARTIALLY VERIFIED` | External Provider Integration |
| [PWG ippsample (ippeveprinter) Virtual IPP Printer](providers/pwg-ippsample.md) | `industrial` | `linux, macos, windows` | `L1, L2, L3` | `PARTIALLY VERIFIED` | External Provider Integration |
| [PyVISA-sim In-Process SCPI Backend](providers/pyvisa-sim.md) | `industrial` | `linux, macos, windows` | `—` | `PARTIALLY VERIFIED` | External Provider Integration |
| [open62541 / opcua-asyncio OPC UA Stacks](providers/open62541-opcua.md) | `industrial` | `linux, macos, windows` | `L1` | `PARTIALLY VERIFIED` | Research-Only Capability |

---

Need to add a new virtual hardware provider or submit OS verification evidence? See [Contributing to the Hardware Hub](../contributing/hardware-hub.md).
