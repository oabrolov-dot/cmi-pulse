/* Apache ECharts helpers with Dual-Mode CMI tokens */
window.getChartTheme = function () {
  const s = getComputedStyle(document.documentElement);
  const isLight = document.documentElement.getAttribute("data-theme") === "light";
  return {
    isLight,
    bgElevated: s.getPropertyValue("--bg-elevated").trim() || (isLight ? "#ECEAE4" : "#202227"),
    borderStrong: s.getPropertyValue("--border-strong").trim() || (isLight ? "rgba(23,23,23,0.18)" : "rgba(237,237,237,0.16)"),
    borderSubtle: s.getPropertyValue("--border-subtle").trim() || (isLight ? "rgba(23,23,23,0.08)" : "rgba(237,237,237,0.08)"),
    textPrimary: s.getPropertyValue("--text-primary").trim() || (isLight ? "#171717" : "#EDEDED"),
    textSecondary: s.getPropertyValue("--text-secondary").trim() || (isLight ? "#525252" : "#A1A1A6"),
    accent: s.getPropertyValue("--accent").trim() || (isLight ? "#0F766E" : "#2DD4BF"),
  };
};

window._cmiChartRenders = window._cmiChartRenders || [];
if (!window._cmiThemeHooked) {
  window._cmiThemeHooked = true;
  window.addEventListener("cmi:themechange", () => {
    window._cmiChartRenders.forEach((fn) => {
      try { fn(); } catch (_) {}
    });
  });
}

window.renderBarChart = function (domId, items, unit, colorHex) {
  const el = document.getElementById(domId);
  if (!el || !window.echarts) return;
  const draw = () => {
    const th = window.getChartTheme();
    const chart = echarts.getInstanceByDom(el) || echarts.init(el);
    const barColor = (colorHex === "#2DD4BF" && th.isLight) ? "#0F766E" : ((colorHex === "#A78BFA" && th.isLight) ? "#6D28D9" : (colorHex || th.accent));
    const top = items.filter((i) => i.status !== "withheld" && i.status !== "na").slice(0, 10).reverse();
    chart.setOption({
      backgroundColor: "transparent",
      tooltip: {
        trigger: "axis",
        backgroundColor: th.bgElevated,
        borderColor: th.borderStrong,
        textStyle: { color: th.textPrimary, fontFamily: "JetBrains Mono", fontSize: 12 },
      },
      grid: { left: 120, right: 24, top: 12, bottom: 28 },
      xAxis: {
        type: "value",
        axisLabel: { color: th.textSecondary, fontSize: 11, formatter: "{value}%" },
        splitLine: { lineStyle: { color: th.borderSubtle } },
      },
      yAxis: {
        type: "category",
        data: top.map((i) => i.country_name || i.country_iso3),
        axisLabel: { color: th.textPrimary, fontSize: 12, fontWeight: 500 },
        axisLine: { lineStyle: { color: th.borderSubtle } },
      },
      series: [{
        type: "bar",
        data: top.map((i) => i.share_pct || 0),
        itemStyle: { color: barColor, borderRadius: [0, 4, 4, 0] },
        barWidth: 16,
      }],
    }, true);
    return chart;
  };
  const ch = draw();
  window._cmiChartRenders.push(draw);
  window.addEventListener("resize", () => ch.resize());
  return ch;
};

window.renderPriceChart = function (domId, prices) {
  const el = document.getElementById(domId);
  if (!el || !window.echarts) return;
  const draw = () => {
    const th = window.getChartTheme();
    const chart = echarts.getInstanceByDom(el) || echarts.init(el);
    chart.setOption({
      backgroundColor: "transparent",
      tooltip: {
        trigger: "axis",
        backgroundColor: th.bgElevated,
        borderColor: th.borderStrong,
        textStyle: { color: th.textPrimary, fontFamily: "JetBrains Mono", fontSize: 12 },
      },
      grid: { left: 64, right: 20, top: 16, bottom: 28 },
      xAxis: {
        type: "value",
        min: "dataMin",
        max: "dataMax",
        minInterval: 1,
        axisLabel: { color: th.textSecondary, fontSize: 11, formatter: (v) => String(Math.round(v)) },
        axisLine: { lineStyle: { color: th.borderSubtle } },
      },
      yAxis: {
        type: "value",
        axisLabel: { color: th.textSecondary, fontSize: 11 },
        splitLine: { lineStyle: { color: th.borderSubtle } },
      },
      series: [{
        type: "line",
        smooth: false,
        showSymbol: true,
        symbolSize: 6,
        data: prices.map((p) => [parseInt(p.date.slice(0, 4), 10), p.value]),
        lineStyle: { color: th.accent, width: 2.5 },
        itemStyle: { color: th.accent },
        areaStyle: { color: th.isLight ? "rgba(15, 118, 110, 0.12)" : "rgba(45, 212, 191, 0.10)" },
      }],
    }, true);
    return chart;
  };
  const ch = draw();
  window._cmiChartRenders.push(draw);
  window.addEventListener("resize", () => ch.resize());
  return ch;
};

