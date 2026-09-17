(() => {
  const LOCAL_COLORS = {
    temperature_c: "#3ecf8e",
    pressure_hpa: "#6aa8ff",
    humidity_pct: "#57c4e5",
    light_lux: "#f0a202",
    oxidised_kohm: "#ef8354",
    reduced_kohm: "#c44536",
    nh3_kohm: "#b8c480",
  };
  const INDOOR_COLORS = {
    temperature: "#3ecf8e",
    humidity: "#57c4e5",
    pressure: "#6aa8ff",
    gas_resistance: "#ef8354",
    aqi: "#b8c480",
    luminance: "#f0a202",
    color_temperature: "#c792ea",
    voltage: "#82aaff",
  };
  const TEMP_STORAGE_KEY = "enviro_temp_unit";
  const LAYOUT_STORAGE_KEY = "enviro_chart_layout";
  const DEVICE_STORAGE_KEY = "enviro_selected_device";
  const WINDOW_STORAGE_KEY = "enviro_chart_window";
  const WINDOWS = new Set(["60m", "24h", "daily", "weekly"]);

  const localMetricConfig = JSON.parse(
    document.getElementById("metric-config-local").textContent
  );
  const indoorMetricConfig = JSON.parse(
    document.getElementById("metric-config-indoor").textContent
  );

  let windowMode = "60m";
  let layoutMode = "all";
  let tempUnit = "C";
  let selectedDevice = "local";
  let devices = [];
  let activeMetrics = [];
  let lastVersion = -1;
  let latestReading = null;
  let lastHistory = null;
  let openMetric = null;
  let rangeStart = utcToday();
  let rangeEnd = utcToday();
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
  try {
    selectedDevice = localStorage.getItem(DEVICE_STORAGE_KEY) || "local";
  } catch (_err) {
    selectedDevice = "local";
  }
  try {
    const savedWindow = localStorage.getItem(WINDOW_STORAGE_KEY);
    if (WINDOWS.has(savedWindow)) windowMode = savedWindow;
  } catch (_err) {
    windowMode = "60m";
  }

  const clockEl = document.getElementById("clock");
  const statusEl = document.getElementById("status");
  const chartsRoot = document.getElementById("charts-root");
  const kpisEl = document.getElementById("kpis");
  const deviceSelect = document.getElementById("device-select");
  const headerTitle = document.getElementById("header-title");
  const locationLabel = document.getElementById("location-label");
  const rangeControls = document.getElementById("range-controls");
  const rangeStartInput = document.getElementById("range-start");
  const rangeEndInput = document.getElementById("range-end");
  const rangeEndWrap = document.getElementById("range-end-wrap");
  const rangeStartLabel = document.getElementById("range-start-label");

  function utcToday() {
    return new Date().toISOString().slice(0, 10);
  }

  function addUtcDays(isoDay, days) {
    const dt = new Date(`${isoDay}T00:00:00Z`);
    dt.setUTCDate(dt.getUTCDate() + days);
    return dt.toISOString().slice(0, 10);
  }

  function setStatus(message) {
    statusEl.textContent = message;
  }

  function persist(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch (_err) {
      // Ignore blocked storage.
    }
  }

  function cToF(celsius) {
    return (Number(celsius) * 9) / 5 + 32;
  }

  function isTempMetric(metric) {
    return metric === "temperature_c" || metric === "temperature";
  }

  function displayTemp(celsius) {
    const value = Number(celsius);
    if (!Number.isFinite(value)) return null;
    return tempUnit === "F" ? cToF(value) : value;
  }

  function tempUnitLabel() {
    return tempUnit === "F" ? "°F" : "°C";
  }

  function metricMeta(metric) {
    return activeMetrics.find((item) => item.key === metric) || null;
  }

  function metricLabel(metric) {
    const meta = metricMeta(metric);
    return meta ? meta.label : metric;
  }

  function metricUnit(metric) {
    if (isTempMetric(metric)) return tempUnitLabel();
    const meta = metricMeta(metric);
    return meta ? meta.unit : "";
  }

  function metricTip(metric) {
    const meta = metricMeta(metric);
    return meta && meta.tip ? meta.tip : metricLabel(metric);
  }

  function metricColor(metric) {
    const meta = metricMeta(metric);
    if (meta && meta.color) return meta.color;
    return (
      LOCAL_COLORS[metric] ||
      INDOOR_COLORS[metric] ||
      "#3ecf8e"
    );
  }

  function seriesForMetric(payload, metric) {
    const values = (payload.series && payload.series[metric]) || [];
    if (isTempMetric(metric)) {
      return values.map((value) => (value === null ? null : displayTemp(value)));
    }
    return values.map((value) => (value === null ? null : Number(value)));
  }

  function latestValueText(metric) {
    if (!latestReading || latestReading[metric] === undefined || latestReading[metric] === null) {
      return "--";
    }
    if (isTempMetric(metric)) {
      const shown = displayTemp(latestReading[metric]);
      return shown === null ? "--" : shown.toFixed(1);
    }
    const value = Number(latestReading[metric]);
    return Number.isFinite(value) ? value.toFixed(1) : "--";
  }

  function currentDevice() {
    return devices.find((item) => item.id === selectedDevice) || null;
  }

  function syncHeader() {
    const device = currentDevice();
    if (!device) {
      headerTitle.textContent = "Enviro";
      locationLabel.textContent = "—";
      return;
    }
    if (device.kind === "local") {
      headerTitle.textContent = device.device_id || device.label;
      locationLabel.textContent = device.location || "—";
    } else {
      headerTitle.textContent = device.nickname || device.label;
      locationLabel.textContent = `${device.model || "indoor"} · ${device.uid || ""}`;
    }
  }

  function preferredIndoorDevice(nickname) {
    const candidates = devices.filter(
      (device) =>
        device.kind === "indoor" &&
        device.uid &&
        device.uid !== "unknown" &&
        (!nickname || device.nickname === nickname)
    );
    return candidates[0] || null;
  }

  function resolveSelectedDevice() {
    if (devices.some((device) => device.id === selectedDevice)) {
      // Migrate legacy "unknown" selection to the real board when available.
      if (selectedDevice === "indoor:unknown") {
        const unknown = devices.find((device) => device.id === "indoor:unknown");
        const better =
          preferredIndoorDevice(unknown && unknown.nickname) || preferredIndoorDevice();
        if (better) {
          selectedDevice = better.id;
          persist(DEVICE_STORAGE_KEY, selectedDevice);
        }
      }
      return;
    }
    const indoor = preferredIndoorDevice() || devices.find((d) => d.kind === "indoor");
    selectedDevice = indoor ? indoor.id : devices[0] ? devices[0].id : "local";
    persist(DEVICE_STORAGE_KEY, selectedDevice);
  }

  function populateDeviceSelect() {
    deviceSelect.innerHTML = "";
    devices.forEach((device) => {
      const option = document.createElement("option");
      option.value = device.id;
      option.textContent = device.label;
      deviceSelect.appendChild(option);
    });
    resolveSelectedDevice();
    deviceSelect.value = selectedDevice;
    syncHeader();
  }

  function destroyCharts() {
    Object.keys(charts).forEach((key) => {
      charts[key].destroy();
      delete charts[key];
    });
    chartsRoot.innerHTML = "";
  }

  function rebuildKpis() {
    kpisEl.innerHTML = "";
    activeMetrics.forEach((metric) => {
      const card = document.createElement("article");
      card.className = "kpi has-tip";
      card.dataset.metric = metric.key;
      card.dataset.tip = metric.tip || metric.label;
      card.innerHTML = `
        <p class="kpi-label">${metric.label}</p>
        <p class="kpi-value"><span>--</span><small data-unit>${metric.unit}</small></p>
      `;
      kpisEl.appendChild(card);
    });
  }

  function chartDefaults(pointCount) {
    const tickLimit = windowMode === "weekly" ? 10 : windowMode === "daily" || windowMode === "24h" ? 8 : 6;
    const showPoints = Number(pointCount) > 0 && Number(pointCount) <= 180;
    return {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: "nearest", intersect: false, axis: "x" },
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
              if (!items.length || !lastHistory) return "";
              const ts = lastHistory.timestamps[items[0].dataIndex] || items[0].label;
              return String(ts).replace("T", " ").replace("Z", " UTC");
            },
            label: (ctx) => {
              const metric = ctx.chart.canvas.dataset.metric;
              const value = Number(ctx.parsed.y);
              if (!Number.isFinite(value)) return `${metricLabel(metric)}: n/a`;
              const digits = Math.abs(value) >= 1000 ? 0 : 2;
              return `${metricLabel(metric)}: ${value.toFixed(digits)} ${metricUnit(metric)}`;
            },
            afterBody: (items) => {
              if (!items.length) return [];
              return [metricTip(items[0].chart.canvas.dataset.metric)];
            },
          },
        },
      },
      scales: {
        x: {
          ticks: { color: "#9bb5a8", maxRotation: 0, autoSkip: true, maxTicksLimit: tickLimit },
          grid: { color: "rgba(232,242,236,0.08)" },
        },
        y: {
          ticks: {
            color: "#9bb5a8",
            maxTicksLimit: 6,
            callback: (value) => {
              const number = Number(value);
              if (!Number.isFinite(number)) return value;
              if (Math.abs(number) >= 1000) return number.toFixed(0);
              return Number.isInteger(number) ? String(number) : number.toFixed(1);
            },
          },
          grid: { color: "rgba(232,242,236,0.08)" },
        },
      },
      elements: {
        point: {
          radius: showPoints ? 2 : 0,
          hoverRadius: 5,
          hitRadius: 8,
        },
      },
    };
  }

  function buildPanels() {
    destroyCharts();
    if (!activeMetrics.length) return;
    if (!openMetric || !activeMetrics.some((item) => item.key === openMetric)) {
      openMetric = activeMetrics[0].key;
    }
    activeMetrics.forEach((metric) => {
      const panel = document.createElement("article");
      panel.className = "metric-panel";
      panel.dataset.metric = metric.key;
      if (metric.key === openMetric) panel.classList.add("open");

      const header = document.createElement("button");
      header.type = "button";
      header.className = "metric-panel-header has-tip";
      header.dataset.tip =
        layoutMode === "accordion"
          ? `${metricTip(metric.key)} Click to expand.`
          : metricTip(metric.key);
      header.innerHTML = `
        <span class="metric-panel-title">${metricLabel(metric.key)}</span>
        <span class="metric-panel-meta" data-panel-meta>${latestValueText(metric.key)} ${metricUnit(metric.key)}</span>
      `;
      header.addEventListener("click", () => {
        if (layoutMode !== "accordion") return;
        openMetric = metric.key;
        applyLayout();
        requestAnimationFrame(() => {
          if (charts[metric.key]) charts[metric.key].resize();
        });
      });

      const body = document.createElement("div");
      body.className = "metric-panel-body";
      const canvas = document.createElement("canvas");
      canvas.dataset.metric = metric.key;
      body.appendChild(canvas);
      panel.appendChild(header);
      panel.appendChild(body);
      chartsRoot.appendChild(panel);

      charts[metric.key] = new Chart(canvas, {
        type: "line",
        data: {
          labels: [],
          datasets: [
            {
              data: [],
              borderColor: metricColor(metric.key),
              backgroundColor: "transparent",
              borderWidth: 2,
              tension: 0.2,
              spanGaps: true,
            },
          ],
        },
        options: chartDefaults(0),
      });
    });
    applyLayout();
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
      if (meta) meta.textContent = `${latestValueText(metric)} ${metricUnit(metric)}`;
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
      if (isTempMetric(metric)) {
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

  function chartLabel(ts) {
    const text = String(ts);
    if (windowMode === "weekly") {
      return text.slice(5, 16).replace("T", " ");
    }
    return text.slice(11, 16);
  }

  function updateCharts(payload) {
    if (!payload || !Array.isArray(payload.timestamps)) return;
    lastHistory = payload;
    const labels = payload.timestamps.map(chartLabel);
    const options = chartDefaults(payload.timestamps.length);
    activeMetrics.forEach((metric) => {
      const chart = charts[metric.key];
      if (!chart) return;
      chart.data.labels = labels;
      chart.data.datasets[0].data = seriesForMetric(payload, metric.key);
      chart.options = options;
      chart.update();
    });
    updatePanelMeta();
  }

  function metricsFromPayload(payloadMetrics) {
    if (Array.isArray(payloadMetrics) && payloadMetrics.length) {
      return payloadMetrics;
    }
    return selectedDevice === "local" ? localMetricConfig : indoorMetricConfig;
  }

  function applyDeviceData(payload) {
    const nextMetrics = metricsFromPayload(payload.metrics);
    const metricKeys = nextMetrics.map((item) => item.key).join(",");
    const currentKeys = activeMetrics.map((item) => item.key).join(",");
    activeMetrics = nextMetrics;
    if (metricKeys !== currentKeys || !Object.keys(charts).length) {
      rebuildKpis();
      buildPanels();
    }
    if (payload.range && payload.range.start) {
      rangeStart = payload.range.start;
      rangeEnd = payload.range.end || payload.range.start;
      syncRangeInputs();
    }
    updateCharts(payload);
    updateKpis(payload.latest);
  }

  function applyTempUnit(unit) {
    tempUnit = unit === "F" ? "F" : "C";
    persist(TEMP_STORAGE_KEY, tempUnit);
    document.querySelectorAll(".temp-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tempUnit === tempUnit);
    });
    updateKpis(latestReading);
    updateCharts(lastHistory);
    renderStatus();
  }

  function applyLayoutMode(mode) {
    layoutMode = mode === "accordion" ? "accordion" : "all";
    persist(LAYOUT_STORAGE_KEY, layoutMode);
    applyLayout();
    renderStatus();
  }

  function syncRangeInputs() {
    rangeStartInput.value = rangeStart;
    rangeEndInput.value = rangeEnd;
  }

  function syncRangeControls() {
    const ranged = windowMode === "daily" || windowMode === "weekly";
    rangeControls.hidden = !ranged;
    rangeEndWrap.hidden = windowMode !== "weekly";
    rangeStartLabel.textContent = windowMode === "daily" ? "Day" : "Start";
    document.querySelectorAll(".window-btn").forEach((el) => {
      el.classList.toggle("active", el.dataset.window === windowMode);
    });
    syncRangeInputs();
  }

  function ensureDefaultRange() {
    const today = utcToday();
    if (windowMode === "daily") {
      rangeStart = today;
      rangeEnd = today;
    } else if (windowMode === "weekly") {
      rangeEnd = today;
      rangeStart = addUtcDays(today, -6);
    }
  }

  function applyWindowMode(mode, { resetRange = true } = {}) {
    if (!WINDOWS.has(mode)) return;
    windowMode = mode;
    persist(WINDOW_STORAGE_KEY, windowMode);
    if (resetRange && (windowMode === "daily" || windowMode === "weekly")) {
      ensureDefaultRange();
    }
    syncRangeControls();
    refresh(true);
  }

  function windowStatusLabel() {
    if (windowMode === "daily") return `daily ${rangeStart}`;
    if (windowMode === "weekly") return `weekly ${rangeStart}→${rangeEnd}`;
    return windowMode;
  }

  function renderStatus() {
    const count = lastHistory && Array.isArray(lastHistory.timestamps)
      ? lastHistory.timestamps.length
      : 0;
    const device = currentDevice();
    const name = device ? device.label : selectedDevice;
    setStatus(
      `${name} · ${windowStatusLabel()} · ${count} points · v${lastVersion} · ${tempUnitLabel()} · ${layoutMode}`
    );
  }

  function historyUrl() {
    let url =
      `/api/history?window=${encodeURIComponent(windowMode)}` +
      `&device=${encodeURIComponent(selectedDevice)}`;
    if (windowMode === "daily" || windowMode === "weekly") {
      url += `&start=${encodeURIComponent(rangeStart)}`;
      url += `&end=${encodeURIComponent(rangeEnd)}`;
    }
    return url;
  }

  async function loadDevices() {
    const resp = await fetch("/api/devices");
    if (!resp.ok) throw new Error(`devices HTTP ${resp.status}`);
    const payload = await resp.json();
    devices = payload.devices || [];
    populateDeviceSelect();
  }

  async function refresh(force) {
    try {
      if (!devices.length) {
        await loadDevices();
      }
      const latestResp = await fetch(
        `/api/latest?device=${encodeURIComponent(selectedDevice)}`
      );
      if (!latestResp.ok) throw new Error(`latest HTTP ${latestResp.status}`);
      const latestPayload = await latestResp.json();
      if (!force && latestPayload.version === lastVersion) return;
      lastVersion = latestPayload.version;

      // Refresh device list occasionally when version changes (new indoor boards).
      await loadDevices();

      const histResp = await fetch(historyUrl());
      if (!histResp.ok) {
        let detail = `history HTTP ${histResp.status}`;
        try {
          const errBody = await histResp.json();
          if (errBody && errBody.detail) detail = errBody.detail;
        } catch (_err) {
          // Keep status code message.
        }
        throw new Error(detail);
      }
      const histPayload = await histResp.json();
      if (!histPayload || !Array.isArray(histPayload.timestamps)) {
        throw new Error("history payload missing timestamps");
      }
      applyDeviceData(histPayload);
      if (!histPayload.latest && latestPayload.latest) {
        updateKpis(latestPayload.latest);
      }
      renderStatus();
    } catch (err) {
      setStatus(`Refresh error: ${err}`);
    }
  }

  async function selectDevice(deviceId) {
    selectedDevice = deviceId;
    persist(DEVICE_STORAGE_KEY, selectedDevice);
    syncHeader();
    lastVersion = -1;
    latestReading = null;
    lastHistory = null;
    await refresh(true);
  }

  if (typeof Chart === "undefined") {
    setStatus("Refresh error: Chart.js failed to load");
    return;
  }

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
      if (!WINDOWS.has(next) || next === windowMode) return;
      applyWindowMode(next, { resetRange: true });
    });
  });

  document.querySelectorAll(".layout-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const next = btn.dataset.layout;
      if (next !== "all" && next !== "accordion") return;
      applyLayoutMode(next);
    });
  });

  rangeStartInput.addEventListener("change", () => {
    if (!rangeStartInput.value) return;
    rangeStart = rangeStartInput.value;
    if (windowMode === "daily") {
      rangeEnd = rangeStart;
      syncRangeInputs();
    } else if (rangeStart > rangeEnd) {
      rangeEnd = rangeStart;
      syncRangeInputs();
    }
    refresh(true);
  });

  rangeEndInput.addEventListener("change", () => {
    if (!rangeEndInput.value) return;
    rangeEnd = rangeEndInput.value;
    if (rangeStart > rangeEnd) {
      rangeStart = rangeEnd;
      syncRangeInputs();
    }
    refresh(true);
  });

  deviceSelect.addEventListener("change", () => {
    selectDevice(deviceSelect.value);
  });

  function updateClock() {
    clockEl.textContent =
      new Date().toISOString().replace("T", " ").slice(0, 19) + " UTC";
  }

  if (windowMode === "daily" || windowMode === "weekly") {
    ensureDefaultRange();
  }
  syncRangeControls();
  updateClock();
  setInterval(updateClock, 1000);
  refresh(true);
  setInterval(() => refresh(false), 5000);
})();
