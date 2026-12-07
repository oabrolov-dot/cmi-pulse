/* Shared UI logic: Hybrid Search (Ctrl+K), Number Formatting, Toast, Share */
(function () {
  const lang = window.KVM_LANG || "en";
  const prefix = window.KVM_PREFIX || "";
  const i18n = window.KVM_I18N || {};

  // Locale-aware number formatter via Intl.NumberFormat (consistent precision & separator)
  window.formatNum = function (val, decimals = 1) {
    if (val === null || val === undefined || isNaN(val)) return "—";
    const num = Number(val);
    if (lang === "en") {
      return new Intl.NumberFormat("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }).format(num);
    }
    const formatted = new Intl.NumberFormat("ru-RU", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }).format(num);
    return formatted;
  };

  window.showToast = function (msg) {
    const el = document.getElementById("toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(window._toastTimer);
    window._toastTimer = setTimeout(() => el.classList.remove("show"), 4000);
  };

  // Hybrid Search Modal (Ctrl+K)
  const modal = document.getElementById("searchModal");
  const openBtn = document.getElementById("openSearchBtn");
  const closeBtn = document.getElementById("closeSearchBtn");
  const input = document.getElementById("searchInput");
  const resultsBox = document.getElementById("searchResults");
  let debounceTimer = null;
  let activeIdx = -1;

  function saveRecent(q) {
    if (!q) return;
    let recent = JSON.parse(localStorage.getItem("kvm_recent_searches") || "[]");
    recent = [q, ...recent.filter((x) => x !== q)].slice(0, 5);
    localStorage.setItem("kvm_recent_searches", JSON.stringify(recent));
  }

  function renderRecent() {
    const recent = JSON.parse(localStorage.getItem("kvm_recent_searches") || "[]");
    if (!recent.length) {
      resultsBox.innerHTML = `<div style="padding:16px 0; color:var(--text-secondary); font-size:13px;">${i18n.search_placeholder || ""}</div>`;
      return;
    }
    resultsBox.innerHTML = `<div class="label-mono" style="margin:8px 0; color:var(--text-muted);">RECENT</div>` +
      recent.map((r) => `<div class="mineral-row" data-recent="${r}"><span>${r}</span></div>`).join("");
    resultsBox.querySelectorAll("[data-recent]").forEach((el) => {
      el.addEventListener("click", () => {
        input.value = el.dataset.recent;
        runSearch(input.value);
      });
    });
  }

  function openSearch() {
    if (!modal) return;
    modal.classList.add("open");
    input.value = "";
    activeIdx = -1;
    renderRecent();
    setTimeout(() => input.focus(), 30);
  }

  function closeSearch() {
    if (modal) modal.classList.remove("open");
  }

  async function runSearch(q) {
    const params = new URLSearchParams(window.location.search);
    const lists = params.get("lists") || "";
    const mode = params.get("mode") || "any";
    const resp = await fetch(`/api/search?q=${encodeURIComponent(q)}&lang=${lang}&lists=${encodeURIComponent(lists)}&mode=${mode}`);
    const data = await resp.json();
    activeIdx = -1;

    if (!data.results || data.results.length === 0) {
      const pops = (data.popular_countries || [])
        .map((c) => `<a class="chip" href="${c.url}">${c.name}</a>`)
        .join(" ");
      resultsBox.innerHTML = `
        <div style="padding:16px 0; color:var(--text-secondary);">${i18n.no_results || "Nothing found"}</div>
        <div class="label-mono" style="margin-bottom:8px; color:var(--text-muted);">${i18n.popular_countries || "Popular countries"}</div>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">${pops}</div>
      `;
      return;
    }

    resultsBox.innerHTML = data.results.map((item, idx) => `
      <a class="mineral-row search-res-item" data-idx="${idx}" href="${item.url}" style="height:auto; padding:10px 12px; color:var(--text-primary);">
        <div>
          <div style="font-weight:500;">${item.title}</div>
          <div style="font-size:12px; color:var(--text-secondary);">${item.subtitle || ""}</div>
        </div>
        <span class="chip">${item.action_label || item.type}</span>
      </a>
    `).join("");

    resultsBox.querySelectorAll(".search-res-item").forEach((el) => {
      el.addEventListener("click", () => saveRecent(q));
    });
  }

  if (openBtn) openBtn.addEventListener("click", openSearch);
  if (closeBtn) closeBtn.addEventListener("click", closeSearch);
  if (modal) {
    modal.addEventListener("click", (e) => { if (e.target === modal) closeSearch(); });
  }
  if (input) {
    input.addEventListener("input", () => {
      clearTimeout(debounceTimer);
      const q = input.value.trim();
      if (!q) { renderRecent(); return; }
      debounceTimer = setTimeout(() => runSearch(q), 120);
    });
    input.addEventListener("keydown", (e) => {
      const items = resultsBox.querySelectorAll(".search-res-item");
      if (e.key === "ArrowDown") {
        e.preventDefault();
        activeIdx = Math.min(activeIdx + 1, items.length - 1);
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        activeIdx = Math.max(activeIdx - 1, 0);
      } else if (e.key === "Enter" && activeIdx >= 0 && items[activeIdx]) {
        e.preventDefault();
        saveRecent(input.value.trim());
        window.location.href = items[activeIdx].getAttribute("href");
        return;
      }
      items.forEach((el, i) => el.classList.toggle("active", i === activeIdx));
    });
  }

  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      openSearch();
    } else if (e.key === "Escape") {
      closeSearch();
    }
  });

  // Scroll-reveal observer for .card and .reveal-section blocks
  document.addEventListener("DOMContentLoaded", () => {
    const sections = document.querySelectorAll(".page-container .card, .page-container .kpi-grid, .reveal-section");
    if (!sections.length) return;
    if (!("IntersectionObserver" in window)) {
      sections.forEach((s) => s.classList.add("visible"));
      return;
    }
    const io = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("visible");
          io.unobserve(entry.target);
        }
      });
    }, { threshold: 0.08 });
    sections.forEach((s, idx) => {
      s.classList.add("reveal-section");
      if (idx < 2) s.classList.add("visible");
      else io.observe(s);
    });
  });
})();
