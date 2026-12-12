/* Main Map Dashboard: MapLibre GL + deck.gl ArcLayer + URL State + Layers + Tours + Scenarios */
(function () {
  const lang = window.KVM_LANG || "en";
  const prefix = window.KVM_PREFIX || "";
  const i18n = window.KVM_I18N || {};

  const params = new URLSearchParams(window.location.search);
  const state = {
    mode: params.get("mode_ui") || "explore",
    stage: params.get("stage") || "mining",
    mineral: params.get("mineral") || "li",
    lists: params.get("lists") ? params.get("lists").split(",").filter(Boolean) : [],
    listMode: params.get("mode") || "any",
    basemap: "dark",
    year: parseInt(params.get("year") || "2025", 10),
    tradeForm: "all",
    tradeFlow: "export",
    layers: new Set((params.get("layers") || "deposits").split(",").filter(Boolean)),
    tourId: null,
    tourStop: 0,
  };

  let map = null;
  let countriesGeo = null;
  let deckOverlay = null;
  let toursData = [];

  function humanizeUnit(u) {
    if (!u) return "";
    if (lang === "ru") {
      return u
        .replace("t REO/yr", "т РЗМ/год")
        .replace("t LCE/yr", "т LCE/год")
        .replace("t ore/yr", "т руды/год")
        .replace(/t ([A-Za-z0-9]+)\/yr/, "т $1/год")
        .replace("t/yr", "т/год");
    }
    if (lang === "uz") {
      return u
        .replace("t REO/yr", "t nodir yer/yil")
        .replace("t LCE/yr", "t LCE/yil")
        .replace("t ore/yr", "t ruda/yil")
        .replace(/t ([A-Za-z0-9]+)\/yr/, "t $1/yil")
        .replace("t/yr", "t/yil");
    }
    return u;
  }

  function humanizeStatus(st) {
    const mapSt = {
      en: { production: "Production", development: "Development", exploration: "Exploration", refinery: "Refinery", smelter: "Smelter" },
      ru: { production: "Добыча", development: "Разработка", exploration: "Разведка", refinery: "Завод переработки", smelter: "Металлургический завод" },
      uz: { production: "Qazib oliş", development: "Özlaşţiriş", exploration: "Qidiriş", refinery: "Qayta işlaş zavodi", smelter: "Eritiş zavodi" },
    };
    return (mapSt[lang] || mapSt.en)[st] || st;
  }

  function syncURL() {
    const p = new URLSearchParams();
    p.set("mode_ui", state.mode);
    p.set("mineral", state.mineral);
    p.set("stage", state.stage);
    p.set("year", String(state.year));
    p.set("layers", Array.from(state.layers).join(","));
    if (state.lists.length) {
      p.set("lists", state.lists.join(","));
      p.set("mode", state.listMode);
    }
    const newUrl = `${window.location.pathname}?${p.toString()}${window.location.hash}`;
    window.history.replaceState({}, "", newUrl);
  }

  function initMap() {
    const isLightInit = document.documentElement.getAttribute("data-theme") === "light";
    const darkStyle = {
      version: 8,
      glyphs: "https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf",
      sources: {
        esri: {
          type: "raster",
          tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
          tileSize: 256,
          attribution: "Esri World Imagery",
        },
      },
      layers: [
        { id: "bg-ocean", type: "background", paint: { "background-color": isLightInit ? "#EDEBE4" : "#0A0E14" } },
        { id: "bg-sat", type: "raster", source: "esri", layout: { visibility: "none" } },
      ],
    };

    const lat = parseFloat(params.get("lat")) || 18;
    const lon = parseFloat(params.get("lon")) || 15;
    const zoom = parseFloat(params.get("zoom")) || 1.35;

    map = new maplibregl.Map({
      container: "map",
      style: darkStyle,
      center: [lon, lat],
      zoom: zoom,
      minZoom: 1.0,
      maxZoom: 10,
      scrollZoom: false,
      renderWorldCopies: false,
    });

    map.addControl(new maplibregl.NavigationControl(), "bottom-right");
    map.on("mousemove", (e) => {
      const el = document.getElementById("cursorCoords");
      if (el) el.textContent = `${e.lngLat.lat.toFixed(2)}, ${e.lngLat.lng.toFixed(2)} · Z${map.getZoom().toFixed(1)}`;
    });

    const POLITICAL_DARK_EXPR = [
      "match",
      ["coalesce", ["get", "MAPCOLOR7"], 1],
      1, "#14202E",
      2, "#192638",
      3, "#13262E",
      4, "#1C2438",
      5, "#162A32",
      6, "#1E2534",
      "#152232",
    ];
    const POLITICAL_LIGHT_EXPR = [
      "match",
      ["coalesce", ["get", "MAPCOLOR7"], 1],
      1, "#DFE5EC",
      2, "#D6DFE9",
      3, "#DAE5E3",
      4, "#E2E0EC",
      5, "#D9E4E8",
      6, "#E4E2DC",
      "#DDE3EA",
    ];
    window._isLightTheme = () => document.documentElement.getAttribute("data-theme") === "light";
    window._getPoliticalExpr = () => (window._isLightTheme() ? POLITICAL_LIGHT_EXPR : POLITICAL_DARK_EXPR);

    map.on("load", async () => {
      try {
        const res = await fetch("/static/data/world_countries.geojson");
        countriesGeo = await res.json();
        map.addSource("countries-src", { type: "geojson", data: countriesGeo, generateId: true });
        map.addLayer({
          id: "countries-fill",
          type: "fill",
          source: "countries-src",
          paint: { "fill-color": window._getPoliticalExpr(), "fill-opacity": 0.95 },
        });
        map.addLayer({
          id: "countries-outline",
          type: "line",
          source: "countries-src",
          paint: { "line-color": window._isLightTheme() ? "#8B867A" : "#34465E", "line-width": 0.9 },
        });

        // Hover highlight & instant country tooltip (suppressed while click popup is open)
        let activeClickPopup = null;
        const hoverPopup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 12 });
        const labelProp = lang === "ru" ? "NAME_RU" : "NAME";
        map.on("mousemove", "countries-fill", (e) => {
          map.getCanvas().style.cursor = "pointer";
          if (activeClickPopup && activeClickPopup.isOpen()) return;
          const props = e.features[0].properties || {};
          const iso3 = props.ISO_A3 !== "-99" ? props.ISO_A3 : props.ADM0_A3;
          const cName = props[labelProp] || props.NAME || props.ADMIN || iso3;
          const st = (window._lastStatsMap || {})[iso3];
          const shareHtml = st
            ? (st.status === "withheld" ? "Withheld" : st.share_pct != null ? `${window.formatNum(st.share_pct)}%` : (i18n.na || "NA"))
            : (i18n.na || "NA");
          hoverPopup
            .setLngLat(e.lngLat)
            .setHTML(`<div style="font-size:12px;"><strong>${cName}</strong> <span class="mono" style="color:var(--accent)">${iso3 || ""}</span><br><span style="color:var(--text-secondary)">${i18n.share_label || "Share"}: ${shareHtml}</span></div>`)
            .addTo(map);
        });
        map.on("mouseleave", "countries-fill", () => {
          map.getCanvas().style.cursor = "";
          hoverPopup.remove();
        });

        // Country labels point source (works completely from local GeoJSON without API keys)
        const labelFeatures = (countriesGeo.features || [])
          .filter((f) => f.properties && f.properties.LABEL_X != null && f.properties.LABEL_Y != null)
          .map((f) => ({
            type: "Feature",
            geometry: { type: "Point", coordinates: [f.properties.LABEL_X, f.properties.LABEL_Y] },
            properties: {
              label: f.properties[labelProp] || f.properties.NAME || f.properties.ADMIN || "",
              rank: f.properties.LABELRANK || 4,
            },
          }));
        map.addSource("country-labels-src", {
          type: "geojson",
          data: { type: "FeatureCollection", features: labelFeatures },
        });
        map.addLayer({
          id: "country-labels",
          type: "symbol",
          source: "country-labels-src",
          layout: {
            "text-field": ["get", "label"],
            "text-font": ["Open Sans Regular", "Noto Sans Regular"],
            "text-size": ["interpolate", ["linear"], ["zoom"], 1, 10, 5, 13],
            "text-allow-overlap": false,
          },
          paint: {
            "text-color": window._isLightTheme() ? "#374151" : "#8B9BB0",
            "text-halo-color": window._isLightTheme() ? "#F6F5F2" : "#0A0E14",
            "text-halo-width": 1.2,
          },
        });

        map.on("click", "countries-fill", (e) => {
          hoverPopup.remove();
          const props = e.features[0].properties || {};
          const iso3 = props.ISO_A3 || props.ADM0_A3 || props.iso_a3;
          if (!iso3 || iso3 === "-99") return;
          const st = (window._lastStatsMap || {})[iso3];
          const valText = st
            ? (st.status === "withheld" ? `<span class="status-withheld">${i18n.withheld_label || "Withheld"}</span>` : (st.share_pct != null ? `${window.formatNum(st.share_pct, 1)}%` : `<span class="status-na">${i18n.na || "NA"}</span>`))
            : `<span class="status-na">${i18n.na || "NA"}</span>`;
          const cName = props[labelProp] || props.NAME || props.ADMIN || iso3;
          const mLabel = (window._mineralNamesMap || {})[state.mineral] || state.mineral.toUpperCase();
          const stageLabel = i18n[state.stage] || state.stage;
          const stYear = st ? st.year : state.year;
          activeClickPopup = new maplibregl.Popup()
            .setLngLat(e.lngLat)
            .setHTML(`
              <div class="label-mono" style="color:var(--text-secondary)"><span class="notranslate" translate="no">${iso3}</span> · ${mLabel} · ${stageLabel} ${stYear}</div>
              <div style="font-weight:600; font-size:15px; margin:4px 0;">${cName}</div>
              <div class="mono" style="margin:6px 0;">${i18n.share_label || "Share"}: ${valText}</div>
              <div style="display:flex; gap:8px; margin-top:8px;">
                <a class="btn" href="${prefix}/country/${iso3}">${i18n.profile_btn || "Profile"}</a>
                <a class="btn" href="${prefix}/compare?a=${iso3}&b=${iso3 === "CHN" ? "COD" : "CHN"}&mineral=${state.mineral}">${i18n.compare || "Compare"}</a>
              </div>
            `)
            .addTo(map);
        });
      } catch (err) {
        window.showToast("GeoJSON layer load error");
      }

      map.addSource("deposits-src", { type: "geojson", data: { type: "FeatureCollection", features: [] }, cluster: true, clusterRadius: 36 });
      map.addLayer({
        id: "deposits-clusters",
        type: "circle",
        source: "deposits-src",
        filter: ["has", "point_count"],
        paint: { "circle-color": "#2DD4BF", "circle-radius": 16, "circle-opacity": 0.85 },
      });
      map.addLayer({
        id: "deposits-points",
        type: "circle",
        source: "deposits-src",
        filter: ["!", ["has", "point_count"]],
        paint: { "circle-color": "#22D3EE", "circle-radius": 6, "circle-stroke-width": 1.5, "circle-stroke-color": "#0A0E14" },
      });

      map.addSource("facilities-src", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      map.addLayer({
        id: "facilities-points",
        type: "circle",
        source: "facilities-src",
        paint: { "circle-color": "#F5A524", "circle-radius": 6, "circle-stroke-width": 2, "circle-stroke-color": "#E6EDF5" },
      });

      map.on("click", "deposits-points", (e) => {
        const p = e.features[0].properties;
        map.easeTo({ center: e.lngLat, duration: 450 });
        const capStr = p.capacity ? `${window.formatNum(p.capacity, 0)} ${humanizeUnit(p.unit)}` : "—";
        new maplibregl.Popup()
          .setLngLat(e.lngLat)
          .setHTML(`
            <div class="label-mono" style="color:var(--accent)">${humanizeStatus(p.status)} · ${p.country_iso3}</div>
            <div style="font-weight:600; font-size:15px; margin:4px 0;">${p.name}</div>
            <div style="font-size:12px; color:var(--text-secondary);">${p.operator || ""} · ${capStr}</div>
            <div style="font-size:11px; color:var(--text-muted); margin-top:6px;">${i18n.source_label || "Source"}: ${p.source}</div>
            <a class="btn" style="margin-top:8px;" href="${prefix}/country/${p.country_iso3}">${i18n.profile_btn || "Profile"}</a>
          `)
          .addTo(map);
      });

      map.on("click", "facilities-points", (e) => {
        const p = e.features[0].properties;
        map.easeTo({ center: e.lngLat, duration: 450 });
        const capStr = p.capacity ? `${window.formatNum(p.capacity, 0)} ${humanizeUnit(p.unit)}` : "—";
        new maplibregl.Popup()
          .setLngLat(e.lngLat)
          .setHTML(`
            <div class="label-mono" style="color:var(--warning)">${humanizeStatus(p.type)} · ${p.country_iso3}</div>
            <div style="font-weight:600; font-size:15px; margin:4px 0;">${p.name}</div>
            <div style="font-size:12px; color:var(--text-secondary);">${i18n.capacity_label || "Capacity"}: ${capStr}</div>
            <div style="font-size:11px; color:var(--text-muted); margin-top:6px;">${i18n.source_label || "Source"}: ${p.source}</div>
          `)
          .addTo(map);
      });

      if (window.deck && window.deck.MapboxOverlay) {
        deckOverlay = new deck.MapboxOverlay({ layers: [] });
        map.addControl(deckOverlay);
      }

      refreshData();
    });
  }

  async function refreshMineralsList() {
    const url = `/api/minerals?lang=${lang}&lists=${encodeURIComponent(state.lists.join(","))}&mode=${state.listMode}&stage=${state.stage}`;
    const res = await fetch(url);
    const data = await res.json();
    const box = document.getElementById("mineralList");
    if (!box) return;
    window._mineralNamesMap = {};
    window._mineralSlugsMap = {};
    data.minerals.forEach((m) => {
      window._mineralNamesMap[m.id] = m.name;
      window._mineralSlugsMap[m.id] = m.slug;
    });
    const q = (document.getElementById("mineralFilterInput")?.value || "").toLowerCase();
    const filtered = data.minerals.filter((m) =>
      !q || m.name.toLowerCase().includes(q) || m.symbol.toLowerCase().includes(q)
    );
    const renderRow = (m) => {
      // Human-friendly list badges (no cryptic abbreviations)
      const listNames = [];
      const seenIss = new Set();
      (m.badges || []).forEach((b) => {
        if (seenIss.has(b.issuer)) return;
        seenIss.add(b.issuer);
        if (b.issuer === "us") listNames.push(i18n.lists_us || "US");
        else if (b.issuer === "eu") listNames.push(i18n.lists_eu || "EU");
        else if (b.issuer === "ca") listNames.push(i18n.lists_ca || "CA");
      });
      const badgeStr = listNames.join(" · ");
      const topStageTag = (m.top_country && m.top_country.stage && m.top_country.stage !== state.stage)
        ? ` · ${i18n[m.top_country.stage] || m.top_country.stage}`
        : "";
      const topStr = m.top_country
        ? `${m.top_country.name} · ${window.formatNum(m.top_country.share_pct, 1)}%${topStageTag}`
        : (i18n.na || "NA");
      return `
      <div class="mineral-row ${m.id === state.mineral ? "active" : ""}" data-mineral="${m.id}">
        <div class="mineral-row-left">
          <span class="sym-badge cat-${m.category} notranslate" translate="no" aria-label="${m.name}">${m.symbol}</span>
          <div style="min-width:0;">
            <div style="font-size:13px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${m.name}</div>
            <div style="font-size:11px; color:var(--text-muted);">${badgeStr}</div>
          </div>
        </div>
        <span class="mono" style="font-size:11px; color:var(--text-secondary);">
          ${topStr}
        </span>
      </div>
    `;
    };
    const popular = filtered.filter((m) => m.is_popular);
    const others = filtered.filter((m) => !m.is_popular);
    let html = "";
    if (popular.length) {
      html += `<div class="label-mono" style="padding:8px 12px 4px; color:var(--accent); background:var(--bg-elevated);">${i18n.group_popular || "Popular"} (${popular.length})</div>`;
      html += popular.map(renderRow).join("");
    }
    if (others.length) {
      html += `<div class="label-mono" style="padding:10px 12px 4px; color:var(--text-muted); background:var(--bg-elevated); border-top:1px solid var(--border-subtle);">${i18n.group_other || "Other"} (${others.length})</div>`;
      html += others.map(renderRow).join("");
    }
    box.innerHTML = html;

    box.querySelectorAll(".mineral-row").forEach((el) => {
      el.addEventListener("click", () => {
        state.mineral = el.dataset.mineral;
        syncURL();
        refreshMineralsList();
        refreshData();
      });
    });
  }

  async function refreshData() {
    // Show/hide Trade Controls (Export/Import & Ore/Concentrate/Chemical/Metal)
    const trCtrl = document.getElementById("tradeControlsBox");
    if (trCtrl) trCtrl.style.display = state.stage === "trade" ? "block" : "none";

    // Update Choropleth stats, Legend, and TOP-5 Summary Card immediately
    const stRes = await fetch(`/api/stats?mineral=${encodeURIComponent(state.mineral)}&stage=${state.stage}&year=${state.year}&lang=${lang}`);
    const stData = await stRes.json();
    const byIso = {};
    (stData.items || []).forEach((it) => { byIso[it.country_iso3] = it; });
    window._lastStatsMap = byIso;

    const legendMeta = document.getElementById("legendMeta");
    const legAn = document.getElementById("legendAnalyzeWrap");
    const legEx = document.getElementById("legendExploreWrap");
    const isAn = state.mode === "analyze";
    if (legAn) legAn.style.display = isAn ? "block" : "none";
    if (legEx) legEx.style.display = isAn ? "none" : "flex";
    if (legendMeta) {
      const mLabel = (window._mineralNamesMap || {})[state.mineral] || state.mineral.toUpperCase();
      const stageLabel = i18n[state.stage] || state.stage;
      legendMeta.textContent = isAn
        ? `${stageLabel} · ${mLabel} · ${stData.year} (%)`
        : `${i18n.explore || "Explore"} · ${mLabel}`;
    }

    const sumBody = document.getElementById("mineralSummaryBody");
    if (sumBody) {
      const mName = (window._mineralNamesMap || {})[state.mineral] || state.mineral.toUpperCase();
      const mSlug = (window._mineralSlugsMap || {})[state.mineral] || state.mineral;
      if (state.stage === "trade") {
        const trRes2 = await fetch(`/api/trade?mineral=${encodeURIComponent(state.mineral)}&lang=${lang}&stage_form=${state.tradeForm}&flow=${state.tradeFlow}`);
        const trData2 = await trRes2.json();
        const flows = (trData2.flows || []).slice(0, 5);
        if (!flows.length) {
          sumBody.innerHTML = `<div><strong>${mName}</strong> — ${i18n.na || "No data"}</div>`;
        } else {
          const fmtUsd = (v) => v >= 1e9 ? `$${window.formatNum(v / 1e9, 2)}B` : `$${window.formatNum(v / 1e6, 0)}M`;
          sumBody.innerHTML = `
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
              <strong style="color:var(--text-primary);">${mName} · ${i18n.trade || "Trade"}</strong>
              <a href="${prefix}/mineral/${mSlug}" style="font-size:11px;">${i18n.profile_btn || "Profile"} →</a>
            </div>
            <div style="font-size:11px; color:var(--accent); margin-bottom:6px;">${i18n.trade_legend_hint || "From → To"}</div>
            ${flows.map((f) => `
              <div style="display:flex; justify-content:space-between; padding:3px 0; border-bottom:1px solid rgba(36,48,66,0.4);">
                <span><strong style="color:var(--accent)">${f.reporter_name}</strong> → <span style="color:#A78BFA">${f.partner_name}</span></span>
                <span class="mono">${fmtUsd(f.value_usd || 0)}</span>
              </div>
            `).join("")}
            <div style="font-size:10px; color:var(--text-muted); margin-top:6px;">${i18n.source_label || "Source"}: ${flows[0]?.source || "UN Comtrade / BACI"} · ${trData2.year || state.year}</div>
          `;
        }
      } else {
        const top5 = (stData.items || []).slice(0, 5);
        if (!top5.length) {
          sumBody.innerHTML = `<div><strong>${mName}</strong> — ${i18n.na || "No data"}</div>`;
        } else {
          sumBody.innerHTML = `
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
              <strong style="color:var(--text-primary);">${mName}</strong>
              <a href="${prefix}/mineral/${mSlug}" style="font-size:11px;">${i18n.profile_btn || "Profile"} →</a>
            </div>
            ${top5.map((it) => `
              <div style="display:flex; justify-content:space-between; padding:2px 0;">
                <span>${it.country_name}</span>
                <span class="mono">${it.status === "withheld" ? "Withheld" : (it.status === "na" ? (i18n.na || "NA") : `${window.formatNum(it.share_pct || 0, 1)}%`)}</span>
              </div>
            `).join("")}
            <div style="font-size:10px; color:var(--text-muted); margin-top:6px;">${i18n.source_label || "Source"}: ${stData.source} · ${stData.year}</div>
          `;
        }
      }
    }

    if (!map || !map.isStyleLoaded()) return;

    // 1. Points (Deposits & Facilities)
    const ptsRes = await fetch(`/api/map-points?mineral=${encodeURIComponent(state.mineral)}`);
    const pts = await ptsRes.json();

    const depGeo = {
      type: "FeatureCollection",
      features: state.layers.has("deposits")
        ? pts.deposits.map((d) => ({
            type: "Feature",
            geometry: { type: "Point", coordinates: [d.lon, d.lat] },
            properties: d,
          }))
        : [],
    };
    map.getSource("deposits-src")?.setData(depGeo);

    const facGeo = {
      type: "FeatureCollection",
      features: state.layers.has("facilities")
        ? pts.facilities.map((f) => ({
            type: "Feature",
            geometry: { type: "Point", coordinates: [f.lon, f.lat] },
            properties: f,
          }))
        : [],
    };
    map.getSource("facilities-src")?.setData(facGeo);

    const isLight = window._isLightTheme ? window._isLightTheme() : false;
    const choroActive = state.mode === "analyze";
    if (map.getLayer("countries-fill")) {
      if (choroActive) {
        const expr = ["match", ["coalesce", ["get", "ISO_A3"], ["get", "ADM0_A3"], ""]];
        let matchPairs = 0;
        Object.entries(byIso).forEach(([iso, item]) => {
          if (item.status === "withheld") {
            expr.push(iso, isLight ? "#9CA3AF" : "#5A6B80");
            matchPairs++;
          } else if (item.share_pct !== null && item.share_pct !== undefined) {
            const p = item.share_pct;
            const col = isLight
              ? (p >= 50 ? "#0F766E" : p >= 30 ? "#0D9488" : p >= 15 ? "#14B8A6" : p >= 5 ? "#2DD4BF" : p >= 1 ? "#5EEAD4" : "#99F6E4")
              : (p >= 50 ? "#2DD4BF" : p >= 30 ? "#24B0AC" : p >= 15 ? "#1E8A93" : p >= 5 ? "#186674" : p >= 1 ? "#134656" : "#0F2A3A");
            expr.push(iso, col);
            matchPairs++;
          }
        });
        if (matchPairs > 0) {
          expr.push(isLight ? "#E2DED3" : "#0A0E14");
          map.setPaintProperty("countries-fill", "fill-color", expr);
          map.setPaintProperty("countries-fill", "fill-opacity", 0.85);
        } else {
          // No data for this mineral/stage -> reset map cleanly instead of keeping previous mineral!
          map.setPaintProperty("countries-fill", "fill-color", window._getPoliticalExpr());
          map.setPaintProperty("countries-fill", "fill-opacity", 0.95);
        }
      } else {
        map.setPaintProperty("countries-fill", "fill-color", window._getPoliticalExpr());
        map.setPaintProperty("countries-fill", "fill-opacity", 0.95);
      }
    }

    // 3. Trade Arcs + Endpoint Markers via deck.gl
    if (deckOverlay) {
      if (state.layers.has("trade") || (state.mode === "analyze" && state.stage === "trade")) {
        const trRes = await fetch(`/api/trade?mineral=${encodeURIComponent(state.mineral)}&lang=${lang}&stage_form=${state.tradeForm}&flow=${state.tradeFlow}`);
        const trData = await trRes.json();
        const flows = trData.flows || [];
        const arcLayer = new deck.ArcLayer({
          id: "trade-arcs",
          data: flows,
          pickable: true,
          getSourcePosition: (d) => d.source_coords,
          getTargetPosition: (d) => d.target_coords,
          getSourceColor: [45, 212, 191, 240],
          getTargetColor: [167, 139, 250, 240],
          getWidth: (d) => Math.max(4, Math.min(12, Math.log10((d.value_usd || 1e6) / 1e6) * 3.5)),
        });
        const pointsData = [];
        flows.forEach((f) => {
          pointsData.push({ coords: f.source_coords, color: [45, 212, 191, 255], label: `${f.reporter_name} (Export)` });
          pointsData.push({ coords: f.target_coords, color: [167, 139, 250, 255], label: `${f.partner_name} (Import)` });
        });
        const ptLayer = new deck.ScatterplotLayer({
          id: "trade-endpoints",
          data: pointsData,
          getPosition: (d) => d.coords,
          getFillColor: (d) => d.color,
          getRadius: 160000,
          radiusMinPixels: 5,
          radiusMaxPixels: 10,
        });
        deckOverlay.setProps({ layers: [arcLayer, ptLayer] });
      } else {
        deckOverlay.setProps({ layers: [] });
      }
    }
  }

  // UI Event Bindings
  function bindUI() {
    // Mode dock (EXPLORE / ANALYZE)
    document.querySelectorAll("[data-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.mode = btn.dataset.mode;
        document.querySelectorAll("[data-mode]").forEach((b) => b.classList.toggle("active", b === btn));
        document.getElementById("mapDim")?.classList.toggle("active", state.mode === "analyze");
        if (state.mode === "analyze") {
          document.getElementById("layersSidebar")?.classList.remove("collapsed");
        } else {
          document.getElementById("layersSidebar")?.classList.add("collapsed");
        }
        refreshData();
      });
    });

    // Stage switcher (Reserves / Mining / Processing / Trade) — BUG-16: independent of Explore/Analyze mode
    document.querySelectorAll("[data-stage]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.stage === state.stage);
      btn.addEventListener("click", () => {
        state.stage = btn.dataset.stage;
        document.querySelectorAll("[data-stage]").forEach((b) => b.classList.toggle("active", b === btn));
        if (state.stage === "trade") {
          state.layers.add("trade");
        } else {
          state.layers.delete("trade");
        }
        document.querySelectorAll("[data-layer]").forEach((c) => { c.checked = state.layers.has(c.dataset.layer); });
        syncURL();
        refreshMineralsList();
        refreshData();
      });
    });

    // Year slider & Year dropdown (2015-2025)
    const ySlider = document.getElementById("yearSlider");
    const ySelect = document.getElementById("yearSelect");
    function setMapYear(yr, triggerRefresh) {
      state.year = parseInt(yr, 10);
      if (ySlider) ySlider.value = state.year;
      if (ySelect) ySelect.value = String(state.year);
      if (triggerRefresh) {
        state.mode = "analyze";
        document.querySelectorAll("[data-mode]").forEach((b) => b.classList.toggle("active", b.dataset.mode === "analyze"));
        syncURL();
        refreshData();
      }
    }
    if (ySlider) {
      ySlider.value = state.year;
      ySlider.addEventListener("input", () => setMapYear(ySlider.value, false));
      ySlider.addEventListener("change", () => setMapYear(ySlider.value, true));
    }
    if (ySelect) {
      ySelect.value = String(state.year);
      ySelect.addEventListener("change", () => setMapYear(ySelect.value, true));
    }
    document.querySelectorAll("[data-map-flow]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("[data-map-flow]").forEach((b) => b.classList.toggle("active", b === btn));
        state.tradeFlow = btn.dataset.mapFlow;
        refreshData();
      });
    });
    document.querySelectorAll("[data-map-form]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("[data-map-form]").forEach((b) => b.classList.toggle("active", b === btn));
        state.tradeForm = btn.dataset.mapForm;
        refreshData();
      });
    });

    // Critical list chips
    document.querySelectorAll("[data-list-issuer]").forEach((btn) => {
      const iss = btn.dataset.listIssuer;
      btn.classList.toggle("active", state.lists.includes(iss));
      btn.addEventListener("click", () => {
        if (state.lists.includes(iss)) {
          state.lists = state.lists.filter((x) => x !== iss);
        } else {
          state.lists.push(iss);
        }
        btn.classList.toggle("active", state.lists.includes(iss));
        syncURL();
        refreshMineralsList();
      });
    });

    const listModeBtn = document.getElementById("listModeToggle");
    if (listModeBtn) {
      listModeBtn.addEventListener("click", () => {
        state.listMode = state.listMode === "any" ? "all" : "any";
        listModeBtn.textContent = state.listMode === "any" ? i18n.mode_any : i18n.mode_all;
        syncURL();
        refreshMineralsList();
      });
    }

    document.getElementById("mineralFilterInput")?.addEventListener("input", refreshMineralsList);

    // Region flyTo quick buttons (EU, Central Asia, North America, South America, Asia)
    const REGION_VIEWS = {
      "EU": { center: [12, 50], zoom: 3.6 },
      "Central Asia": { center: [66, 43], zoom: 4.1 },
      "North America": { center: [-98, 42], zoom: 3.0 },
      "South America": { center: [-62, -18], zoom: 3.1 },
      "Asia": { center: [102, 34], zoom: 3.1 },
    };
    document.querySelectorAll("[data-fly-region]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("[data-fly-region]").forEach((b) => b.classList.toggle("active", b === btn));
        const view = REGION_VIEWS[btn.dataset.flyRegion];
        if (view && map) map.flyTo({ center: view.center, zoom: view.zoom, duration: 1500 });
      });
    });

    // Layer checkboxes
    document.querySelectorAll("[data-layer]").forEach((chk) => {
      chk.checked = state.layers.has(chk.dataset.layer);
      chk.addEventListener("change", () => {
        if (chk.checked) state.layers.add(chk.dataset.layer);
        else state.layers.delete(chk.dataset.layer);
        syncURL();
        refreshData();
      });
    });

    // Basemap switch
    document.querySelectorAll("input[name='basemap']").forEach((rad) => {
      rad.addEventListener("change", () => {
        if (!map) return;
        const isSat = rad.value === "sat";
        map.setLayoutProperty("bg-sat", "visibility", isSat ? "visible" : "none");
        if (map.getLayer("countries-fill")) {
          map.setPaintProperty("countries-fill", "fill-opacity", isSat ? 0.25 : 1.0);
        }
      });
    });

    // Reset all (layers, mineral, stage, filters, camera)
    document.getElementById("resetLayersBtn")?.addEventListener("click", () => {
      state.mode = "explore";
      state.stage = "mining";
      state.mineral = "li";
      state.lists = [];
      state.layers = new Set(["deposits", "mining"]);
      document.querySelectorAll("[data-mode]").forEach((b) => b.classList.toggle("active", b.dataset.mode === "explore"));
      document.querySelectorAll("[data-stage]").forEach((b) => b.classList.toggle("active", b.dataset.stage === "mining"));
      document.querySelectorAll("[data-list-issuer]").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll("[data-layer]").forEach((c) => { c.checked = state.layers.has(c.dataset.layer); });
      document.getElementById("mapDim")?.classList.remove("active");
      if (map) map.flyTo({ center: [28, 25], zoom: 1.75, duration: 1000 });
      syncURL();
      refreshMineralsList();
      refreshData();
    });

    // Share link
    document.getElementById("shareBtn")?.addEventListener("click", async () => {
      await navigator.clipboard?.writeText(window.location.href);
      window.showToast(i18n.link_copied || "Link copied");
    });

    // Export active layer .xlsx
    document.getElementById("exportMapXlsxBtn")?.addEventListener("click", () => {
      const url = `/api/export.xlsx?page=map&lang=${lang}&mineral=${state.mineral}&stage=${state.stage}&lists=${state.lists.join(",")}&mode=${state.listMode}`;
      window.location.href = url;
    });

    // Sidebar collapse & reopen (persisted in localStorage — UX-02)
    const sidebarEl = document.getElementById("layersSidebar");
    const savedCol = localStorage.getItem("cmi_layers_collapsed");
    if (sidebarEl && (savedCol === "1" || (savedCol === null && state.mode === "explore"))) {
      sidebarEl.classList.add("collapsed");
    }
    document.getElementById("collapseSidebarBtn")?.addEventListener("click", () => {
      sidebarEl?.classList.add("collapsed");
      localStorage.setItem("cmi_layers_collapsed", "1");
    });
    document.getElementById("openLayersBtn")?.addEventListener("click", () => {
      sidebarEl?.classList.remove("collapsed");
      localStorage.setItem("cmi_layers_collapsed", "0");
    });

    // Keyboard support for Tours (UX-08: Left / Right / Esc)
    document.addEventListener("keydown", (e) => {
      const tp = document.getElementById("tourPanel");
      if (!tp || !tp.classList.contains("open")) return;
      if (e.key === "ArrowRight") moveTour(1);
      else if (e.key === "ArrowLeft") moveTour(-1);
      else if (e.key === "Escape") { tp.classList.remove("open"); state.tourId = null; }
    });

    // Scenarios & Tours & Pulse
    loadScenariosAndTours();
    loadPulse();
  }

  async function loadScenariosAndTours() {
    const [scRes, trRes] = await Promise.all([
      fetch(`/api/scenarios?lang=${lang}`),
      fetch(`/api/tours?lang=${lang}`),
    ]);
    const scData = await scRes.json();
    const trData = await trRes.json();
    toursData = trData.tours || [];

    const scGrid = document.getElementById("scenarioGrid");
    if (scGrid) {
      scGrid.innerHTML = (scData.scenarios || []).map((sc) => `
        <button class="scenario-card" data-sc="${sc.id}" type="button">
          <div style="font-size:12px; font-weight:600; color:var(--text-primary);">${sc.title}</div>
          <div style="font-size:11px; color:var(--text-secondary); margin-top:2px;">${sc.description}</div>
        </button>
      `).join("");
      scGrid.querySelectorAll(".scenario-card").forEach((btn) => {
        btn.addEventListener("click", () => {
          const sc = scData.scenarios.find((x) => x.id === btn.dataset.sc);
          if (!sc) return;
          state.mineral = sc.mineral_id;
          state.stage = sc.stage;
          state.layers = new Set(sc.layers);
          document.querySelectorAll("[data-layer]").forEach((c) => { c.checked = state.layers.has(c.dataset.layer); });
          document.querySelectorAll("[data-stage]").forEach((b) => b.classList.toggle("active", b.dataset.stage === state.stage));
          if (map) map.flyTo({ center: [sc.bbox[0], sc.bbox[1]], zoom: sc.bbox[2], duration: 2000 });
          syncURL();
          refreshMineralsList();
          refreshData();
        });
      });
    }

    const tourChips = document.getElementById("tourSelectorChips");
    if (tourChips) {
      tourChips.innerHTML = toursData.map((t, i) => `<button class="chip" data-tour-idx="${i}" type="button">${t.title}</button>`).join("");
      tourChips.querySelectorAll("[data-tour-idx]").forEach((b) => {
        b.addEventListener("click", () => startTour(parseInt(b.dataset.tourIdx, 10)));
      });
    }

    document.getElementById("openToursBtn")?.addEventListener("click", () => startTour(0));
    document.getElementById("tourPrevBtn")?.addEventListener("click", () => moveTour(-1));
    document.getElementById("tourNextBtn")?.addEventListener("click", () => moveTour(1));
    document.getElementById("tourCloseBtn")?.addEventListener("click", () => {
      document.getElementById("tourPanel")?.classList.remove("open");
    });

    // Make tour panel draggable by header
    const tourPanel = document.getElementById("tourPanel");
    const tourHead = document.getElementById("tourHead");
    if (tourPanel && tourHead) {
      let dragging = false, ox = 0, oy = 0;
      tourHead.addEventListener("mousedown", (e) => {
        dragging = true;
        ox = e.clientX - tourPanel.offsetLeft;
        oy = e.clientY - tourPanel.offsetTop;
      });
      document.addEventListener("mousemove", (e) => {
        if (!dragging) return;
        tourPanel.style.left = `${e.clientX - ox}px`;
        tourPanel.style.top = `${e.clientY - oy}px`;
        tourPanel.style.bottom = "auto";
      });
      document.addEventListener("mouseup", () => { dragging = false; });
    }
  }

  function startTour(idx) {
    if (!toursData.length) return;
    state.tourId = toursData[idx].id;
    state.tourStop = 0;
    document.querySelectorAll("#tourSelectorChips .chip").forEach((b, i) => b.classList.toggle("active", i === idx));
    document.getElementById("tourPanel")?.classList.add("open");
    renderTourStop();
  }

  function moveTour(delta) {
    const tour = toursData.find((t) => t.id === state.tourId);
    if (!tour) return;
    state.tourStop = (state.tourStop + delta + tour.stops.length) % tour.stops.length;
    renderTourStop();
  }

  function renderTourStop() {
    const tour = toursData.find((t) => t.id === state.tourId);
    if (!tour) return;
    const stop = tour.stops[state.tourStop];
    document.getElementById("tourTitle").textContent = tour.title;
    const stepTpl = i18n.stop_of || "Stop {n} of {total}";
    document.getElementById("tourStep").textContent = stepTpl.replace("{n}", state.tourStop + 1).replace("{total}", tour.stops.length);
    document.getElementById("tourText").textContent = stop.text;
    state.mineral = stop.mineral;
    state.stage = stop.stage;
    state.layers = new Set(stop.layers);
    document.querySelectorAll("[data-stage]").forEach((b) => b.classList.toggle("active", b.dataset.stage === state.stage));
    document.querySelectorAll("[data-layer]").forEach((c) => { c.checked = state.layers.has(c.dataset.layer); });
    if (map) {
      map.flyTo({ center: [stop.lon, stop.lat], zoom: stop.zoom, bearing: stop.bearing || 0, pitch: stop.pitch || 0, duration: 2200 });
    }
    refreshMineralsList();
    refreshData();
  }

  async function loadPulse() {
    const modal = document.getElementById("pulseModal");
    const openBtn = document.getElementById("openPulseBtn");
    const closeBtn = document.getElementById("closePulseBtn");
    if (openBtn && modal) {
      openBtn.addEventListener("click", async () => {
        modal.classList.add("open");
        const res = await fetch(`/api/pulse?lang=${lang}`);
        const data = await res.json();
        document.getElementById("pulseBody").innerHTML = (data.items || []).map((it) => {
          const srcHtml = (it.source || "").startsWith("http")
            ? `<a href="${it.source}" target="_blank" rel="noopener">${it.source}</a>`
            : it.source;
          return `
          <div style="padding:12px 0; border-bottom:1px solid var(--border-subtle);">
            <div class="label-mono" style="color:var(--accent)">${it.kind_label || it.kind} · ${it.published_at} · ${srcHtml}</div>
            <div style="font-weight:600; margin:4px 0;">${it.title}</div>
            <div style="font-size:13px; color:var(--text-secondary);">${it.summary}</div>
          </div>
        `;
        }).join("");
      });
    }
    closeBtn?.addEventListener("click", () => modal.classList.remove("open"));
  }

  document.addEventListener("DOMContentLoaded", () => {
    bindUI();
    refreshMineralsList();
    initMap();
    window.addEventListener("cmi:themechange", () => {
      if (!map || !map.isStyleLoaded()) return;
      const isLight = window._isLightTheme();
      map.setPaintProperty("bg-ocean", "background-color", isLight ? "#EDEBE4" : "#0A0E14");
      if (map.getLayer("countries-outline")) {
        map.setPaintProperty("countries-outline", "line-color", isLight ? "#8B867A" : "#34465E");
      }
      if (map.getLayer("country-labels")) {
        map.setPaintProperty("country-labels", "text-color", isLight ? "#374151" : "#8B9BB0");
        map.setPaintProperty("country-labels", "text-halo-color", isLight ? "#F6F5F2" : "#0A0E14");
      }
      refreshData();
    });
  });
})();