window.renderCountryTreemap = function (domId, stats, prefix) {
  const el = document.getElementById(domId);
  if (!el || !window.echarts) return;
  const th = window.getChartTheme();
  const chart = echarts.init(el);
  const catColors = {
    battery: "#0E7490",
    ree: "#6D28D9",
    base: "#C2410C",
    tech: "#A16207",
    pgm: "#475569",
    alloy: "#BE185D",
  };
  const byMin = {};
  (stats || []).forEach((s) => {
    if (s.share_pct == null || s.share_pct <= 0) return;
    const prev = byMin[s.mineral_id];
    if (!prev || s.share_pct > prev.value) {
      byMin[s.mineral_id] = {
        name: `${s.mineral_name} (${s.symbol})`,
        value: s.share_pct,
        slug: s.slug,
        stage: s.stage,
        itemStyle: { color: catColors[s.category] || th.accent, borderColor: th.bgElevated, borderWidth: 2 },
      };
    }
  });
  const data = Object.values(byMin);
  chart.setOption({
    backgroundColor: "transparent",
    tooltip: {
      backgroundColor: th.bgElevated,
      borderColor: th.borderStrong,
      textStyle: { color: th.textPrimary, fontFamily: "JetBrains Mono", fontSize: 12 },
      formatter: (p) => `${p.name}<br>World Share (${p.data.stage || ""}): <strong>${p.value}%</strong>`,
    },
    series: [{
      type: "treemap",
      roam: false,
      breadcrumb: { show: false },
      label: { show: true, color: "#FFFFFF", fontSize: 12, fontWeight: 600, overflow: "truncate", formatter: (p) => (p.value >= 1.5 ? `${p.name}\n${p.value}%` : "") },
      labelLayout: { hideOverlap: true },
      data: data.length ? data : [{ name: "No data", value: 1, itemStyle: { color: th.bgElevated } }],
    }],
  });
  chart.on("click", (p) => {
    if (p.data && p.data.slug) {
      window.location.href = `${prefix || ""}/mineral/${p.data.slug}`;
    }
  });
  window.addEventListener("resize", () => chart.resize());
  return chart;
};

window.renderHistoryChart = function (domId, history, mode = "share") {
  const el = document.getElementById(domId);
  if (!el || !window.echarts || !history || !history.length) return;
  const th = window.getChartTheme();
  const chart = echarts.getInstanceByDom(el) || echarts.init(el);
  const years = Array.from(new Set(history.map((h) => h.year))).sort((a, b) => a - b);
  const topCountries = Array.from(new Set(history.filter((h) => h.year === years[years.length - 1]).slice(0, 5).map((h) => h.country_name)));
  const palette = ["#2DD4BF", "#A78BFA", "#F5A524", "#22D3EE", "#F472B6"];
  const valField = mode === "tonnes" ? "value" : "share_pct";
  const series = topCountries.map((cname, idx) => ({
    name: cname,
    type: "line",
    smooth: false,
    showSymbol: true,
    symbolSize: 6,
    connectNulls: false,
    data: history.filter((h) => h.country_name === cname && h[valField] != null).map((h) => [h.year, h[valField]]),
    lineStyle: { width: 2.5, color: palette[idx % palette.length] },
    itemStyle: { color: palette[idx % palette.length] },
  }));
  chart.setOption({
    backgroundColor: "transparent",
    tooltip: { trigger: "axis", backgroundColor: th.bgElevated, borderColor: th.borderStrong, textStyle: { color: th.textPrimary, fontFamily: "JetBrains Mono", fontSize: 12 } },
    legend: { data: topCountries, textStyle: { color: th.textPrimary, fontSize: 11 }, top: 0 },
    grid: { left: mode === "tonnes" ? 72 : 48, right: 20, top: 36, bottom: 28 },
    xAxis: { type: "value", min: years[0], max: years[years.length - 1], minInterval: 1, axisLabel: { color: th.textSecondary, formatter: (v) => String(Math.round(v)) }, axisLine: { lineStyle: { color: th.borderSubtle } } },
    yAxis: {
      type: "value",
      axisLabel: {
        color: th.textSecondary,
        formatter: (v) => mode === "tonnes" ? (v >= 1000 ? `${Math.round(v / 1000)}k t` : `${v} t`) : `${v}%`,
      },
      splitLine: { lineStyle: { color: th.borderSubtle } },
    },
    series,
  }, true);
  window.addEventListener("resize", () => chart.resize());
  return chart;
};

