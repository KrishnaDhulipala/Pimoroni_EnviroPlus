(() => {
  const COLORS = {
    temperature_c: "#3ecf8e",
    pressure_hpa: "#6aa8ff",
    humidity_pct: "#57c4e5",
    light_lux: "#f0a202",
    oxidised_kohm: "#ef8354",
    reduced_kohm: "#c44536",
    nh3_kohm: "#b8c480",
  };
  const TEMP_STORAGE_KEY = "enviro_temp_unit";
  const LAYOUT_STORAGE_KEY = "enviro_chart_layout";

  const metricConfigList = JSON.parse(
    document.getElementById("metric-config").textContent
  );
  const METRICS = metricConfigList.map((item) => item.key);
  const metricConfig = Object.fromEntries(
    metricConfigList.map((item) => [item.key, [item.label, item.unit, item.tip || ""]])
  );

  let windowMode = "60m";
  let layoutMode = "all";
  let tempUnit = "C";
  let lastVersion = -1;
  let latestReading = null;
  let lastHistory = null;
  let openMetric = METRICS[0];
  const charts = {};

  try {
    tempUnit = localStorage.getItem(TEMP_STORAGE_KEY) === "F" ? "F" : "C";
  } catch (_err) {
    tempUnit = "C";
  }
  try {
    const savedLayout = localStorage.getItem(LAYOUT_STORAGE_KEY);
    layoutMode = savedLayout === "accordion" ? "accordion" : "all";
  } catch (_err) {
    layoutMode = "all";
  }

  const clockEl = document.getElementById("clock");
  const statusEl = document.getElementById("status");
  const chartsRoot = document.getElementById("charts-root");

  function setStatus(message) {
    statusEl.textContent = message;
  }

  function cToF(celsius) {
    return (Number(celsius) * 9) / 5 + 32;
  }

  function displayTemp(celsius) {
    const value = Number(celsius);
    if (!Number.isFinite(value)) return null;
    return tempUnit === "F" ? cToF(value) : value;
  }

  function tempUnitLabel() {
    return tempUnit === "F" ? "°F" : "°C";
  }

  function metricLabel(metric) {
    const [label] = metricConfig[metric] || [metric, ""];
    return label;
  }

  function metricUnit(metric) {
    if (metric === "temperature_c") return tempUnitLabel();
    const [, unit] = metricConfig[metric] || ["", ""];
    return unit;
  }

  function seriesForMetric(payload, metric) {
    const values = (payload.series && payload.series[metric]) || [];
    if (metric === "temperature_c") {
      return values.map((value) => displayTemp(value));
    }
    return values.map((value) => Number(value));
  }

  function latestValueText(metric) {
    if (!latestReading || latestReading[metric] === undefined) return "--";
    if (metric === "temperature_c") {
      const shown = displayTemp(latestReading[metric]);
      return shown === null ? "--" : shown.toFixed(1);
    }
    const value = Number(latestReading[metric]);
    return Number.isFinite(value) ? value.toFixed(1) : "--";
  }

  function metricTip(metric) {
    const tip = (metricConfig[metric] || [])[2];
    return tip || metricLabel(metric);
  }

  function chartDefaults() {
    return {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: {
        mode: "index",
        intersect: false,
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          enabled: true,
          backgroundColor: "#0c1713",
          titleColor: "#e8f2ec",
          bodyColor: "#e8f2ec",
          borderColor: "rgba(232,242,236,0.18)",
          borderWidth: 1,
          displayColors: false,
          padding: 8,
          callbacks: {
            title: (items) => {
              if (!items.length) return "";
              return `Time ${items[0].label} UTC`;
            },
            label: (ctx) => {
              const metric = ctx.chart.canvas.dataset.metric;
              const unit = metricUnit(metric);
              const value = Number(ctx.parsed.y);
              if (!Number.isFinite(value)) return metricLabel(metric);
              return `${metricLabel(metric)}: ${value.toFixed(1)} ${unit}`;
            },
            afterBody: (items) => {
              if (!items.length) return [];
              const metric = items[0].chart.canvas.dataset.metric;
              return [metricTip(metric)];
            },
          },
        },
      },
      scales: {
        x: {
          ticks: { color: "#9bb5a8", maxRotation: 0, autoSkip: true, maxTicksLimit: 5 },
          grid: { color: "rgba(232,242,236,0.08)" },
        },
        y: {
          ticks: { color: "#9bb5a8", maxTicksLimit: 5 },
          grid: { color: "rgba(232,242,236,0.08)" },
        },
      },
    };
  }

  function buildPanels() {
    chartsRoot.innerHTML = "";
    METRICS.forEach((metric) => {
      const panel = document.createElement("article");
      panel.className = "metric-panel";
      panel.dataset.metric = metric;
      if (metric === openMetric) panel.classList.add("open");

      const header = document.createElement("button");
      header.type = "button";
      header.className = "metric-panel-header has-tip";
      header.dataset.tip =
        layoutMode === "accordion"
          ? `${metricTip(metric)} Click to expand.`
          : metricTip(metric);
      header.innerHTML = `
        <span class="metric-panel-title">${metricLabel(metric)}</span>
        <span class="metric-panel-meta" data-panel-meta>${latestValueText(metric)} ${metricUnit(metric)}</span>
      `;
      header.addEventListener("click", () => {
        if (layoutMode !== "accordion") return;
        openMetric = metric;
        applyLayout();
        requestAnimationFrame(() => {
          if (charts[metric]) charts[metric].resize();
        });
      });

      const body = document.createElement("div");
      body.className = "metric-panel-body";
      const canvas = document.createElement("canvas");
      canvas.dataset.metric = metric;
      body.appendChild(canvas);

      panel.appendChild(header);
      panel.appendChild(body);
      chartsRoot.appendChild(panel);

      charts[metric] = new Chart(canvas, {
        type: "line",
        data: {
          labels: [],
          datasets: [
            {
              data: [],
              borderColor: COLORS[metric] || "#3ecf8e",
              backgroundColor: "transparent",
              borderWidth: 2,
              pointRadius: 0,
              pointHoverRadius: 4,
              tension: 0.25,
            },
          ],
        },
        options: chartDefaults(),
      });
    });
  }

  function applyLayout() {
    chartsRoot.classList.toggle("layout-all", layoutMode === "all");
    chartsRoot.classList.toggle("layout-accordion", layoutMode === "accordion");
    document.querySelectorAll(".layout-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.layout === layoutMode);
    });
    document.querySelectorAll(".metric-panel").forEach((panel) => {
      const metric = panel.dataset.metric;
      panel.classList.toggle("open", layoutMode === "all" || metric === openMetric);
      const header = panel.querySelector(".metric-panel-header");
      if (header) {
        header.dataset.tip =
          layoutMode === "accordion"
            ? `${metricTip(metric)} Click to expand.`
            : metricTip(metric);
      }
    });
    Object.values(charts).forEach((chart) => chart.resize());
  }

  function updatePanelMeta() {
    document.querySelectorAll(".metric-panel").forEach((panel) => {
      const metric = panel.dataset.metric;
      const meta = panel.querySelector("[data-panel-meta]");
      if (meta) {
        meta.textContent = `${latestValueText(metric)} ${metricUnit(metric)}`;
      }
    });
  }

  function updateKpis(latest) {
    if (!latest) return;
    latestReading = latest;
    document.querySelectorAll(".kpi").forEach((card) => {
      const metric = card.dataset.metric;
      const raw = latest[metric];
      const span = card.querySelector(".kpi-value span");
      const unitEl = card.querySelector("[data-unit]");
      if (!span || raw === undefined || raw === null) return;

      if (metric === "temperature_c") {
        const shown = displayTemp(raw);
        if (shown === null) return;
        span.textContent = shown.toFixed(1);
        if (unitEl) unitEl.textContent = tempUnitLabel();
        return;
      }

      const value = Number(raw);
      if (!Number.isFinite(value)) return;
      span.textContent = value.toFixed(1);
    });
    updatePanelMeta();
  }

  function shortLabel(ts) {
    return String(ts).slice(11, 16);
  }

  function updateCharts(payload) {
    if (!payload || !Array.isArray(payload.timestamps)) return;
    lastHistory = payload;
    const labels = payload.timestamps.map(shortLabel);
    METRICS.forEach((metric) => {
      const chart = charts[metric];
      if (!chart) return;
      chart.data.labels = labels;
      chart.data.datasets[0].data = seriesForMetric(payload, metric);
      chart.update();
    });
    updatePanelMeta();
  }

  function persist(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch (_err) {
      // Ignore blocked storage.
    }
  }

  function applyTempUnit(unit) {
    tempUnit = unit === "F" ? "F" : "C";
    persist(TEMP_STORAGE_KEY, tempUnit);
    document.querySelectorAll(".temp-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tempUnit === tempUnit);
    });
    updateKpis(latestReading);
    updateCharts(lastHistory);
    if (lastHistory) {
      setStatus(
        `Window ${windowMode} · ${lastHistory.timestamps.length} points · v${lastVersion} · ${tempUnitLabel()} · ${layoutMode}`
      );
    }
  }

  function applyLayoutMode(mode) {
    layoutMode = mode === "accordion" ? "accordion" : "all";
    persist(LAYOUT_STORAGE_KEY, layoutMode);
    applyLayout();
    if (lastHistory) {
      setStatus(
        `Window ${windowMode} · ${lastHistory.timestamps.length} points · v${lastVersion} · ${tempUnitLabel()} · ${layoutMode}`
      );
    }
  }

  async function refresh(force) {
    try {
      const latestResp = await fetch("/api/latest");
      if (!latestResp.ok) throw new Error(`latest HTTP ${latestResp.status}`);
      const latestPayload = await latestResp.json();
      if (!force && latestPayload.version === lastVersion) return;
      lastVersion = latestPayload.version;
      updateKpis(latestPayload.latest);

      const histResp = await fetch(
        `/api/history?window=${encodeURIComponent(windowMode)}`
      );
      if (!histResp.ok) throw new Error(`history HTTP ${histResp.status}`);
      const histPayload = await histResp.json();
      if (!histPayload || !Array.isArray(histPayload.timestamps)) {
        throw new Error("history payload missing timestamps");
      }
      updateCharts(histPayload);
      updateKpis(histPayload.latest || latestPayload.latest);
      setStatus(
        `Window ${windowMode} · ${histPayload.timestamps.length} points · v${lastVersion} · ${tempUnitLabel()} · ${layoutMode}`
      );
    } catch (err) {
      setStatus(`Refresh error: ${err}`);
    }
  }

  if (typeof Chart === "undefined") {
    setStatus("Refresh error: Chart.js failed to load");
    return;
  }

  buildPanels();
  applyLayout();

  document.querySelectorAll(".temp-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tempUnit === tempUnit);
    btn.addEventListener("click", () => {
      const next = btn.dataset.tempUnit;
      if (next === "C" || next === "F") applyTempUnit(next);
    });
  });

  document.querySelectorAll(".window-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const next = btn.dataset.window;
      if (next !== "60m" && next !== "24h") return;
      windowMode = next;
      document.querySelectorAll(".window-btn").forEach((el) => {
        el.classList.toggle("active", el.dataset.window === windowMode);
      });
      refresh(true);
    });
  });

  document.querySelectorAll(".layout-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const next = btn.dataset.layout;
      if (next !== "all" && next !== "accordion") return;
      applyLayoutMode(next);
    });
  });

  function updateClock() {
    clockEl.textContent =
      new Date().toISOString().replace("T", " ").slice(0, 19) + " UTC";
  }

  updateClock();
  setInterval(updateClock, 1000);
  refresh(true);
  setInterval(() => refresh(false), 5000);
})();
