# Cross-Language Thermal Printing Clients (Go, Java, C#/.NET)

These independently executable clients demonstrate real raw-TCP network
interoperability against VirtRig's Virtual Printing Lab (**ZPL II**, **TSPL2**,
and **ESC/POS**) without any VirtRig SDK imports or third-party dependencies.

> **Scope Boundary (Issue `#32`):** Cross-language **IPP** clients and
> controlled mDNS/AirPrint discovery tests remain reserved for community
> [Issue `#32`](https://github.com/WIKKIwk/VirtRig/issues/32). These examples
> cover raw-TCP thermal label and receipt protocols only.

## Clients & Dependency / License Audit

| Language | Directory | Toolchain | External Packages | License |
| :--- | :--- | :--- | :--- | :--- |
| **Go** | `printing_go/` | Go 1.21+ (`net`, `encoding/json`) | None (pure Go stdlib) | Apache-2.0 |
| **Java** | `printing_java/` | OpenJDK 17+ (`java.net.Socket`) | None (pure JDK stdlib) | Apache-2.0 |
| **C# / .NET** | `printing_dotnet/` | .NET 8 SDK (`System.Net.Sockets.TcpClient`) | None (pure .NET BCL) | Apache-2.0 |

Zero third-party NuGet, Maven, or Go module dependencies are pulled at build or
runtime, ensuring offline execution, deterministic builds, and full Apache-2.0
compatibility with VirtRig.

## Verified Protocol Scenarios

Every client implements five modes (`--mode normal|fault-check|recover|refused-check|interrupted`):

1. **`normal`**:
   - **ZPL II**: queries `~HI` and `~HS` (verifying ready flags), prints a
     `50 × 70 mm` (`8 dpmm`) label containing a Code 128 barcode and QR Code.
   - **TSPL2**: queries `<ESC>!?` (`0x1B 0x21 0x3F`, verifying `0x00` ready),
     prints a `100 × 150 mm` (`8 dpmm`) shipping label with `BOX`, `CIRCLE`,
     `ELLIPSE`, `DIAGONAL`, Code 128, QR Code, and `DMATRIX` Data Matrix.
   - **ESC/POS**: queries `DLE EOT 1` (`0x10 0x04 0x01`, verifying online bit),
     prints an `80 mm` (`203 DPI`) receipt with QR Code and full cut (`GS V 0`).
2. **`fault-check`**: reads live protocol fault responses when VirtRig injects
   ZPL `media_out` (`~HS`), TSPL `cover_open` (`<ESC>!?` bit `0x01`), and
   ESC/POS `media_out` (`DLE EOT 4` bits `0x60`).
3. **`recover`**: sends ZPL `~JA~PS` (cancel all + resume pause) and verifies
   `~HS` transitions back to unpaused (`0`).
4. **`refused-check`**: verifies TCP connection refusal while VirtRig simulates
   an offline outage (`set_refusing_connections(True)`), followed by clean
   reconnection when brought back online.
5. **`interrupted`**: transmits a truncated ZPL job missing `^XZ`, disconnects,
   and follows with a valid recovery label to verify VirtRig marks the first
   job `interrupted=True` and renders the recovery job cleanly.

## Reproducible Execution

Run the automated orchestrator (builds and executes all installed toolchains,
decodes every rendered barcode with `zxing-cpp`, verifies pixel-identical
cross-language visual fixtures, and checks FD/task cleanup):

```bash
# Run all locally available toolchains (Go, Java, C#/.NET)
uv run --extra printing python scripts/cross_lang_printing_interop.py

# Fail if any of Go, Java, or .NET SDK is missing (used in Ubuntu CI)
uv run --extra printing python scripts/cross_lang_printing_interop.py --require-all
```

Or run an individual client manually against a live VirtRig printer instance:

```bash
# Go
cd examples/cross_language/printing_go && go run . --zpl-port 9210 --tspl-port 9211 --escpos-port 9212 --lot-id LOT-001 --mode normal

# Java
javac examples/cross_language/printing_java/ThermalPrintingClient.java
java -cp examples/cross_language/printing_java ThermalPrintingClient --zpl-port 9210 --tspl-port 9211 --escpos-port 9212 --lot-id LOT-001 --mode normal

# C# / .NET
dotnet run --project examples/cross_language/printing_dotnet -- --zpl-port 9210 --tspl-port 9211 --escpos-port 9212 --lot-id LOT-001 --mode normal
```

## Verification Boundary

- **Verified:** Real TCP socket interoperability between compiled Go, Java, and
  C#/.NET binaries and VirtRig's simulated ZPL II, TSPL2, and ESC/POS printers,
  including status polling, fault detection, recovery, barcode decodability,
  and cross-language visual parity.
- **Not Claimed:** Physical Zebra, TSC, or Epson firmware equivalence, or
  third-party vendor SDK wrappers.