window.renderCompareTreemaps = function (domA, domB, rows, nameA, nameB, stageFilter = "mining") {
  const catColors = {
    battery: "#22D3EE", ree: "#A78BFA", base: "#F97316",
    tech: "#FACC15", pgm: "#E5E7EB", alloy: "#F472B6",
  };
  function drawOne(domId, sideKey, fallbackColor) {
    const el = document.getElementById(domId);
    if (!el || !window.echarts) return;
    const th = window.getChartTheme();
    const chart = echarts.getInstanceByDom(el) || echarts.init(el);
    const col = (fallbackColor === "#2DD4BF" && th.isLight) ? "#0F766E" : ((fallbackColor === "#A78BFA" && th.isLight) ? "#6D28D9" : fallbackColor);
    const data = (rows || [])
      .filter((r) => r.stage === stageFilter && r[sideKey] && r[sideKey].share_pct > 0)
      .map((r) => ({
        name: `${r.mineral_name} (${r.mineral_symbol})`,
        value: r[sideKey].share_pct,
        itemStyle: { color: col, borderColor: th.bgElevated, borderWidth: 2 },
      }));
    chart.setOption({
      backgroundColor: "transparent",
      tooltip: {
        backgroundColor: th.bgElevated,
        borderColor: th.borderStrong,
        textStyle: { color: th.textPrimary, fontFamily: "JetBrains Mono", fontSize: 12 },
        formatter: (p) => `${p.name}: <strong>${p.value}%</strong>`,
      },
      series: [{
        type: "treemap",
        roam: false,
        breadcrumb: { show: false },
        label: { show: true, color: "#FFFFFF", fontWeight: 600, formatter: (p) => `${p.name}\n${p.value}%` },
        data: data.length ? data : [{ name: "No data", value: 1, itemStyle: { color: th.bgElevated } }],
      }],
    });
    window.addEventListener("resize", () => chart.resize());
  }
  drawOne(domA, "a", "#2DD4BF");
  drawOne(domB, "b", "#A78BFA");
};

window.renderButterflyChart = function (domId, rows, nameA, nameB, stageFilter = "mining") {
  const el = document.getElementById(domId);
  if (!el || !window.echarts) return;
  const th = window.getChartTheme();
  const chart = echarts.init(el);
  const stageRows = rows
    .filter((r) => r.stage === stageFilter)
    .sort((x, y) => Math.max(y.a.share_pct || 0, y.b.share_pct || 0) - Math.max(x.a.share_pct || 0, x.b.share_pct || 0))
    .slice(0, 12)
    .reverse();

  chart.setOption({
    backgroundColor: "transparent",
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      backgroundColor: th.bgElevated,
      borderColor: th.borderStrong,
      textStyle: { color: th.textPrimary, fontFamily: "JetBrains Mono", fontSize: 12 },
      formatter: (params) => {
        if (!params.length) return "";
        const title = params[0].axisValue;
        const lines = params.map((p) => `${p.marker} ${p.seriesName}: <strong>${p.value}%</strong>`);
        return `${title}<br>${lines.join("<br>")}`;
      },
    },
    legend: {
      data: [nameA, nameB],
      textStyle: { color: th.textPrimary, fontSize: 13 },
      top: 4,
    },
    grid: { left: 150, right: 48, top: 40, bottom: 28 },
    xAxis: {
      type: "value",
      min: 0,
      max: (v) => Math.min(100, Math.max(10, Math.ceil(v.max / 10) * 10)),
      splitNumber: 4,
      axisLabel: { color: th.textSecondary, formatter: "{value}%" },
      splitLine: { lineStyle: { color: th.borderSubtle } },
    },
    yAxis: {
      type: "category",
      data: stageRows.map((r) => `${r.mineral_name} (${r.mineral_symbol})`),
      axisLabel: { color: th.textPrimary, fontSize: 12 },
      axisLine: { lineStyle: { color: th.borderStrong } },
    },
    series: [
      {
        name: nameA,
        type: "bar",
        data: stageRows.map((r) => (r.a.share_pct != null ? r.a.share_pct : 0)),
        itemStyle: { color: "#2DD4BF", borderRadius: [0, 4, 4, 0] },
        barMaxWidth: 14,
        label: { show: false },
      },
      {
        name: nameB,
        type: "bar",
        data: stageRows.map((r) => (r.b.share_pct != null ? r.b.share_pct : 0)),
        itemStyle: { color: "#A78BFA", borderRadius: [0, 4, 4, 0] },
        barMaxWidth: 14,
        label: { show: true, position: "right", color: "#A78BFA", fontSize: 11, formatter: (p) => (p.value > 0 ? `${p.value}%` : "") },
      },
    ],
  });
  window.addEventListener("resize", () => chart.resize());
  return chart;
};

