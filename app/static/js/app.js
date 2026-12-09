/* Shared UI logic: Hybrid Search (Ctrl+K), Number Formatting, Toast, Share */
(function () {
  const lang = window.KVM_LANG || "en";
  const prefix = window.KVM_PREFIX || "";
  const i18n = window.KVM_I18N || {};

  // Locale-aware number formatter via Intl.NumberFormat (I18N-05)
  window.formatNum = function (val, decimals = 1) {
    if (val === null || val === undefined || isNaN(val)) return "—";
    const num = Number(val);
    const dec = Number.isInteger(num) ? 0 : decimals;
    const loc = lang === "en" ? "en-US" : "ru-RU";
    return new Intl.NumberFormat(loc, { minimumFractionDigits: dec, maximumFractionDigits: dec }).format(num);
  };

  window.formatCompactUsd = function (val) {
    if (val === null || val === undefined || isNaN(val)) return "—";
    const num = Number(val);
    if (num >= 1e9) {
      const v = window.formatNum(num / 1e9, 1);
      return lang === "en" ? `$${v}B` : (lang === "uz" ? `${v} mlrd USD` : `${v} млрд USD`);
    }
    if (num >= 1e6) {
      const v = window.formatNum(num / 1e6, 1);
      return lang === "en" ? `$${v}M` : (lang === "uz" ? `${v} mln USD` : `${v} млн USD`);
    }
    return `${window.formatNum(num, 0)} USD`;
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

  let lastFocusedEl = null;

  function openSearch() {
    if (!modal) return;
    lastFocusedEl = document.activeElement;
    modal.classList.add("open");
    input.value = "";
    activeIdx = -1;
    renderRecent();
    input.focus();
    requestAnimationFrame(() => input.focus());
  }

  function closeSearch() {
    if (modal) modal.classList.remove("open");
    if (lastFocusedEl && typeof lastFocusedEl.focus === "function") {
      lastFocusedEl.focus();
      lastFocusedEl = null;
    }
  }

  function closeAllModals() {
    closeSearch();
    document.querySelectorAll(".modal-backdrop.open").forEach((m) => m.classList.remove("open"));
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
      closeAllModals();
    }
  });

  // Backdrop click closes any open modal (BUG-12)
  document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) backdrop.classList.remove("open");
    });
  });

  // Report Error Modal (FEAT-10)
  const reportModal = document.getElementById("reportErrorModal");
  document.getElementById("openReportErrorBtn")?.addEventListener("click", () => {
    if (reportModal) reportModal.classList.add("open");
  });
  document.getElementById("closeReportErrorBtn")?.addEventListener("click", () => {
    if (reportModal) reportModal.classList.remove("open");
  });
  document.getElementById("reportErrorForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const desc = document.getElementById("reportDesc")?.value?.trim() || "";
    if (desc.length < 5) return;
    const resp = await fetch("/api/report-error", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        page_url: window.location.href,
        description: desc,
        source_url: document.getElementById("reportSourceUrl")?.value?.trim() || "",
        reporter_email: document.getElementById("reportEmail")?.value?.trim() || "",
      }),
    });
    if (resp.ok) {
      reportModal?.classList.remove("open");
      document.getElementById("reportErrorForm")?.reset();
      window.showToast(lang === "ru" ? "Спасибо! Сообщение отправлено" : (lang === "uz" ? "Rahmat! Xabar yuborildi" : "Thank you! Report submitted"));
    }
  });

  // Dual Mode Theme Switcher (Dark / Light)
  const themeBtn = document.getElementById("themeToggleBtn");
  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") || "dark";
      const next = current === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem("cmi_theme", next);
      window.dispatchEvent(new CustomEvent("cmi:themechange", { detail: { theme: next } }));
    });
  }

  // Lenis Smooth Scroll + GSAP ScrollTrigger Integration (per lenis & gsap skills)
  document.addEventListener("DOMContentLoaded", () => {
    let lenis = null;
    if (window.Lenis) {
      lenis = new Lenis({
        autoRaf: !window.gsap,
        anchors: { offset: -64 },
        respectReducedMotion: true,
      });
      window._kvmLenis = lenis;
    }

    if (window.gsap && window.ScrollTrigger) {
      gsap.registerPlugin(ScrollTrigger);
      if (lenis) {
        lenis.on("scroll", ScrollTrigger.update);
        gsap.ticker.add((time) => lenis.raf(time * 1000));
        gsap.ticker.lagSmoothing(0);
      }

      const mm = gsap.matchMedia();
      mm.add("(prefers-reduced-motion: no-preference)", () => {
        // Guarded GSAP targets (BUG-17: 0 console warnings on subpages)
        const heroEls = document.querySelectorAll(".editorial-hero-copy, .hero-stats-grid, .dock-wrap, .mineral-panel, .legend-box");
        if (heroEls.length) {
          gsap.from(heroEls, {
            y: 12,
            opacity: 0,
            duration: 0.45,
            stagger: 0.06,
            ease: "power2.out",
            clearProps: "transform,opacity",
          });
        }

        // Animate cards & sections on scroll with ScrollTrigger
        document.querySelectorAll(".page-container .card").forEach((card) => {
          gsap.from(card, {
            y: 22,
            opacity: 0,
            duration: 0.5,
            ease: "power2.out",
            clearProps: "transform,opacity",
            scrollTrigger: {
              trigger: card,
              start: "top 88%",
              once: true,
            },
          });
        });

        // Stagger KPI cards inside grids
        document.querySelectorAll(".page-container .kpi-grid").forEach((grid) => {
          const cards = grid.querySelectorAll(".kpi-card");
          if (!cards.length) return;
          gsap.from(cards, {
            y: 16,
            opacity: 0,
            duration: 0.4,
            stagger: 0.05,
            ease: "power2.out",
            clearProps: "transform,opacity",
            scrollTrigger: {
              trigger: grid,
              start: "top 90%",
              once: true,
            },
          });
        });
      });
    }
  });
})();
