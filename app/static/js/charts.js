/* Apache ECharts helpers with KVM Pulse tokens */
window.renderBarChart = function (domId, items, unit, colorHex) {
  const el = document.getElementById(domId);
  if (!el || !window.echarts) return;
  const chart = echarts.init(el);
  const top = items.filter((i) => i.status !== "withheld" && i.status !== "na").slice(0, 10).reverse();
  chart.setOption({
    backgroundColor: "transparent",
    tooltip: {
      trigger: "axis",
      backgroundColor: "#1A2332",
      borderColor: "#34465E",
      textStyle: { color: "#E6EDF5", fontFamily: "JetBrains Mono", fontSize: 12 },
    },
    grid: { left: 100, right: 24, top: 12, bottom: 28 },
    xAxis: {
      type: "value",
      axisLabel: { color: "#8B9BB0", fontSize: 11, formatter: "{value}%" },
      splitLine: { lineStyle: { color: "#243042" } },
    },
    yAxis: {
      type: "category",
      data: top.map((i) => i.country_name || i.country_iso3),
      axisLabel: { color: "#E6EDF5", fontSize: 12 },
      axisLine: { lineStyle: { color: "#243042" } },
    },
    series: [{
      type: "bar",
      data: top.map((i) => i.share_pct || 0),
      itemStyle: { color: colorHex || "#2DD4BF", borderRadius: [0, 4, 4, 0] },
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
