/* Apache ECharts helpers with Dual-Mode CMI tokens */
window.getChartTheme = function () {
  const s = getComputedStyle(document.documentElement);
  return {
    bgElevated: s.getPropertyValue("--bg-elevated").trim() || "#202227",
    borderStrong: s.getPropertyValue("--border-strong").trim() || "rgba(237,237,237,0.16)",
    borderSubtle: s.getPropertyValue("--border-subtle").trim() || "rgba(237,237,237,0.08)",
    textPrimary: s.getPropertyValue("--text-primary").trim() || "#EDEDED",
    textSecondary: s.getPropertyValue("--text-secondary").trim() || "#A1A1A6",
    accent: s.getPropertyValue("--accent").trim() || "#2DD4BF",
  };
};

window.renderBarChart = function (domId, items, unit, colorHex) {
  const el = document.getElementById(domId);
  if (!el || !window.echarts) return;
  const th = window.getChartTheme();
  const chart = echarts.init(el);
  const top = items.filter((i) => i.status !== "withheld" && i.status !== "na").slice(0, 10).reverse();
  chart.setOption({
    backgroundColor: "transparent",
    tooltip: {
      trigger: "axis",
      backgroundColor: th.bgElevated,
      borderColor: th.borderStrong,
      textStyle: { color: th.textPrimary, fontFamily: "JetBrains Mono", fontSize: 12 },
    },
    grid: { left: 100, right: 24, top: 12, bottom: 28 },
    xAxis: {
      type: "value",
      axisLabel: { color: th.textSecondary, fontSize: 11, formatter: "{value}%" },
      splitLine: { lineStyle: { color: th.borderSubtle } },
    },
    yAxis: {
      type: "category",
      data: top.map((i) => i.country_name || i.country_iso3),
      axisLabel: { color: th.textPrimary, fontSize: 12 },
      axisLine: { lineStyle: { color: th.borderSubtle } },
    },
    series: [{
      type: "bar",
      data: top.map((i) => i.share_pct || 0),
      itemStyle: { color: colorHex || th.accent, borderRadius: [0, 4, 4, 0] },
      barWidth: 16,
    }],
  });
  window.addEventListener("resize", () => chart.resize());
  return chart;
};

window.renderPriceChart = function (domId, prices) {
  const el = document.getElementById(domId);
  if (!el || !window.echarts) return;
  const chart = echarts.init(el);
  chart.setOption({
    backgroundColor: "transparent",
    tooltip: {
      trigger: "axis",
      backgroundColor: "#1A2332",
      borderColor: "#34465E",
      textStyle: { color: "#E6EDF5", fontFamily: "JetBrains Mono", fontSize: 12 },
    },
    grid: { left: 64, right: 20, top: 16, bottom: 28 },
    xAxis: {
      type: "category",
      data: prices.map((p) => p.date.slice(0, 4)),
      axisLabel: { color: "#8B9BB0", fontSize: 11 },
      axisLine: { lineStyle: { color: "#243042" } },
    },
    yAxis: {
      type: "value",
      axisLabel: { color: "#8B9BB0", fontSize: 11 },
      splitLine: { lineStyle: { color: "#243042" } },
    },
    series: [{
      type: "line",
      smooth: true,
      data: prices.map((p) => p.value),
      lineStyle: { color: "#2DD4BF", width: 2.5 },
      itemStyle: { color: "#2DD4BF" },
      areaStyle: { color: "rgba(45, 212, 191, 0.12)" },
    }],
  });
  window.addEventListener("resize", () => chart.resize());
  return chart;
};

