#!/usr/bin/env python3
"""Automated static-site verification for the built VirtRig documentation portal.

Checks:
1. Required outputs exist (index.html, search.json, sitemap.xml, hardware-catalog.json,
   all 8 category pages, and all 35 provider pages from catalog.json).
2. Every internal href/src link across all generated HTML pages resolves to a real file
   within ``site/`` (zero broken internal links) and avoids root-absolute paths that break
   under GitHub Pages ``/VirtRig/`` subpath hosting.
3. Zero local machine paths, private company references, or credential patterns appear
   anywhere in generated HTML/JSON/JS/CSS/XML files.
"""

from __future__ import annotations

import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from virtrig.hardware.catalog import load_hardware_catalog

REPO_ROOT = Path(__file__).resolve().parent.parent
SITE_DIR = REPO_ROOT / "site"

FORBIDDEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("macOS local path", re.compile(r"/Users/[A-Za-z0-9._-]+/")),
    ("Windows local path", re.compile(r"[A-Za-z]:\\Users\\[A-Za-z0-9._-]+\\")),
    ("local workspace name", re.compile(r"project_vulkan", re.IGNORECASE)),
    ("private ERP reference", re.compile(r"\bAccord\s+ERP\b", re.IGNORECASE)),
    ("GitHub token", re.compile(r"\b(?:ghp_|gho_|github_pat_)[A-Za-z0-9_]{10,}\b")),
    ("PyPI token", re.compile(r"\bpypi-AgE[A-Za-z0-9_-]{10,}\b")),
)


class _LinkCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self.meta_description: str | None = None
        self.canonical_href: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k: (v or "") for k, v in attrs}
        for attr, val in attrs:
            if attr in ("href", "src") and val:
                self.links.append((attr, val))
        if tag == "meta" and attr_map.get("name", "").lower() == "description":
            self.meta_description = attr_map.get("content", "").strip()
        if tag == "link" and attr_map.get("rel", "").lower() == "canonical":
            self.canonical_href = attr_map.get("href", "").strip()


def _resolve_internal(html_file: Path, raw_url: str, site_root: Path) -> Path | None:
    parsed = urlsplit(raw_url)
    if parsed.scheme in ("http", "https", "mailto", "tel", "javascript", "data"):
        return None
    if not parsed.path:
        return None  # Pure #fragment link on current page
    path_str = parsed.path
    if path_str.startswith("/"):
        # Allow /VirtRig/ base-path URLs if emitted, strip prefix
        if path_str.startswith("/VirtRig/"):
            rel = path_str[len("/VirtRig/") :]
            target = (site_root / rel).resolve()
        else:
            return Path("__INVALID_ROOT_ABSOLUTE__")
    else:
        target = (html_file.parent / path_str).resolve()

    if target.is_dir() or (not target.exists() and (target / "index.html").exists()):
        target = target / "index.html"
    return target


def main() -> int:
    if not SITE_DIR.is_dir():
        print(f"ERROR: Built site directory not found at {SITE_DIR}", file=sys.stderr)
        return 1

    errors: list[str] = []
    catalog = load_hardware_catalog()

    # 1. Required top-level & generated catalog files
    required = [
        SITE_DIR / "index.html",
        SITE_DIR / "search.json",
        SITE_DIR / "sitemap.xml",
        SITE_DIR / "assets" / "hardware-catalog.json",
        SITE_DIR / "hardware-hub" / "index.html",
    ]
    for entry in catalog.solutions:
        required.append(SITE_DIR / "hardware-hub" / "providers" / entry.id / "index.html")
    for cat in sorted({e.category for e in catalog.solutions}):
        required.append(SITE_DIR / "hardware-hub" / "categories" / cat / "index.html")

    for req in required:
        if not req.is_file():
            errors.append(f"Missing required output file: {req.relative_to(SITE_DIR)}")

    # Verify static catalog JSON count & base URL in sitemap
    cat_json_path = SITE_DIR / "assets" / "hardware-catalog.json"
    if cat_json_path.is_file():
        data = json.loads(cat_json_path.read_text(encoding="utf-8"))
        if data.get("count") != len(catalog.solutions):
            errors.append(
                "Static hardware-catalog.json count mismatch: "
                f"{data.get('count')} != {len(catalog.solutions)}"
            )

    sitemap_path = SITE_DIR / "sitemap.xml"
    if sitemap_path.is_file():
        sm = sitemap_path.read_text(encoding="utf-8")
        if "https://wikkiwk.github.io/VirtRig/" not in sm:
            errors.append("sitemap.xml does not contain GitHub Pages base URL /VirtRig/")

    # 2. Internal link, subpath, canonical URL, and unique meta description checks
    html_files = sorted(SITE_DIR.rglob("*.html"))
    site_resolved = SITE_DIR.resolve()
    total_links_checked = 0
    seen_descriptions: dict[str, Path] = {}
    seo_pages_checked = 0
    for hf in html_files:
        rel_hf = hf.relative_to(SITE_DIR)
        is_special = rel_hf.name == "404.html" or (
            len(rel_hf.parts) == 1 and rel_hf.name.startswith("google")
        )
        parser = _LinkCollector()
        parser.feed(hf.read_text(encoding="utf-8"))
        for attr, val in parser.links:
            resolved = _resolve_internal(hf, val, site_resolved)
            if resolved is None:
                continue
            total_links_checked += 1
            if str(resolved) == "__INVALID_ROOT_ABSOLUTE__":
                errors.append(f"Root-absolute {attr}={val!r} in {rel_hf} breaks /VirtRig/ subpath")
            elif not str(resolved).startswith(str(site_resolved)) or not resolved.exists():
                errors.append(f"Broken internal {attr}={val!r} in {rel_hf}")
        if not is_special:
            seo_pages_checked += 1
            if not parser.canonical_href or not parser.canonical_href.startswith(
                "https://wikkiwk.github.io/VirtRig/"
            ):
                errors.append(f"Missing or invalid canonical URL in {rel_hf}")
            if not parser.meta_description:
                errors.append(f"Missing meta description in {rel_hf}")
            elif parser.meta_description in seen_descriptions:
                other = seen_descriptions[parser.meta_description]
                errors.append(f"Duplicate meta description in {rel_hf} (same as {other})")
            else:
                seen_descriptions[parser.meta_description] = rel_hf

    # 3. Leak / sensitive-string scan across generated text assets
    scanned_files = 0
    for ext in ("*.html", "*.json", "*.xml", "*.js", "*.css"):
        for fpath in sorted(SITE_DIR.rglob(ext)):
            # Scan all generated portal HTML/JSON/XML/JS/CSS assets for forbidden strings
            scanned_files += 1
            text = fpath.read_text(encoding="utf-8", errors="ignore")
            for label, pattern in FORBIDDEN_PATTERNS:
                match = pattern.search(text)
                if match:
                    errors.append(
                        f"Forbidden {label} ({match.group(0)!r}) in {fpath.relative_to(SITE_DIR)}"
                    )

    if errors:
        print(f"Docs verification FAILED with {len(errors)} error(s):", file=sys.stderr)
        for err in errors[:40]:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"Docs verification PASSED: {len(html_files)} HTML pages ({seo_pages_checked} canonical "
        f"with unique meta descriptions), {total_links_checked} internal links checked (0 broken), "
        f"{len(catalog.solutions)} provider pages verified, "
        f"{scanned_files} built assets scanned (0 leaks)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
