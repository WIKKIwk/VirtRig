/* VirtRig Hardware Hub — Zero-dependency static catalog filter */

(function () {
  "use strict";

  const BADGE_CLASS = {
    VERIFIED: "vr-badge--verified",
    "PARTIALLY VERIFIED": "vr-badge--partial",
    UNVERIFIED: "vr-badge--research",
    UNSUPPORTED: "vr-badge--unsupported",
    "NOT APPLICABLE": "vr-badge--unsupported",
  };

  const MATURITY_CLASS = {
    implemented_verified: "vr-badge--verified",
    implemented_partial: "vr-badge--partial",
    external_integration: "vr-badge--external",
    research_only: "vr-badge--research",
    unsupported: "vr-badge--unsupported",
  };

  function escapeHtml(text) {
    return String(text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function initHardwareHub() {
    const root = document.getElementById("vr-hub-app");
    if (!root || root.dataset.vrInitialized === "1") {
      return;
    }
    root.dataset.vrInitialized = "1";

    const qInput = document.getElementById("vr-filter-q");
    const catSel = document.getElementById("vr-filter-category");
    const osSel = document.getElementById("vr-filter-os");
    const statusSel = document.getElementById("vr-filter-status");
    const levelSel = document.getElementById("vr-filter-level");
    const privSel = document.getElementById("vr-filter-priv");
    const matSel = document.getElementById("vr-filter-maturity");
    const resetBtn = document.getElementById("vr-filter-reset");
    const summaryEl = document.getElementById("vr-hub-summary");
    const resultsEl = document.getElementById("vr-hub-results");

    if (!qInput || !catSel || !resultsEl || !summaryEl) {
      return;
    }

    const catalogUrl = root.getAttribute("data-catalog-url") || "../assets/hardware-catalog.json";
    let providers = [];

    function render() {
      const q = qInput.value.trim().toLowerCase();
      const cat = catSel.value;
      const os = osSel.value;
      const status = statusSel.value;
      const level = levelSel.value;
      const priv = privSel.value;
      const mat = matSel.value;

      const filtered = providers.filter(function (p) {
        if (cat && p.category !== cat) return false;
        if (os && p.platforms.indexOf(os) === -1) return false;
        if (status && p.verification_status !== status) return false;
        if (level && p.capability_levels.indexOf(level) === -1) return false;
        if (priv && p.privilege_bucket !== priv) return false;
        if (mat && p.maturity_code !== mat) return false;
        if (q && p.search_blob.indexOf(q) === -1) return false;
        return true;
      });

      summaryEl.textContent =
        "Showing " + filtered.length + " of " + providers.length + " audited hardware providers.";

      if (filtered.length === 0) {
        resultsEl.innerHTML =
          '<p class="vr-provider-meta">No providers match the active filters. Try clearing one or more filters.</p>';
        return;
      }

      resultsEl.innerHTML = filtered
        .map(function (p) {
          const levels = p.capability_levels.length ? p.capability_levels.join(", ") : "N/A";
          const stCls = BADGE_CLASS[p.verification_status] || "vr-badge--research";
          const matCls = MATURITY_CLASS[p.maturity_code] || "vr-badge--research";
          return (
            '<article class="vr-provider-card">' +
            '<h3><a href="' +
            escapeHtml(p.url) +
            '">' +
            escapeHtml(p.name) +
            "</a></h3>" +
            '<div><span class="vr-badge ' +
            matCls +
            '">' +
            escapeHtml(p.maturity_label) +
            '</span><span class="vr-badge ' +
            stCls +
            '">' +
            escapeHtml(p.verification_status) +
            "</span></div>" +
            '<p class="vr-provider-meta"><strong>ID:</strong> <code>' +
            escapeHtml(p.id) +
            "</code> · <strong>OS:</strong> " +
            escapeHtml(p.platforms.join(", ")) +
            " · <strong>Levels:</strong> " +
            escapeHtml(levels) +
            "</p>" +
            '<p class="vr-provider-meta"><strong>License:</strong> ' +
            escapeHtml(p.license) +
            " · <strong>Privileges:</strong> " +
            escapeHtml(p.privileges) +
            "</p>" +
            '<p class="vr-provider-integration">' +
            escapeHtml(p.virtrig_integration) +
            "</p>" +
            "</article>"
          );
        })
        .join("");
    }

    fetch(catalogUrl)
      .then(function (resp) {
        if (!resp.ok) throw new Error("HTTP " + resp.status);
        return resp.json();
      })
      .then(function (data) {
        providers = data.providers || [];
        render();
      })
      .catch(function () {
        summaryEl.textContent =
          "Interactive filter unavailable in this preview context; use the complete static table below.";
      });

    [qInput, catSel, osSel, statusSel, levelSel, privSel, matSel].forEach(function (el) {
      el.addEventListener("input", render);
      el.addEventListener("change", render);
    });

    if (resetBtn) {
      resetBtn.addEventListener("click", function () {
        qInput.value = "";
        catSel.value = "";
        osSel.value = "";
        statusSel.value = "";
        levelSel.value = "";
        privSel.value = "";
        matSel.value = "";
        render();
      });
    }
  }

  document.addEventListener("DOMContentLoaded", initHardwareHub);
  if (typeof window !== "undefined") {
    window.addEventListener("load", initHardwareHub);
  }
})();
