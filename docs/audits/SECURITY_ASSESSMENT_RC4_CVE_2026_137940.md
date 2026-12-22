# Security Impact Assessment: `CVE-2026-137940` (`GHSA-rr9w-vmjp-9cg9`) on Published VirtRig `v0.7.0-rc.4`

- **Assessment Date:** 2026-12-22
- **Published Target Assessed:** VirtRig `v0.7.0-rc.4` (`virtrig==0.7.0rc4`, PyPI wheel `f9d990108974c9549d6aaf1689fd5f3046518bff5ed1ce107f8a81a1c98c85bc`, immutable tag `v0.7.0-rc.4` -> `9d17237`)
- **Published Stable Baseline:** VirtRig `v0.6.0` (`pip install virtrig` — **0% Pillow exposure**)
- **Advisory:** [`GHSA-rr9w-vmjp-9cg9`](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9) / [`CVE-2026-137940`](https://nvd.nist.gov/vuln/detail/CVE-2026-137940) (`MODERATE`, `CWE-190`, CVSS 4.0 `AV:L/AC:H/AT:P/PR:N/UI:P/VA:H`, published `2026-12-22T00:26:04Z`)
- **Upstream Patch:** [`python-pillow/Pillow#10641`](https://github.com/python-pillow/Pillow/pull/10641) (`f1d7ae17507a9131ee5f7599dd045a6ef4d40e08`), awaiting upstream PyPI release `> 13.0.0`
- **Overall Assessment:**
  - **Dependency-Level Exposure:** **NONE** for core `virtrig==0.7.0rc4` (`pip install --pre virtrig==0.7.0rc4`); **PRESENT** for optional `virtrig[printing]==0.7.0rc4` and `virtrig[printing-ipp]==0.7.0rc4`.
  - **Application-Level Reachability / Exploitability in VirtRig:** **NOT REACHABLE** across all VirtRig code paths and all optional transitive dependencies (`PIL.ImageMath` / `PIL._imagingmath` are never imported or called).
  - **Action on Published RC4:** Do **not** yank or modify published `v0.7.0-rc.4`; do **not** publish a GitHub Security Advisory without maintainer review. Keep `v0.7.0-rc.5` on **HOLD** until Pillow releases a patched wheel `> 13.0.0` (or maintainer authorizes a scoped waiver).

---

## 1. Official Advisory & Dependency Resolution Verification

Verified directly against PyPI JSON API (`https://pypi.org/pypi/virtrig/0.7.0rc4/json`, `https://pypi.org/pypi/pillow/json`) and OSV (`https://api.osv.dev/v1/vulns/GHSA-rr9w-vmjp-9cg9`):

1. **Published `virtrig==0.7.0rc4` Metadata (`requires_dist`):**
   - Core dependencies: `pydantic<3,>=2.7`, `pymodbus<4,>=3.7`, `pyyaml<7,>=6.0` (**no Pillow**).
   - Optional extras:
     - `pillow<14,>=11.0; extra == "printing"`
     - `pillow<14,>=11.0; extra == "printing-ipp"`
2. **OSV Affected Range:** `introduced: 0` through `last_affected: 13.0.0` (all currently published Pillow versions on PyPI; latest PyPI version as of `2026-12-22` is `pillow==13.0.0`).
3. **Clean Isolated RC4 Installation Tests (`--no-cache`, Python 3.12):**
   - `pip install "virtrig==0.7.0rc4"` -> installs `8` packages; `importlib.util.find_spec("PIL")` is **`None`** (**0% exposure**).
   - `pip install "virtrig[printing,printing-ipp]==0.7.0rc4"` -> installs `13` packages including **`pillow==13.0.0`** (affected version).

---

## 2. Static & Dynamic Reachability Evidence on Published `0.7.0rc4`

### A. Complete Transitive Static Scan (Installed `0.7.0rc4` Site-Packages)

Scanned every `.py` file inside the clean isolated `virtrig[printing,printing-ipp]==0.7.0rc4` environment for any reference to `ImageMath` or `_imagingmath`:

| Installed Package | Files Referencing `ImageMath` / `_imagingmath` | Reachable from VirtRig? |
| :--- | :--- | :---: |
| `virtrig` (`0.7.0rc4`) | `0` files (`[]`) | **No** |
| `barcode` (`python-barcode==0.16.1`) | `0` files (`[]`) | **No** |
| `segno` (`1.6.6`) | `0` files (`[]`) | **No** |
| `pypdfium2` (`5.16.0`) | `0` files (`[]`) | **No** |
| `PIL` (`pillow==13.0.0`) | `1` file (`PIL/ImageMath.py` only — no other PIL module imports it) | **No** |

### B. Dynamic Crafted Mode-`I` (`INT32_MIN`) TIFF Proof on Published `0.7.0rc4`

Constructed a genuine signed 32-bit mode-`I` TIFF (`b"II*\x00"`, `1,158` bytes, pixel value `-2147483648` = `INT32_MIN`, matching the upstream advisory trigger precondition) and submitted it directly to every image-accepting public API in published `virtrig==0.7.0rc4`:

| Published `0.7.0rc4` Entry Point | Observed Result on Crafted Mode-`I` TIFF | `PIL.ImageMath` Imported? |
| :--- | :--- | :---: |
| `render_document_bytes(tiff, content_type="image/tiff")` | `FAILED` (`UNSUPPORTED_FORMAT`) | **False** |
| `render_document_bytes(tiff, content_type="image/png")` | Decoded via Pillow auto-sniffing (`COMPLETE`) — **hardened on `main` (`8e3cfa2`) to reject** | **False** |
| `render_document_bytes(tiff, content_type="image/jpeg")` | Decoded via Pillow auto-sniffing (`COMPLETE`) — **hardened on `main` (`8e3cfa2`) to reject** | **False** |
| `render_document_bytes(tiff, content_type="application/pdf")` | `FAILED` (`PDF_LOAD_ERROR`) | **False** |
| `decode_barcodes_from_png(tiff)` | Returned `[]` (no crash) — **hardened on `main` (`8e3cfa2`) to reject non-PNG** | **False** |
| `compare_png_images(tiff, tiff)` | Returned diff (no crash) — **hardened on `main` (`8e3cfa2`) to reject non-PNG** | **False** |

- After executing all of the above: `"PIL.ImageMath" in sys.modules == False` and `"PIL._imagingmath" in sys.modules == False`.
- **CPU Architecture Note:** On x86_64 (`IDIV`), direct invocation of `PIL.ImageMath` with `INT32_MIN / -1` or `% -1` raises `SIGFPE`; on ARM64 (`SDIV`), hardware division does not trap. Regardless of CPU architecture, VirtRig never imports or executes `PIL.ImageMath`, so the vulnerable C macros (`DIV_I`/`MOD_I` in `_imagingmath.c`) cannot be reached through VirtRig.

---

## 3. Defense-in-Depth Hardening Applied on `main` (`8e3cfa2`)

Although `CVE-2026-137940` is not reachable through VirtRig, our dynamic MIME-spoofing test revealed that `0.7.0rc4`'s `Image.open(BytesIO(raw_bytes))` allowed Pillow to auto-sniff non-PNG/JPEG formats (including `TiffImagePlugin`) when a caller spoofed `content_type="image/png"` or `"image/jpeg"`.

Commit `8e3cfa2` (post-RC4 `main`) closed that broader decoder surface by passing explicit `formats=["PNG"]` / `formats=["JPEG"]` allowlists in:
- `src/virtrig/printing/document_renderer.py` (`_render_image_in_process`)
- `src/virtrig/printing/barcodes.py` (`render_qr_code`, `decode_barcodes_from_png`)
- `src/virtrig/printing/testing.py` (`compare_png_images`)

Verified by `tests/test_mes_packaging_line.py::test_strict_pillow_format_allowlist_rejects_spoofed_mode_i_tiff`: crafted mode-`I` TIFFs submitted under `image/tiff`, spoofed `image/png`, or spoofed `image/jpeg` are now rejected before `TiffImagePlugin` is ever invoked.

---

## 4. Existing Resource & Isolation Mitigations in `v0.7.0-rc.4`

- Loopback-only binding (`127.0.0.1` / `localhost`) by default across all thermal, IPP, and inspector endpoints.
- Strict `SecurityLimits`: `max_job_bytes` (`2 MiB`), `max_pixels` (`16 MP`), `max_total_pixels_per_job` (`64 MP`), `max_render_seconds` (`10 s`), `PIL.Image.MAX_IMAGE_PIXELS` enforced.
- Isolated worker subprocess for untrusted IPP document rendering (`_render_worker.py` with wall-clock timeout and POSIX `RLIMIT_FSIZE`).

---

## 5. Draft User-Facing Mitigation Note (FOR MAINTAINER APPROVAL — NOT PUBLISHED)

> **Status:** Draft text prepared for maintainer review only. Not published as a GitHub Security Advisory or release note edit.

```markdown
### Security Note for `virtrig[printing]` / `virtrig[printing-ipp]` `v0.7.0-rc.4` Users (`CVE-2026-137940`)

- **Who is affected:** Users who installed optional printing extras (`virtrig[printing]==0.7.0rc4`
  or `virtrig[printing-ipp]==0.7.0rc4`), which currently resolve `pillow==13.0.0` from PyPI.
  Users of core `virtrig` (`pip install virtrig`, stable `v0.6.0` or `v0.7.0-rc.4` without
  printing extras) do **not** install Pillow and are unaffected.
- **Impact in VirtRig:** Upstream advisory `GHSA-rr9w-vmjp-9cg9` (`CVE-2026-137940`, Moderate)
  affects `PIL.ImageMath` integer division/modulo on crafted 32-bit signed mode-`I` TIFF images.
  VirtRig and its optional printing dependencies (`python-barcode`, `segno`, `pypdfium2`) do
  **not** import or invoke `PIL.ImageMath`; this vulnerability is not reachable through VirtRig.
- **Recommended action:**
  1. Continue keeping VirtRig virtual printers bound to loopback (`127.0.0.1` / `localhost`).
  2. Do not pass untrusted TIFF files to `PIL.ImageMath` in surrounding application code.
  3. Upgrade `pillow` once upstream publishes a patched PyPI release containing
     `python-pillow/Pillow#10641` (`> 13.0.0`), at which point VirtRig will publish an updated
     release candidate with the patched lockfile.
```