window.renderIEAScenariosChart = function (domId, scenarios) {
  const el = document.getElementById(domId);
  if (!el || !window.echarts || !scenarios) return;
  const keys = ["2024", "STEPS_2030", "APS_2030", "NZE_2030", "APS_2040"];
  const labels = ["2024 Base", "STEPS 2030", "APS 2030", "NZE 2030", "APS 2040"];
  const vals = keys.map((k) => scenarios[k] || 0);
  if (!vals.some((v) => v > 0)) return;
  const th = window.getChartTheme();
  const chart = echarts.getInstanceByDom(el) || echarts.init(el);
  const barColors = ["#64748B", "#22D3EE", "#2DD4BF", "#10B981", "#A78BFA"];
  chart.setOption({
    backgroundColor: "transparent",
    tooltip: { trigger: "axis", backgroundColor: th.bgElevated, borderColor: th.borderStrong, textStyle: { color: th.textPrimary, fontFamily: "JetBrains Mono", fontSize: 12 }, formatter: (p) => `${p[0].name}: <strong>${p[0].value}</strong> (2024 = 100)` },
    grid: { left: 50, right: 20, top: 24, bottom: 32 },
    xAxis: { type: "category", data: labels, axisLabel: { color: th.textPrimary, fontSize: 11 }, axisLine: { lineStyle: { color: th.borderSubtle } } },
    yAxis: { type: "value", axisLabel: { color: th.textSecondary, fontSize: 11 }, splitLine: { lineStyle: { color: th.borderSubtle } } },
    series: [{
      type: "bar",
      data: vals.map((v, idx) => ({ value: v, itemStyle: { color: barColors[idx % barColors.length], borderRadius: [4, 4, 0, 0] } })),
      barMaxWidth: 40,
      label: { show: true, position: "top", color: th.textPrimary, fontFamily: "JetBrains Mono", fontSize: 11, formatter: (p) => `${Math.round(p.value)}` },
    }],
  });
  window.addEventListener("resize", () => chart.resize());
  return chart;
};

window.renderEndUsesChart = function (domId, endUses) {
  const el = document.getElementById(domId);
  if (!el || !window.echarts || !endUses || !endUses.length) return;
  const valid = endUses.filter((u) => u.pct_2040 != null).slice().reverse();
  if (!valid.length) return;
  const th = window.getChartTheme();
  const chart = echarts.getInstanceByDom(el) || echarts.init(el);
  chart.setOption({
    backgroundColor: "transparent",
    tooltip: { trigger: "axis", backgroundColor: th.bgElevated, borderColor: th.borderStrong, textStyle: { color: th.textPrimary, fontFamily: "JetBrains Mono", fontSize: 12 }, formatter: (p) => `${p[0].name}: <strong>${p[0].value}%</strong>` },
    grid: { left: 150, right: 32, top: 12, bottom: 24 },
    xAxis: { type: "value", max: 100, axisLabel: { color: th.textSecondary, formatter: "{value}%" }, splitLine: { lineStyle: { color: th.borderSubtle } } },
    yAxis: { type: "category", data: valid.map((u) => u.tech), axisLabel: { color: th.textPrimary, fontSize: 11 }, axisLine: { lineStyle: { color: th.borderSubtle } } },
    series: [{
      type: "bar",
      data: valid.map((u) => u.pct_2040),
      itemStyle: { color: "#0E7490", borderRadius: [0, 4, 4, 0] },
      barWidth: 16,
    }],
  });
  window.addEventListener("resize", () => chart.resize());
  return chart;
};

