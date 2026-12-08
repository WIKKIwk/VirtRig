# VirtRig Search Discoverability Audit & Google Search Console Guide

**Audit Date:** 2026-12-08 (UTC)  
**Target Live URL:** <https://wikkiwk.github.io/VirtRig/>  
**Hosting & Generator:** GitHub Pages (`build_type: workflow`, HTTPS + HSTS enforced) / Zensical (`0.1.5`)  
**Standards Referenced:** Google Search Central Documentation (<https://developers.google.com/search/docs>), RFC 9309 (Robots Exclusion Protocol), Sitemaps Protocol 0.9

---

## 1. Honest Indexing Status (4-Tier Distinction)

Per Google Search Central guidance, HTTP `200` availability or informal `site:` queries do **not** constitute proof of complete search engine indexing. As of **2026-12-08**:

| Discoverability Stage | Observed State | Evidence |
| :--- | :--- | :--- |
| **1. Publicly Accessible** | **73 / 73 canonical pages + 4 core assets (`HTTP 200` over HTTPS)** | Direct HTTPS crawl of `sitemap.xml` (`73` URLs), `assets/hardware-catalog.json`, `search.json`, `stylesheets/extra.css`, `javascripts/hardware-hub.js` (`0` errors, `0` leaks). |
| **2. Discoverable** | **Active across 4 public entry points** | Linked from GitHub repository `homepage` field (`https://github.com/WIKKIwk/VirtRig`), `README.md`, PyPI `virtrig==0.6.0` `Documentation` project URL (`https://pypi.org/project/virtrig/`), and `https://wikkiwk.github.io/VirtRig/sitemap.xml`. |
| **3. Crawled by Search Engines** | **Unconfirmed (pending GSC)** | GitHub Pages does not expose raw Googlebot server access logs; crawl activity can only be confirmed after registering the property in Google Search Console (Section 4). |
| **4. Confirmed Indexed** | **`0` confirmed indexed pages** | `site:wikkiwk.github.io/VirtRig` returned `0` results on `2026-12-08` (expected: the portal was first deployed publicly today and has not yet been submitted in GSC). |

---

## 2. Live Technical SEO Audit Findings

| Audit Dimension | Status | Observed Finding & Technical Action |
| :--- | :--- | :--- |
| **Crawlability & Indexability** | **Pass** | Zero `<meta name="robots" content="noindex">` tags and zero `X-Robots-Tag: noindex` headers across all live pages. Pure static HTML renders full content without requiring client-side JS execution (Hardware Hub includes a full static Markdown fallback table alongside progressive JS filtering). |
| **`robots.txt` (RFC 9309)** | **Pass with Subpath Caveat** | Both `https://wikkiwk.github.io/robots.txt` and `https://wikkiwk.github.io/VirtRig/robots.txt` return HTTP `404`. Per RFC 9309 §2.3.1.4 and Google Search Central, crawlers ONLY read `robots.txt` at the **origin root** (`/robots.txt`), never inside a `/VirtRig/` subdirectory, and treat HTTP `404` as **full crawl permission**. Creating a subdirectory `/VirtRig/robots.txt` would be ignored by Googlebot; an origin-root `robots.txt` (optional) would only exist if the maintainer later creates a user site repository `WIKKIwk/WIKKIwk.github.io`. |
| **XML Sitemap** | **Pass** | `https://wikkiwk.github.io/VirtRig/sitemap.xml` returns HTTP `200`, valid Sitemaps 0.9 XML, listing all `73` canonical HTTPS URLs under `https://wikkiwk.github.io/VirtRig/` (excluding `404.html`). |
| **Canonical URLs** | **Pass** | Every audited HTML page emits an exact self-referencing `<link rel="canonical" href="https://wikkiwk.github.io/VirtRig/...">` matching `sitemap.xml` with trailing slashes. |
| **Page Titles** | **Pass** | Every page emits a unique, descriptive `<title>` (`<Page Title> - VirtRig — Real protocols. Virtual devices.`). |
| **Meta Descriptions** | **Defect Found → Fixed** | **Confirmed technical defect:** On initial launch (`6462a51`), all `73` pages inherited the exact same global `site_description` from `zensical.toml` (`73/73` duplicate `<meta name="description">`). **Fix implemented in Milestone 14:** Verified Zensical renders YAML front matter `description:` directly into `<meta name="description">`; updated `scripts/generate_hardware_hub.py` to generate unique, accurate, catalog-derived descriptions for all `44` Hardware Hub pages and added unique descriptions to all `29` curated pages (`73/73` unique descriptions, enforced automatically by `scripts/verify_docs_site.py`). |
| **Semantic HTML** | **Pass** | Exactly one `<h1>` per page, clean `<header>`, `<nav>`, `<main>`, `<article>`, and responsive `.md-typeset__scrollwrap` table wrappers. |
| **Mobile Usability** | **Pass** | Independently verified in headless Chromium at `390×844`: `0` horizontal document overflow (`375px` content width), stacked 1-column filter controls & cards, working mobile navigation drawer, and legible tap targets. |
| **Internal Linking & Subpath** | **Pass** | `4,296` internal links checked (`0` broken, `0` root-absolute `/...` links escaping `/VirtRig/`). All 35 provider pages and 8 recipes are reachable in ≤2 clicks from the homepage and Hardware Hub. |
| **Duplicate Content** | **Pass** | Trailing-slash canonical URLs match `sitemap.xml` 1:1; no duplicate query-string pages or mirrored repository dumps (`docs/audits/` and `docs/issues/` stay out of the portal root). |
| **HTTPS & HSTS** | **Pass** | HTTP `80` redirects `301` → HTTPS `443`; HTTPS serves `HTTP/2 200` with `strict-transport-security: max-age=31556952`. |

---

## 3. Confirmed Technical Improvements Applied (No Spam / No Stuffing)

Only verified technical shortcomings were addressed:

1. **Unique Page-Specific Meta Descriptions (All `73` Pages):** Added concise, factual YAML front matter `description:` entries to all `29` curated portal pages and automatically generated unique descriptions from `src/virtrig/hardware/catalog.json` inside `scripts/generate_hardware_hub.py` for the Hardware Hub index, `8` category pages, and `35` provider pages.
2. **Automated SEO Guardrail in CI (`scripts/verify_docs_site.py`):** Extended `scripts/verify_docs_site.py` to assert that every canonical page in `sitemap.xml` has:
   - An exact `<link rel="canonical" href="https://wikkiwk.github.io/VirtRig/...">` tag.
   - A non-empty, unique `<meta name="description">` tag (preventing regressions back to duplicate site-wide descriptions).
   - Safely ignores any future `google*.html` verification file if placed in `docs/portal/`.
3. **PyPI `Documentation` Metadata Link (`fa1409d`):** Updated `[project.urls] Documentation` in `pyproject.toml` to `https://wikkiwk.github.io/VirtRig/` for `virtrig==0.6.0`, giving search crawlers and developers a direct authoritative link from PyPI.

---

## 4. Google Search Console Setup Guide (Manual Maintainer Steps)

Because `https://wikkiwk.github.io/VirtRig/` is a **GitHub Pages project site** hosted on `wikkiwk.github.io` (where DNS TXT verification is not available without a custom domain), Google Search Console requires a **URL-prefix property** (not a Domain property).

### Supported Verification Methods Evaluated

| Method | Suitable for `https://wikkiwk.github.io/VirtRig/`? | Recommendation |
| :--- | :---: | :--- |
| **HTML File Upload** (`docs/portal/google<token>.html`) | **Yes** | **Recommended.** Verified empirically with Zensical `0.1.5`: placing Google's verification file directly in `docs/portal/` copies it verbatim to `site/google<token>.html` (`https://wikkiwk.github.io/VirtRig/google<token>.html`) with zero template overrides or CI changes. |
| **HTML `<meta>` Tag** (`<meta name="google-site-verification" ...>`) | **Yes (requires theme override)** | Requires creating a Zensical `custom_dir` `main.html` template override; unnecessary extra maintenance compared to HTML file upload. |
| **DNS TXT Record** | **No** | Cannot configure DNS records on `github.io` without a custom domain. |
| **Google Analytics / GTM** | **Not recommended** | VirtRig's documentation portal intentionally ships zero third-party analytics/tracking scripts. |

### Step-by-Step Manual Procedure (Requires Maintainer Google Account)

> **Boundary Notice:** No verification tokens have been fabricated, and no automated access to your Google account has been attempted. Perform the steps below directly in your browser.

1. **Open Google Search Console:**
   - Visit <https://search.google.com/search-console/welcome> and sign in with your Google account.
2. **Add the URL-Prefix Property:**
   - Select the **URL prefix** card (right column — **not** Domain).
   - Enter the exact URL including trailing slash:
     ```text
     https://wikkiwk.github.io/VirtRig/
     ```
   - Click **Continue**.
3. **Verify Ownership via HTML File Upload:**
   - Expand **HTML file** and click the download button to obtain Google's uniquely generated verification file (for example, `google<your-unique-token>.html`).
   - Save that exact unmodified file into the VirtRig repository at:
     ```text
     docs/portal/google<your-unique-token>.html
     ```
   - Commit and push to `main`:
     ```bash
     git add docs/portal/google*.html
     git commit -m "chore: add Google Search Console ownership verification file"
     git push origin main
     ```
   - Wait ~60 seconds for the `Documentation Portal Verification & Deployment` GitHub Actions workflow to finish, then confirm the file loads at:
     ```text
     https://wikkiwk.github.io/VirtRig/google<your-unique-token>.html
     ```
   - Return to Google Search Console and click **Verify**. *(Keep the file in `docs/portal/` permanently so ownership verification does not lapse.)*
4. **Submit the XML Sitemap:**
   - In the left sidebar, open **Indexing → Sitemaps**.
   - Under **Add a new sitemap**, enter:
     ```text
     sitemap.xml
     ```
     (GSC prefixes it automatically to `https://wikkiwk.github.io/VirtRig/sitemap.xml`.)
   - Click **Submit** and confirm Status becomes **Success** with `73` discovered URLs.
5. **Inspect Priority URLs & Request Initial Indexing:**
   - Use the top **URL Inspection** search bar to inspect and optionally click **Request Indexing** on key landing pages (limit to a handful of core entry points — Google will follow internal links and `sitemap.xml` for the rest):
     - `https://wikkiwk.github.io/VirtRig/`
     - `https://wikkiwk.github.io/VirtRig/hardware-hub/`
     - `https://wikkiwk.github.io/VirtRig/recipes/modbus-tcp/`
     - `https://wikkiwk.github.io/VirtRig/recipes/mt-sics-scale/`
     - `https://wikkiwk.github.io/VirtRig/recipes/socketcan-vcan/`
6. **Monitor Indexing & Organic Search Performance:**
   - **Indexing → Pages:** Track *Indexed* vs. *Not indexed* counts and reasons (e.g., *Discovered – currently not indexed* vs. *Crawled – currently not indexed*).
   - **Performance → Search results:** Review genuine impressions, clicks, average position, and developer queries (such as *"modbus simulator pytest"*, *"virtual serial port testing python"*, *"socketcan vcan ci"*) after 2–4 weeks of live crawl history.
