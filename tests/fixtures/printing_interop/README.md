# Independent Printing Interoperability Fixtures

All payloads in this directory are **100% synthetic** and captured directly from **unmodified, independently developed open-source printing clients** under Apache-2.0-compatible MIT licenses (all verified `0` advisories on OSV):

| Fixture | Producer Client | License | Description |
| :--- | :--- | :---: | :--- |
| `simple_zpl2_0_3_0_50x70.zpl` | `simple-zpl2==0.3.0` (PyPI) | MIT | 50×70 mm ZPL II label with box, text, Code 128 (`SZPL2-5070-OK`), QR (`https://virtrig.invalid/simple-zpl2`) |
| `python_escpos_3_1_80mm.bin` | `python-escpos==3.1` (PyPI) | MIT | 80 mm ESC/POS receipt with bold/aligned text, Code 128 (`PYESCPOS-80-OK`), QR (`https://virtrig.invalid/python-escpos`), monochrome `GS v 0` raster logo, `GS V` cut |
| `rust_tspl2_0_3_0_50x70.tspl` | `tspl2==0.3.0` (crates.io, Rust) | MIT | 50×70 mm TSPL2 label (`gap_offset=0 mm`) with `BOX`, `BAR`, `TEXT`, Code 128 (`RUST-TSPL2-OK`), QR (`https://virtrig.invalid/rust-tspl2`), `PRINT 1,1` |
| `rust_tspl2_0_3_0_gap_omitted.tspl` | `tspl2==0.3.0` (crates.io, Rust) | MIT | Same Rust client with `gap_offset: None` emitting single-operand `GAP 3 mm` (exercises explicit `UNSUPPORTED_COMMAND` / `PARTIAL` diagnostic) |
| `golden_fontfree_zpl_50x70.{zpl,png}` | Deterministic font-free ZPL II | Apache-2.0 | Pure vector (`^GB`, `^GE`, `^GD`) + HRI-free Code 128 + QR golden PNG (`50×70 mm @ 8 dpmm`) for cross-OS pixel-exact (`rmse == 0.0`) visual regression |
| `golden_fontfree_tspl_50x70.{tspl,png}` | Deterministic font-free TSPL2 | Apache-2.0 | Pure vector (`BOX`, `BAR`) + binary `BITMAP` + HRI-free Code 128 + QR golden PNG (`50×70 mm @ 8 dpmm`) for cross-OS pixel-exact (`rmse == 0.0`) visual regression |
| `zpl_gfa_rle_logo_50x70.{zpl,png}` | Deterministic Zebra ZPL II `^GFA` RLE (`main`, post-`v0.7.0-rc.4`) | Apache-2.0 | 64×32 monochrome bitmap compressed `10×` via official Zebra RLE (`!`, `,`, `:`, `R`, `J`) + HRI-free Code 128 (`RLE-GFA-01`) + QR golden PNG (`max_mae == 0.0`) |

## Scope Boundary (Simulated vs. Physical Printers)

These fixtures and visual regression baselines verify **VirtRig's local software rendering, protocol parsing, TCP framing, media geometry, and barcode decodability**. They do **not** claim bit-identical output or firmware equivalence with physical Zebra, Epson, or TSC thermal printer hardware.

## Live Client Reproduction

Run the live unmodified clients over real loopback TCP (`127.0.0.1`) against VirtRig:

```bash
uv run --extra printing python scripts/app_compat/printing_clients/run_interop.py
```