window.renderTradeHeatmap = function (domId, matrix) {
  const el = document.getElementById(domId);
  if (!el || !window.echarts || !matrix || !matrix.exporters?.length || !matrix.importers?.length) return;
  const th = window.getChartTheme();
  const chart = echarts.getInstanceByDom(el) || echarts.init(el);
  const expNames = matrix.exporters.map((e) => e.name);
  const impNames = matrix.importers.map((i) => i.name);
  const maxVal = Math.max(matrix.max_val || 1, 1);
  chart.setOption({
    backgroundColor: "transparent",
    tooltip: {
      position: "top",
      backgroundColor: th.bgElevated,
      borderColor: th.borderStrong,
      textStyle: { color: th.textPrimary, fontFamily: "JetBrains Mono", fontSize: 12 },
      formatter: (p) => `${expNames[p.value[1]]} → ${impNames[p.value[0]]}: <strong>${window.formatCompactUsd ? window.formatCompactUsd(p.value[2]) : p.value[2]}</strong>`,
    },
    grid: { left: 115, right: 24, top: 12, bottom: 56 },
    xAxis: { type: "category", data: impNames, axisLabel: { color: th.textPrimary, fontSize: 11, rotate: 20 }, splitArea: { show: true } },
    yAxis: { type: "category", data: expNames, axisLabel: { color: th.textPrimary, fontSize: 11 }, splitArea: { show: true } },
    visualMap: {
      min: 0,
      max: maxVal,
      show: false,
      inRange: { color: th.isLight ? ["#F3F4F6", "#5EEAD4", "#0F766E"] : ["#131C26", "#0E7490", "#2DD4BF"] },
    },
    series: [{
      type: "heatmap",
      data: matrix.cells,
      label: {
        show: true,
        color: th.isLight ? "#111827" : "#EDEDED",
        fontSize: 10,
        fontFamily: "JetBrains Mono",
        formatter: (p) => {
          const v = p.value[2];
          if (!v || v <= 0) return "";
          if (v >= 1e9) return `$${(v / 1e9).toFixed(1)}B`;
          if (v >= 1e6) return `$${Math.round(v / 1e6)}M`;
          return `$${Math.round(v / 1e3)}K`;
        },
      },
      emphasis: { itemStyle: { shadowBlur: 8, shadowColor: "rgba(0,0,0,0.5)" } },
    }],
  });
  window.addEventListener("resize", () => chart.resize());
  return chart;
};

window.renderMultiCountryChart = function (domId, countries, rows, stageFilter = "mining") {
  const el = document.getElementById(domId);
  if (!el || !window.echarts || !countries || !countries.length) return;
  const th = window.getChartTheme();
  const chart = echarts.getInstanceByDom(el) || echarts.init(el);
  const palette = ["#2DD4BF", "#A78BFA", "#F5A524", "#22D3EE", "#F472B6"];
  const stageRows = (rows || [])
    .filter((r) => r.stage === stageFilter)
    .map((r) => {
      const mx = Math.max(...countries.map((c) => (r.values[c.iso3]?.share_pct || 0)));
      return { ...r, _mx: mx };
    })
    .filter((r) => r._mx > 0)
    .sort((a, b) => b._mx - a._mx)
    .slice(0, 10)
    .reverse();

  const series = countries.map((c, idx) => ({
    name: `${c.name} (${c.iso3})`,
    type: "bar",
    data: stageRows.map((r) => (r.values[c.iso3]?.share_pct != null ? r.values[c.iso3].share_pct : 0)),
    itemStyle: { color: palette[idx % palette.length], borderRadius: [0, 3, 3, 0] },
    barMaxWidth: 12,
  }));

  chart.setOption({
    backgroundColor: "transparent",
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, backgroundColor: th.bgElevated, borderColor: th.borderStrong, textStyle: { color: th.textPrimary, fontFamily: "JetBrains Mono", fontSize: 12 } },
    legend: { data: countries.map((c) => `${c.name} (${c.iso3})`), textStyle: { color: th.textPrimary, fontSize: 11 }, top: 0 },
    grid: { left: 130, right: 24, top: 36, bottom: 28 },
    xAxis: { type: "value", axisLabel: { color: th.textSecondary, formatter: "{value}%" }, splitLine: { lineStyle: { color: th.borderSubtle } } },
    yAxis: { type: "category", data: stageRows.map((r) => `${r.mineral_name} (${r.mineral_symbol})`), axisLabel: { color: th.textPrimary, fontSize: 11 }, axisLine: { lineStyle: { color: th.borderStrong } } },
    series,
  }, true);
  window.addEventListener("resize", () => chart.resize());
  return chart;
};