window.renderCountryTreemap = function (domId, stats, prefix) {
  const el = document.getElementById(domId);
  if (!el || !window.echarts) return;
  const chart = echarts.init(el);
  const catColors = {
    battery: "#22D3EE",
    ree: "#A78BFA",
    base: "#F97316",
    tech: "#FACC15",
    pgm: "#E5E7EB",
    alloy: "#F472B6",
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
        itemStyle: { color: catColors[s.category] || "#2DD4BF", borderColor: "#0A0E14", borderWidth: 2 },
      };
    }
  });
  const data = Object.values(byMin);
  chart.setOption({
    backgroundColor: "transparent",
    tooltip: {
      backgroundColor: "#1A2332",
      borderColor: "#34465E",
      textStyle: { color: "#E6EDF5", fontFamily: "JetBrains Mono", fontSize: 12 },
      formatter: (p) => `${p.name}<br>World Share (${p.data.stage || ""}): <strong>${p.value}%</strong>`,
    },
    series: [{
      type: "treemap",
      roam: false,
      breadcrumb: { show: false },
      label: { show: true, color: "#0A0E14", fontWeight: 600, formatter: (p) => `${p.name}\n${p.value}%` },
      data: data.length ? data : [{ name: "No data", value: 1, itemStyle: { color: "#1A2332" } }],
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

window.renderHistoryChart = function (domId, history) {
  const el = document.getElementById(domId);
  if (!el || !window.echarts || !history || !history.length) return;
  const chart = echarts.init(el);
  const years = Array.from(new Set(history.map((h) => h.year))).sort();
  const topCountries = Array.from(new Set(history.filter((h) => h.year === years[years.length - 1]).slice(0, 5).map((h) => h.country_name)));
  const palette = ["#2DD4BF", "#A78BFA", "#F5A524", "#22D3EE", "#F472B6"];
  const series = topCountries.map((cname, idx) => ({
    name: cname,
    type: "line",
    smooth: true,
    data: years.map((y) => {
      const found = history.find((h) => h.year === y && h.country_name === cname);
      return found ? found.share_pct : null;
    }),
    lineStyle: { width: 2.5, color: palette[idx % palette.length] },
    itemStyle: { color: palette[idx % palette.length] },
  }));
  chart.setOption({
    backgroundColor: "transparent",
    tooltip: { trigger: "axis", backgroundColor: "#1A2332", borderColor: "#34465E", textStyle: { color: "#E6EDF5", fontFamily: "JetBrains Mono", fontSize: 12 } },
    legend: { data: topCountries, textStyle: { color: "#E6EDF5", fontSize: 11 }, top: 0 },
    grid: { left: 48, right: 20, top: 36, bottom: 28 },
    xAxis: { type: "category", data: years, axisLabel: { color: "#8B9BB0" }, axisLine: { lineStyle: { color: "#243042" } } },
    yAxis: { type: "value", axisLabel: { color: "#8B9BB0", formatter: "{value}%" }, splitLine: { lineStyle: { color: "#243042" } } },
    series,
  });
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
    const chart = echarts.init(el);
    const data = (rows || [])
      .filter((r) => r.stage === stageFilter && r[sideKey] && r[sideKey].share_pct > 0)
      .map((r) => ({
        name: `${r.mineral_name} (${r.mineral_symbol})`,
        value: r[sideKey].share_pct,
        itemStyle: { color: fallbackColor, borderColor: "#0A0E14", borderWidth: 2 },
      }));
    chart.setOption({
      backgroundColor: "transparent",
      tooltip: {
        backgroundColor: "#1A2332",
        borderColor: "#34465E",
        textStyle: { color: "#E6EDF5", fontFamily: "JetBrains Mono", fontSize: 12 },
        formatter: (p) => `${p.name}: <strong>${p.value}%</strong>`,
      },
      series: [{
        type: "treemap",
        roam: false,
        breadcrumb: { show: false },
        label: { show: true, color: "#0A0E14", fontWeight: 600, formatter: (p) => `${p.name}\n${p.value}%` },
        data: data.length ? data : [{ name: "No data", value: 1, itemStyle: { color: "#1A2332" } }],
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
      backgroundColor: "#1A2332",
      borderColor: "#34465E",
      textStyle: { color: "#E6EDF5", fontFamily: "JetBrains Mono", fontSize: 12 },
      formatter: (params) => {
        if (!params.length) return "";
        const title = params[0].axisValue;
        const lines = params.map((p) => `${p.marker} ${p.seriesName}: <strong>${p.value}%</strong>`);
        return `${title}<br>${lines.join("<br>")}`;
      },
    },
    legend: {
      data: [nameA, nameB],
      textStyle: { color: "#E6EDF5", fontSize: 13 },
      top: 4,
    },
    grid: { left: 150, right: 48, top: 40, bottom: 28 },
    xAxis: {
      type: "value",
      min: 0,
      max: (v) => Math.min(100, Math.max(10, Math.ceil(v.max / 10) * 10)),
      axisLabel: { color: "#8B9BB0", formatter: "{value}%" },
      splitLine: { lineStyle: { color: "#243042" } },
    },
    yAxis: {
      type: "category",
      data: stageRows.map((r) => `${r.mineral_name} (${r.mineral_symbol})`),
      axisLabel: { color: "#E6EDF5", fontSize: 12 },
      axisLine: { lineStyle: { color: "#34465E" } },
    },
    series: [
      {
        name: nameA,
        type: "bar",
        data: stageRows.map((r) => (r.a.share_pct != null ? r.a.share_pct : 0)),
        itemStyle: { color: "#2DD4BF", borderRadius: [0, 4, 4, 0] },
        barMaxWidth: 14,
        label: { show: true, position: "right", color: "#2DD4BF", fontSize: 11, formatter: (p) => (p.value > 0 ? `${p.value}%` : "") },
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
