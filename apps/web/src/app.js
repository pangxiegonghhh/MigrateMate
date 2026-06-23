window.__MIGRATEMATE_APP_JS_LOADED = true;
window.__MIGRATEMATE_BOOT_STEP = "app.js 开始执行";

function markBoot(step) {
  window.__MIGRATEMATE_BOOT_STEP = step;
}

const urlParams = new URLSearchParams(window.location.search);
const API = urlParams.get("api") || "/api";
let sessionId = null;

markBoot("读取 DOM 节点");
const statsEl = document.querySelector("#stats");
const recsEl = document.querySelector("#recommendations");
const resultsEl = document.querySelector("#searchResults");
const exportEl = document.querySelector("#exportPlan");
const appStatusEl = document.querySelector("#appStatus");
const scanCtaStatusEl = document.querySelector("#scanCtaStatus");
const datasetEl = document.querySelector("#datasetSummary");
const deviceEl = document.querySelector("#deviceSummary");
const deviceStatusEl = document.querySelector("#deviceStatus");
const scanSummaryEl = document.querySelector("#scanSummary");
const scanFilesEl = document.querySelector("#scanFiles");
const storageEl = document.querySelector("#storageSummary");
const performanceEl = document.querySelector("#performanceSummary");
const textEl = document.querySelector("#textSummary");
const duplicateEl = document.querySelector("#duplicateSummary");
const versionEl = document.querySelector("#versionSummary");
const searchIndexEl = document.querySelector("#searchIndexSummary");
const searchStatusEl = document.querySelector("#searchStatus");
const riskEl = document.querySelector("#riskSummary");
const startScanBtn = document.querySelector("#startScan");
const refreshScanBtn = document.querySelector("#refreshScan");
const refreshStorageBtn = document.querySelector("#refreshStorage");
const refreshPerformanceBtn = document.querySelector("#refreshPerformance");
const prewarmCacheBtn = document.querySelector("#prewarmCache");
const extractTextBtn = document.querySelector("#extractText");
const analyzeDuplicatesBtn = document.querySelector("#analyzeDuplicates");
const analyzeVersionsBtn = document.querySelector("#analyzeVersions");
const analyzeRisksBtn = document.querySelector("#analyzeRisks");
const searchBtn = document.querySelector("#search");
const buildSearchIndexBtn = document.querySelector("#buildSearchIndex");
const exportBtn = document.querySelector("#export");
const refreshDatasetBtn = document.querySelector("#refreshDataset");
const refreshDevicesBtn = document.querySelector("#refreshDevices");
const scanManualPathBtn = document.querySelector("#scanManualPath");
const manualRootPathInput = document.querySelector("#manualRootPath");
const exportModeEl = document.querySelector("#exportMode");
const exportTargetPathEl = document.querySelector("#exportTargetPath");
const runAnalysisBtn = document.querySelector("#runAnalysis");
const acceptAllBtn = document.querySelector("#acceptAllRecommendations");
const workflowEl = document.querySelector("#workflow");
const viewTabs = document.querySelectorAll("[data-view-target]");
const viewPanels = document.querySelectorAll("[data-view]");

markBoot("初始化状态变量");
const recommendationDecisions = {};
let latestRecommendations = [];
let latestRecommendationPayload = null;
let latestDevices = [];
let selectedDevice = null;
let previousDeviceIds = new Set();
const isTauri = urlParams.get("mode") === "desktop" || Boolean(window.__TAURI_INTERNALS__ || window.__TAURI__);
const workflowState = {
  scan: "waiting",
  text: "waiting",
  duplicates: "waiting",
  versions: "waiting",
  risks: "waiting",
  export: "waiting",
};

function setButtonBusy(button, busy, label) {
  if (!button) return;
  if (!button.dataset.idleLabel) {
    button.dataset.idleLabel = button.textContent;
  }
  button.disabled = busy;
  button.classList.toggle("loading", busy);
  button.innerHTML = busy
    ? `<span class="spinner" aria-hidden="true"></span>${label}`
    : button.dataset.idleLabel;
}

async function withButtonBusy(button, label, action) {
  setButtonBusy(button, true, label);
  try {
    return await action();
  } finally {
    setButtonBusy(button, false);
  }
}

function bindClick(element, action) {
  if (!element) return;
  element.addEventListener("click", action);
}

async function fetchJson(url, options = {}, timeoutMs = 12000) {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(url, { ...options, signal: controller.signal });
    const data = await res.json();
    if (!res.ok || data.error) {
      throw new Error(data.error_message || data.error || `HTTP ${res.status}`);
    }
    return data;
  } finally {
    window.clearTimeout(timeout);
  }
}

function renderBusy(message) {
  return `
    <article class="row busy-row">
      <span class="spinner" aria-hidden="true"></span>
      <strong>${message}</strong>
      <p>模型加载和向量索引需要一点时间，请稍等。</p>
    </article>
  `;
}

function setSearchStatus(message) {
  if (!searchStatusEl) return;
  if (!message) {
    searchStatusEl.hidden = true;
    searchStatusEl.innerHTML = "";
    return;
  }
  searchStatusEl.hidden = false;
  searchStatusEl.innerHTML = `<span class="spinner" aria-hidden="true"></span><strong>${message}</strong>`;
}

function setAppStatus(message, busy = false, level = "info") {
  if (!appStatusEl) return;
  if (!message) {
    appStatusEl.hidden = true;
    appStatusEl.innerHTML = "";
    appStatusEl.className = "status-strip global-status";
    return;
  }
  appStatusEl.hidden = false;
  appStatusEl.className = `status-strip global-status ${level}`;
  appStatusEl.innerHTML = `${busy ? '<span class="spinner" aria-hidden="true"></span>' : ""}<strong>${message}</strong>`;
}

function setCtaStatus(message, busy = false, level = "info") {
  if (!scanCtaStatusEl) return;
  scanCtaStatusEl.className = `cta-status ${level}`;
  scanCtaStatusEl.innerHTML = `${busy ? '<span class="spinner" aria-hidden="true"></span>' : ""}<span>${message}</span>`;
}

function setDeviceStatus(message, busy = false) {
  if (!deviceStatusEl) return;
  if (!message) {
    deviceStatusEl.hidden = true;
    deviceStatusEl.innerHTML = "";
    return;
  }
  deviceStatusEl.hidden = false;
  deviceStatusEl.innerHTML = `${busy ? '<span class="spinner" aria-hidden="true"></span>' : ""}<strong>${message}</strong>`;
}

function setScanStatus(message, busy = false, level = "info") {
  setAppStatus(message, busy, level);
  setCtaStatus(message, busy, level);
  setDeviceStatus(message, busy);
}

function statCard(label, value) {
  return `<article class="stat"><span>${label}</span><strong>${value}</strong></article>`;
}

function renderStats(stats) {
  statsEl.innerHTML = [
    statCard("文件数", stats.file_count),
    statCard("已算指纹", stats.fingerprinted_files),
    statCard("总大小", formatBytes(stats.total_bytes)),
    statCard("扩展名种类", Object.keys(stats.extension_counts).length),
    statCard("扫描根目录", Object.keys(stats.source_root_counts).length),
    statCard("复用指纹", stats.performance?.reused_fingerprints || 0),
  ].join("");
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function setActiveView(viewName) {
  viewTabs.forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.viewTarget === viewName);
  });
  viewPanels.forEach((panel) => {
    const active = panel.dataset.view === viewName;
    panel.classList.toggle("active", active);
    panel.hidden = !active;
  });
}

function updateWorkflow(step, status) {
  workflowState[step] = status;
  renderWorkflow();
}

function renderWorkflow() {
  if (!workflowEl) return;
  const labels = [
    ["scan", "扫描"],
    ["text", "文本"],
    ["duplicates", "重复"],
    ["versions", "版本"],
    ["risks", "风险"],
    ["export", "导出"],
  ];
  const statusLabels = {
    waiting: "待处理",
    running: "进行中",
    done: "完成",
    failed: "失败",
  };
  workflowEl.innerHTML = labels
    .map(([key, label], index) => {
      const status = workflowState[key] || "waiting";
      return `
        <article class="workflow-step ${status}">
          <span>${String(index + 1).padStart(2, "0")} / ${statusLabels[status]}</span>
          <strong>${label}</strong>
        </article>
      `;
    })
    .join("");
}

function renderRecommendations(payload) {
  const items = Array.isArray(payload) ? payload : payload.recommendations || [];
  latestRecommendations = items;
  latestRecommendationPayload = Array.isArray(payload)
    ? { recommendations: items, summary: null, inputs: null }
    : payload;
  const summary = Array.isArray(payload) ? null : payload.summary;
  const inputs = Array.isArray(payload) ? null : payload.inputs;
  const acceptedCount = items.filter((item) => recommendationDecisions[item.id] === "accepted").length;
  const rejectedCount = items.filter((item) => recommendationDecisions[item.id] === "rejected").length;
  const summaryCard = summary
    ? `
      <article class="dataset-card full recommendation-summary">
        <span>决策引擎</span>
        <strong>${summary.total} 张建议卡</strong>
        <p>输入状态：重复 ${inputs?.duplicates || "not_started"} / 版本 ${inputs?.versions || "not_started"} / 风险 ${inputs?.risks || "not_started"}</p>
        <p>优先级：critical ${summary.critical || 0}，high ${summary.high || 0}，medium ${summary.medium || 0}；已采纳 ${acceptedCount}，已忽略 ${rejectedCount}</p>
      </article>
    `
    : "";
  const cards = items
    .map((item) => {
      const decision = recommendationDecisions[item.id] || item.status || "pending";
      const decisionLabels = {
        accepted: "已采纳",
        pending: "待确认",
        rejected: "已忽略",
      };
      return `
        <article class="card ${item.priority} ${decision}" data-rec-id="${item.id}">
          <div>
            <span>${item.type} / ${item.priority} / score ${item.decision_score || "-"}</span>
            <h3>${item.title}</h3>
            <p>${item.reason}</p>
            <p><b>建议动作：</b>${item.action || "等待用户确认"}</p>
            ${
              item.evidence?.length
                ? `<ul>${item.evidence.map((line) => `<li>${line}</li>`).join("")}</ul>`
                : ""
            }
            <div class="rec-actions">
              <button type="button" class="rec-confirm" data-rec-action="accepted" data-rec-id="${item.id}">采纳</button>
              <button type="button" class="rec-hold" data-rec-action="pending" data-rec-id="${item.id}">暂缓</button>
              <button type="button" class="rec-reject" data-rec-action="rejected" data-rec-id="${item.id}">忽略</button>
              <span class="decision-pill ${decision}">${decisionLabels[decision] || decision}</span>
            </div>
          </div>
          <code>${item.target_path}</code>
        </article>
      `;
    })
    .join("");
  recsEl.innerHTML =
    summaryCard +
    (cards ||
      `<article class="row"><strong>等待分析输入</strong><p>先完成重复、版本和风险分析，Day 12 决策引擎会生成建议卡。</p></article>`);
}

function setRecommendationDecision(recId, decision) {
  recommendationDecisions[recId] = decision;
  renderRecommendations(latestRecommendationPayload || { recommendations: latestRecommendations });
}

function acceptAllRecommendations() {
  latestRecommendations.forEach((item) => {
    recommendationDecisions[item.id] = "accepted";
  });
  renderRecommendations(latestRecommendationPayload || { recommendations: latestRecommendations });
}

async function refreshRecommendations() {
  const recRes = await fetch(`${API}/recommendations?session_id=${sessionId || ""}`);
  const recData = await recRes.json();
  renderRecommendations(recData);
}

function renderDevices(data) {
  latestDevices = data.devices || [];
  if (selectedDevice && !latestDevices.some((device) => device.id === selectedDevice.id)) {
    setDeviceStatus(`设备已拔出：${selectedDevice.name}，写回 U 盘已暂不可用。`);
    selectedDevice = null;
  }

  const cards = latestDevices
    .map((device) => {
      const selected = selectedDevice?.id === device.id;
      const signals = device.signals || {};
      const signalText = [
        signals.name_contains_sandisk ? "卷名含 SanDisk" : "",
        signals.has_manifest ? "已有 manifest" : "",
        signals.writable ? "可写" : "只读/未知",
        signals.removable_hint ? "疑似移动盘" : "",
      ]
        .filter(Boolean)
        .join(" / ");
      return `
        <article class="row ${selected ? "device-selected" : ""}">
          <strong>${device.name}</strong>
          <span>${device.is_sandisk_candidate ? "SanDisk / 移动盘候选" : "普通挂载目录"}</span>
          <p><code>${device.root_path}</code></p>
          <p>${signalText || "暂无设备信号"}</p>
          <div class="button-group">
            <button type="button" data-device-action="select" data-device-id="${device.id}">设为当前设备</button>
            <button type="button" data-device-action="scan" data-device-id="${device.id}">扫描此设备</button>
          </div>
        </article>
      `;
    })
    .join("");

  deviceEl.innerHTML =
    cards ||
    `<article class="row"><strong>未检测到移动盘</strong><p>可插入 SanDisk U 盘后点击“刷新设备”，或直接输入真实路径扫描。</p></article>`;
}

async function refreshDevices({ silent = false } = {}) {
  if (!silent) setScanStatus("正在刷新移动盘列表", true);
  const data = await fetchJson(`${API}/devices`, {}, 8000);
  const currentIds = new Set((data.devices || []).map((device) => device.id));
  const connected = (data.devices || []).filter((device) => !previousDeviceIds.has(device.id));
  const removed = [...previousDeviceIds].filter((id) => !currentIds.has(id));
  previousDeviceIds = currentIds;
  renderDevices(data);
  if (isTauri && connected.length) {
    setActiveView("diagnostics");
    setDeviceStatus(`检测到新设备：${connected[0].name}，可以开始扫描。`);
  } else if (isTauri && removed.length) {
    setDeviceStatus("检测到设备拔出，写回前请重新选择设备。");
  } else if (!silent) {
    setScanStatus(`已刷新，发现 ${(data.devices || []).length} 个挂载设备。`);
  }
}

function selectDevice(deviceId) {
  selectedDevice = latestDevices.find((device) => device.id === deviceId) || null;
  if (selectedDevice) {
    manualRootPathInput.value = selectedDevice.root_path;
    exportTargetPathEl.value = `${selectedDevice.root_path.replace(/[\\/]$/, "")}/MigrateMate`;
    renderDevices({ devices: latestDevices });
    setDeviceStatus(`当前设备：${selectedDevice.name}`);
  }
}

function deviceRank(device) {
  const name = `${device.name || ""} ${device.root_path || ""}`.toLowerCase();
  if (name.includes("sandisk") || name.includes("闪迪")) return 0;
  if (device.has_manifest || device.signals?.has_manifest) return 1;
  if (device.is_sandisk_candidate) return 2;
  if (device.writable || device.signals?.writable) return 3;
  return 4;
}

function renderDatasetSummary(data) {
  const categories = Object.entries(data.categories)
    .map(([name, count]) => `<li>${name}: ${count}</li>`)
    .join("");
  const scenarios = Object.entries(data.scenarios)
    .map(([name, count]) => `<li>${name}: ${count}</li>`)
    .join("");
  const sampleFiles = data.sample_files
    .map((path) => `<li><code>${path}</code></li>`)
    .join("");

  datasetEl.innerHTML = `
    <article class="dataset-card">
      <span>数据集路径</span>
      <code>${data.dataset_root}</code>
    </article>
    <article class="dataset-card">
      <span>真实文件数</span>
      <strong>${data.file_count}</strong>
    </article>
    <article class="dataset-card">
      <span>manifest 样本数</span>
      <strong>${data.manifest_count}</strong>
    </article>
    <article class="dataset-card wide">
      <span>类别分布</span>
      <ul>${categories}</ul>
    </article>
    <article class="dataset-card wide">
      <span>场景分布</span>
      <ul>${scenarios}</ul>
    </article>
    <article class="dataset-card full">
      <span>样本文件预览</span>
      <ul>${sampleFiles}</ul>
    </article>
  `;
}

function renderStorageSummary(data) {
  const latest = data.latest_session;
  storageEl.innerHTML = `
    <article class="dataset-card full">
      <span>SQLite 数据库</span>
      <code>${data.db_path}</code>
    </article>
    <article class="dataset-card">
      <span>scan_sessions</span>
      <strong>${data.session_count}</strong>
    </article>
    <article class="dataset-card">
      <span>scan_tasks</span>
      <strong>${data.task_count}</strong>
    </article>
    <article class="dataset-card">
      <span>file_items</span>
      <strong>${data.file_item_count}</strong>
    </article>
    <article class="dataset-card">
      <span>scan_errors</span>
      <strong>${data.error_count}</strong>
    </article>
    <article class="dataset-card">
      <span>document_texts</span>
      <strong>${data.document_text_count}</strong>
    </article>
    <article class="dataset-card">
      <span>text_cache</span>
      <strong>${data.text_cache_count}</strong>
    </article>
    <article class="dataset-card wide">
      <span>最新 session</span>
      <code>${latest ? latest.session_id : "尚未扫描"}</code>
    </article>
    <article class="dataset-card wide">
      <span>持久化状态</span>
      <strong>${latest?.storage?.persisted ? "已写入" : "未写入"}</strong>
    </article>
  `;
}

async function refreshStorage() {
  const res = await fetch(`${API}/storage/summary`);
  const data = await res.json();
  renderStorageSummary(data);
}

function pct(value) {
  return `${Math.round((value || 0) * 100)}%`;
}

function renderPerformanceSummary(data) {
  const scan = data.incremental_scan || {};
  const cache = data.cache || {};
  const exceptions = data.exceptions || {};
  const index = data.search_index || {};
  const recentErrors = (exceptions.recent_errors || [])
    .map(
      (item) => `
        <article class="row high">
          <strong>${item.path || "unknown"}</strong>
          <span>${item.error_code}</span>
          <p>${item.error_message}</p>
        </article>
      `
    )
    .join("");

  performanceEl.innerHTML = `
    <article class="dataset-card">
      <span>扫描耗时</span>
      <strong>${scan.elapsed_ms || 0} ms</strong>
    </article>
    <article class="dataset-card">
      <span>复用指纹</span>
      <strong>${scan.reused_fingerprints || 0}</strong>
    </article>
    <article class="dataset-card">
      <span>复用率</span>
      <strong>${pct(scan.reuse_rate)}</strong>
    </article>
    <article class="dataset-card">
      <span>新增/变化</span>
      <strong>${scan.new_files || 0} / ${scan.changed_files || 0}</strong>
    </article>
    <article class="dataset-card">
      <span>文本缓存命中</span>
      <strong>${cache.cache_hits || 0}</strong>
    </article>
    <article class="dataset-card">
      <span>缓存命中率</span>
      <strong>${pct(cache.cache_hit_rate)}</strong>
    </article>
    <article class="dataset-card wide">
      <span>扫描异常</span>
      <strong>${exceptions.scan_errors || 0}</strong>
    </article>
    <article class="dataset-card wide">
      <span>检索索引状态</span>
      <strong>${index.status || "not_started"}</strong>
    </article>
    <article class="dataset-card full">
      <span>异常详情</span>
      <div class="list">${recentErrors || "<p>暂无扫描异常。API 未捕获错误会返回结构化 JSON，前端不会直接白屏。</p>"}</div>
    </article>
  `;
}

async function refreshPerformance() {
  const res = await fetch(`${API}/performance/summary?session_id=${sessionId || ""}`);
  const data = await res.json();
  renderPerformanceSummary(data);
}

async function prewarmCache() {
  performanceEl.innerHTML = renderBusy("正在预热文本缓存");
  const res = await fetch(`${API}/cache/prewarm?session_id=${sessionId || ""}`, { method: "POST" });
  const data = await res.json();
  sessionId = data.session_id || sessionId;
  await refreshTextSummary();
  await refreshStorage();
  await refreshPerformance();
}

function renderTextSummary(data) {
  const statuses = Object.entries(data.status_counts)
    .map(([name, count]) => `<li>${name}: ${count}</li>`)
    .join("");
  const extractors = Object.entries(data.extractor_counts)
    .map(([name, count]) => `<li>${name}: ${count}</li>`)
    .join("");
  const samples = data.sample_texts
    .map(
      (item) => `
        <article class="row">
          <strong>${item.path}</strong>
          <span>${item.text_status} / ${item.char_count} chars</span>
          <p>${item.snippet || item.error_message || "暂无文本"}</p>
        </article>
      `
    )
    .join("");

  textEl.innerHTML = `
    <article class="dataset-card">
      <span>session</span>
      <code>${data.session_id || "尚未抽取"}</code>
    </article>
    <article class="dataset-card">
      <span>文本记录数</span>
      <strong>${data.total}</strong>
    </article>
    <article class="dataset-card">
      <span>缓存命中</span>
      <strong>${data.cache?.cache_hits || 0}</strong>
    </article>
    <article class="dataset-card">
      <span>缓存记录</span>
      <strong>${data.cache?.cache_records || 0}</strong>
    </article>
    <article class="dataset-card wide">
      <span>状态分布</span>
      <ul>${statuses || "<li>暂无</li>"}</ul>
    </article>
    <article class="dataset-card wide">
      <span>抽取器分布</span>
      <ul>${extractors || "<li>暂无</li>"}</ul>
    </article>
    <article class="dataset-card full">
      <span>文本片段预览</span>
      <div class="list">${samples || "<p>点击“抽取/命中缓存”生成文本片段。</p>"}</div>
    </article>
  `;
}

async function refreshTextSummary() {
  const res = await fetch(`${API}/texts/summary?session_id=${sessionId || ""}`);
  const data = await res.json();
  renderTextSummary(data);
}

async function extractText() {
  updateWorkflow("text", "running");
  const res = await fetch(`${API}/text/extract`, { method: "POST" });
  const data = await res.json();
  renderTextSummary(data);
  await refreshFiles();
  await refreshStorage();
  await refreshPerformance();
  updateWorkflow("text", "done");
}

function renderDuplicateSummary(data) {
  const groups = (data.sample_groups || [])
    .map((group) => {
      const paths = group.items
        .map((item) => `<li><code>${item.path}</code> <span>${item.role}</span></li>`)
        .join("");
      const similarity =
        group.similarity === null || group.similarity === undefined
          ? ""
          : `<span>similarity ${Number(group.similarity).toFixed(2)}</span>`;
      return `
        <article class="row">
          <strong>${group.title}</strong>
          ${similarity}
          <p>${group.reason}</p>
          <ul>${paths}</ul>
        </article>
      `;
    })
    .join("");
  const policy = data.policy || {};

  duplicateEl.innerHTML = `
    <article class="dataset-card">
      <span>session</span>
      <code>${data.session_id || "尚未扫描"}</code>
    </article>
    <article class="dataset-card">
      <span>完全重复组</span>
      <strong>${data.exact_duplicates?.group_count || 0}</strong>
    </article>
    <article class="dataset-card">
      <span>重复文件数</span>
      <strong>${data.exact_duplicates?.duplicate_file_count || 0}</strong>
    </article>
    <article class="dataset-card">
      <span>近重图片组</span>
      <strong>${data.near_images?.group_count || 0}</strong>
    </article>
    <article class="dataset-card">
      <span>近重阈值</span>
      <strong>${data.near_images?.threshold || policy.near_image_threshold || 0.82}</strong>
    </article>
    <article class="dataset-card">
      <span>未成组图片</span>
      <strong>${data.unsupported_image_count || 0}</strong>
    </article>
    <article class="dataset-card full">
      <span>阈值策略</span>
      <p>完全重复使用 ${policy.exact_strategy || "sha256"}；近重图片使用 ${policy.near_image_strategy || "svg_structural_fingerprint"}。</p>
    </article>
    <article class="dataset-card full">
      <span>样例重复组</span>
      <div class="list">${groups || "<p>点击“分析重复项”生成重复检测结果。</p>"}</div>
    </article>
  `;
}

async function refreshDuplicateSummary() {
  const res = await fetch(`${API}/duplicates/summary?session_id=${sessionId || ""}`);
  const data = await res.json();
  renderDuplicateSummary(data);
}

async function analyzeDuplicates() {
  updateWorkflow("duplicates", "running");
  const res = await fetch(`${API}/duplicates/analyze?session_id=${sessionId || ""}`, {
    method: "POST",
  });
  const data = await res.json();
  renderDuplicateSummary(data);
  await refreshStorage();
  await refreshPerformance();
  await refreshRecommendations();
  updateWorkflow("duplicates", "done");
}

function renderVersionSummary(data) {
  const groups = (data.sample_groups || [])
    .map((group) => {
      const paths = group.items
        .map((item) => {
          const evidence = item.evidence || {};
          const tokens = (evidence.version_tokens || []).join(", ");
          const score =
            evidence.version_score === undefined ? "" : `score ${evidence.version_score}`;
          return `
            <li>
              <code>${item.path}</code>
              <span>${item.role} / ${item.version_label}</span>
              <small>${[score, tokens].filter(Boolean).join(" / ")}</small>
            </li>
          `;
        })
        .join("");
      return `
        <article class="row">
          <strong>${group.title}</strong>
          <span>推荐保留：${group.recommended_path}</span>
          <p>${group.reason}</p>
          <ul>${paths}</ul>
        </article>
      `;
    })
    .join("");
  const policy = data.policy || {};

  versionEl.innerHTML = `
    <article class="dataset-card">
      <span>session</span>
      <code>${data.session_id || "尚未扫描"}</code>
    </article>
    <article class="dataset-card">
      <span>版本组</span>
      <strong>${data.group_count || 0}</strong>
    </article>
    <article class="dataset-card">
      <span>冲突文件数</span>
      <strong>${data.conflict_file_count || 0}</strong>
    </article>
    <article class="dataset-card">
      <span>推荐保留数</span>
      <strong>${data.recommended_count || 0}</strong>
    </article>
    <article class="dataset-card">
      <span>相似阈值</span>
      <strong>${policy.min_name_similarity || 0.74}</strong>
    </article>
    <article class="dataset-card">
      <span>状态</span>
      <strong>${data.status || "not_started"}</strong>
    </article>
    <article class="dataset-card full">
      <span>策略</span>
      <p>使用 ${policy.name_strategy || "normalized_filename_similarity"} 归组，再用 ${policy.recommendation_strategy || "version_token_score_then_mtime"} 推荐疑似最新版。</p>
    </article>
    <article class="dataset-card full">
      <span>样例版本组</span>
      <div class="list">${groups || "<p>点击“分析版本冲突”生成版本组。</p>"}</div>
    </article>
  `;
}

async function refreshVersionSummary() {
  const res = await fetch(`${API}/versions/summary?session_id=${sessionId || ""}`);
  const data = await res.json();
  renderVersionSummary(data);
}

async function analyzeVersions() {
  updateWorkflow("versions", "running");
  const res = await fetch(`${API}/versions/analyze?session_id=${sessionId || ""}`, {
    method: "POST",
  });
  const data = await res.json();
  renderVersionSummary(data);
  await refreshStorage();
  await refreshPerformance();
  await refreshRecommendations();
  updateWorkflow("versions", "done");
}

function renderSearchIndexSummary(data) {
  const chunks = (data.sample_chunks || [])
    .map(
      (chunk) => `
        <article class="row">
          <strong>${chunk.path}</strong>
          <span>chunk ${chunk.chunk_index} / ${chunk.char_count} chars</span>
          <p>${chunk.snippet}</p>
        </article>
      `
    )
    .join("");

  searchIndexEl.innerHTML = `
    <article class="dataset-card">
      <span>session</span>
      <code>${data.session_id || "尚未扫描"}</code>
    </article>
    <article class="dataset-card">
      <span>状态</span>
      <strong>${data.status || "not_started"}</strong>
    </article>
    <article class="dataset-card">
      <span>chunk 数</span>
      <strong>${data.chunk_count || 0}</strong>
    </article>
    <article class="dataset-card">
      <span>可搜索文件</span>
      <strong>${data.searchable_file_count || 0}</strong>
    </article>
    <article class="dataset-card wide">
      <span>模型</span>
      <code>${data.model_name || "尚未构建"}</code>
    </article>
    <article class="dataset-card wide">
      <span>错误</span>
      <code>${data.error_code || "无"}</code>
    </article>
    <article class="dataset-card full">
      <span>索引文件</span>
      <code>${data.index_path || "尚未生成"}</code>
      ${data.error_message ? `<p>${data.error_message}</p>` : ""}
    </article>
    <article class="dataset-card full">
      <span>样例文本块</span>
      <div class="list">${chunks || "<p>点击“构建检索索引”生成 BGE + FAISS 索引。</p>"}</div>
    </article>
  `;
}

async function refreshSearchIndexSummary() {
  const res = await fetch(`${API}/search/summary?session_id=${sessionId || ""}`);
  const data = await res.json();
  renderSearchIndexSummary(data);
}

async function buildSearchIndex() {
  setSearchStatus("正在构建检索索引，请稍等");
  searchIndexEl.innerHTML = renderBusy("正在构建 BGE + FAISS 检索索引");
  try {
    const res = await fetch(`${API}/search/index?session_id=${sessionId || ""}`, {
      method: "POST",
    });
    const data = await res.json();
    renderSearchIndexSummary(data);
  } finally {
    setSearchStatus("");
  }
}

function renderRiskSummary(data) {
  if (data.error) {
    riskEl.innerHTML = `
      <article class="row high">
        <strong>风险检测接口不可用</strong>
        <span>${data.error} / ${data.path || ""}</span>
        <p>当前后端服务可能仍是旧版本，请重启 <code>make dev</code> 后再点击“分析风险文件”。</p>
      </article>
    `;
    return;
  }

  const riskRank = { high: 2, medium: 1, low: 0 };
  const riskLevelLabels = { high: "高风险", medium: "中风险", low: "低风险" };
  const riskLabels = {
    pii_id_card: "身份证号",
    pii_phone: "手机号",
    pii_email: "邮箱",
    pii_student_id: "学号",
    pii_grade_report: "成绩单",
    secret_api_key: "API Key",
    secret_token: "访问 Token",
    secret_password: "密码",
    secret_private_key_hint: "私钥线索",
    secret_connection_url: "数据库连接串",
  };
  function riskLabel(type) {
    return riskLabels[type] || type;
  }
  function riskDescription(types) {
    const labels = types.map((item) => riskLabel(item.risk_type)).join("、");
    const hasSecret = types.some((item) => item.risk_type.startsWith("secret_"));
    const hasPii = types.some((item) => item.risk_type.startsWith("pii_"));
    if (hasSecret && hasPii) {
      return `暴露了${labels}，同时包含凭据和个人信息，建议隔离后人工确认。`;
    }
    if (hasSecret) {
      return `暴露了${labels}，可能影响账号、系统或数据库访问安全。`;
    }
    if (hasPii) {
      return `暴露了${labels}，属于个人隐私信息，建议移入隐私区。`;
    }
    return `暴露了${labels}，建议人工确认处理。`;
  }
  function riskSamples(types) {
    const samples = types.flatMap((item) =>
      item.values.slice(0, 2).map((value) => ({
        label: riskLabel(item.risk_type),
        value,
      }))
    );
    const visible = samples.slice(0, 4);
    const hiddenCount = samples.length - visible.length;
    return `${visible
      .map((sample) => `<code>${sample.label} ${sample.value}</code>`)
      .join("")}${hiddenCount > 0 ? `<small>+${hiddenCount} 条</small>` : ""}`;
  }

  const groupedFindings = Object.values(
    (data.findings || []).reduce((groups, finding) => {
      const group =
        groups[finding.path] ||
        (groups[finding.path] = {
          path: finding.path,
          risk_level: finding.risk_level,
          findings: [],
        });
      if (riskRank[finding.risk_level] > riskRank[group.risk_level]) {
        group.risk_level = finding.risk_level;
      }
      group.findings.push(finding);
      return groups;
    }, {})
  ).sort((left, right) => {
    const rankDelta = riskRank[right.risk_level] - riskRank[left.risk_level];
    return rankDelta || left.path.localeCompare(right.path);
  });
  const riskFiles = groupedFindings
    .map((group) => {
      const riskTypes = Object.values(
        group.findings.reduce((items, finding) => {
          const key = finding.risk_type;
          const item =
            items[key] ||
            (items[key] = {
              risk_type: finding.risk_type,
              risk_level: finding.risk_level,
              values: [],
            });
          if (riskRank[finding.risk_level] > riskRank[item.risk_level]) {
            item.risk_level = finding.risk_level;
          }
          if (!item.values.includes(finding.masked_value)) {
            item.values.push(finding.masked_value);
          }
          return items;
        }, {})
      ).sort((left, right) => riskRank[right.risk_level] - riskRank[left.risk_level]);
      const involved = riskTypes.map((item) => riskLabel(item.risk_type)).join("、");
      return `
        <article class="row ${group.risk_level}">
          <strong>${group.path}</strong>
          <span>${riskLevelLabels[group.risk_level] || group.risk_level} / ${riskTypes.length} 类风险</span>
          <p><b>涉及：</b>${involved}</p>
          <p class="risk-samples"><b>片段：</b>${riskSamples(riskTypes)}</p>
          <p><b>说明：</b>${riskDescription(riskTypes)}</p>
        </article>
      `;
    })
    .join("");

  riskEl.innerHTML = `
    <article class="dataset-card">
      <span>高风险文件</span>
      <strong>${data.high_count || 0}</strong>
    </article>
    <article class="dataset-card">
      <span>中风险文件</span>
      <strong>${data.medium_count || 0}</strong>
    </article>
    <article class="dataset-card">
      <span>风险文件数</span>
      <strong>${data.risk_file_count || 0}</strong>
    </article>
    <article class="dataset-card">
      <span>状态</span>
      <strong>${data.status || "not_started"}</strong>
    </article>
    <article class="dataset-card full">
      <span>风险文件</span>
      <div class="list">${riskFiles || "<p>点击“分析风险文件”生成风险检测结果。</p>"}</div>
    </article>
  `;
}

async function refreshRiskSummary() {
  try {
    const res = await fetch(`${API}/risks/summary?session_id=${sessionId || ""}`);
    const data = await res.json();
    renderRiskSummary(data);
  } catch (error) {
    renderRiskSummary({ error: "request_failed", path: "/risks/summary", message: String(error) });
  }
}

async function analyzeRisks() {
  updateWorkflow("risks", "running");
  riskEl.innerHTML = renderBusy("正在分析风险文件");
  try {
    const res = await fetch(`${API}/risks/analyze?session_id=${sessionId || ""}`, {
      method: "POST",
    });
    const data = await res.json();
    renderRiskSummary(data);
    if (!data.error) {
      await refreshFiles();
      await refreshStorage();
      await refreshPerformance();
      await refreshRecommendations();
      updateWorkflow("risks", "done");
    }
  } catch (error) {
    renderRiskSummary({ error: "request_failed", path: "/risks/analyze", message: String(error) });
    updateWorkflow("risks", "waiting");
  }
}

async function refreshDataset() {
  const res = await fetch(`${API}/dataset/summary`);
  const data = await res.json();
  renderDatasetSummary(data);
}

async function startScan(payload = null) {
  updateWorkflow("scan", "running");
  setScanStatus(payload?.root_path ? `正在扫描：${payload.root_path}` : "正在扫描演示数据集", true);
  const options = payload
    ? {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    : { method: "POST" };
  let data;
  try {
    data = await fetchJson(`${API}/scan/start`, options, payload?.root_path ? 10 * 60 * 1000 : 30000);
  } catch (error) {
    updateWorkflow("scan", "failed");
    setActiveView("diagnostics");
    setScanStatus(`扫描失败：${String(error)}`, false, "error");
    scanSummaryEl.innerHTML = `
      <article class="row high">
        <strong>扫描失败</strong>
        <span>${payload?.root_path || "demo_dataset_v1"}</span>
        <p>${String(error)}</p>
      </article>
    `;
    return null;
  }
  sessionId = data.session_id;
  renderStats(data.stats);
  renderScanSummary(data);
  await refreshFiles();
  await refreshStorage();
  await refreshPerformance();
  await refreshTextSummary();
  await refreshDuplicateSummary();
  await refreshVersionSummary();
  await refreshSearchIndexSummary();
  await refreshRiskSummary();

  await refreshRecommendations();
  updateWorkflow("scan", "done");
  workflowState.export = "waiting";
  renderWorkflow();
  setScanStatus(payload?.root_path ? `扫描完成：${payload.root_path}` : "演示数据集扫描完成", false, "success");
  return data;
}

async function scanDevice(deviceId) {
  const device = latestDevices.find((item) => item.id === deviceId);
  if (!device) {
    setActiveView("diagnostics");
    setDeviceStatus("没有找到这个设备，请点击“刷新设备”后重试。");
    return null;
  }
  selectedDevice = device;
  manualRootPathInput.value = device.root_path;
  exportTargetPathEl.value = `${device.root_path.replace(/[\\/]$/, "")}/MigrateMate`;
  return startScan({
    source_mode: "device",
    root_path: device.root_path,
    device_id: device.id,
  });
}

async function startRealScan() {
  setActiveView("diagnostics");
  setScanStatus("正在查找 SanDisk / 移动盘", true);
  try {
    await refreshDevices({ silent: true });
  } catch (error) {
    updateWorkflow("scan", "failed");
    setScanStatus(`刷新设备失败：${String(error)}`, false, "error");
    return;
  }

  const device =
    selectedDevice ||
    [...latestDevices].sort((left, right) => deviceRank(left) - deviceRank(right))[0];

  if (!device) {
    updateWorkflow("scan", "waiting");
    setScanStatus("未检测到移动盘。请确认 U 盘已挂载，或在下方输入 /Volumes/你的U盘卷名 后点击“输入路径扫描”。", false, "warning");
    manualRootPathInput.focus();
    return;
  }

  setScanStatus(`已选择设备：${device.name}，准备扫描`, true);
  selectDevice(device.id);
  await scanDevice(device.id);
}

async function scanManualPath() {
  const rootPath = manualRootPathInput.value.trim();
  if (!rootPath) {
    setDeviceStatus("请输入 U 盘或文件夹路径。");
    return;
  }
  selectedDevice = {
    id: "manual-path",
    name: rootPath.split(/[\\/]/).filter(Boolean).pop() || "Manual Path",
    root_path: rootPath,
  };
  exportTargetPathEl.value = `${rootPath.replace(/[\\/]$/, "")}/MigrateMate`;
  await startScan({
    source_mode: "path",
    root_path: rootPath,
    device_id: "manual-path",
  });
}

async function runFullAnalysis() {
  setActiveView("results");
  if (!sessionId) {
    await startRealScan();
    if (!sessionId) return;
  }
  await extractText();
  await analyzeDuplicates();
  await analyzeVersions();
  await analyzeRisks();
  await refreshRecommendations();
  setActiveView("export");
}

function renderScanSummary(data) {
  const extensions = Object.entries(data.stats.extension_counts)
    .map(([name, count]) => `<li>${name}: ${count}</li>`)
    .join("");
  const roots = Object.entries(data.stats.source_root_counts)
    .map(([name, count]) => `<li>${name}: ${count}</li>`)
    .join("");

  scanSummaryEl.innerHTML = `
    <article class="dataset-card">
      <span>session</span>
      <code>${data.session_id}</code>
    </article>
    <article class="dataset-card">
      <span>扫描器</span>
      <code>${data.scanner_version}</code>
    </article>
    <article class="dataset-card wide">
      <span>扩展名统计</span>
      <ul>${extensions}</ul>
    </article>
    <article class="dataset-card wide">
      <span>来源目录统计</span>
      <ul>${roots}</ul>
    </article>
    <article class="dataset-card full">
      <span>Day15 增量扫描</span>
      <p>耗时 ${data.stats.performance?.elapsed_ms || 0} ms；复用 ${data.stats.performance?.reused_fingerprints || 0} 个指纹；新增 ${data.stats.performance?.new_files || 0} 个，变化 ${data.stats.performance?.changed_files || 0} 个，删除 ${data.stats.performance?.removed_files || 0} 个。</p>
    </article>
  `;
}

async function refreshFiles() {
  const res = await fetch(`${API}/files?session_id=${sessionId || ""}`);
  const data = await res.json();
  scanFilesEl.innerHTML = `
    <div class="table-head">
      <span>路径</span>
      <span>大小</span>
      <span>文本状态</span>
      <span>sha256</span>
    </div>
    ${data.files
      .slice(0, 16)
      .map(
        (item) => `
          <div class="table-row">
            <code>${item.path}</code>
            <span>${formatBytes(item.size_bytes)}</span>
            <span>${item.text_status} / ${item.scan_status || "new"}</span>
            <span>${item.sha256.slice(0, 12)}...</span>
          </div>
        `
      )
      .join("")}
  `;
}

async function search() {
  const q = document.querySelector("#query").value;
  setSearchStatus("正在检索，请稍等");
  resultsEl.innerHTML = renderBusy("正在检索");
  try {
    const res = await fetch(`${API}/search?q=${encodeURIComponent(q)}&session_id=${sessionId || ""}`);
    const data = await res.json();
    const resultRows = (data.results || [])
      .map(
        (item) => `
          <article class="row">
            <strong>${item.path}</strong>
            <span>score ${item.score} / ${item.source || "unknown"}</span>
            <p>${item.reason}</p>
            <p>${item.snippet || ""}</p>
          </article>
        `
      )
      .join("");
    resultsEl.innerHTML =
      resultRows ||
      `<article class="row"><strong>${data.status || "not_started"}</strong><p>${data.error_message || "暂无搜索结果。"}</p></article>`;
    await refreshSearchIndexSummary();
  } finally {
    setSearchStatus("");
  }
}

async function exportPlan() {
  const accepted = latestRecommendations.filter((item) => recommendationDecisions[item.id] === "accepted");
  setActiveView("export");
  updateWorkflow("export", "running");
  exportEl.innerHTML = renderBusy("正在执行真实导出");
  exportEl.scrollIntoView({ behavior: "smooth", block: "start" });

  let data;
  try {
    const healthRes = await fetch(`${API}/health`);
    const health = await healthRes.json();
    const supportsRealExport = /day1[3-9]/.test(health.version || "");
    if (!supportsRealExport) {
      exportEl.innerHTML = `
        <article class="row high">
          <strong>后端服务版本过旧</strong>
          <span>${health.version || "unknown"}</span>
          <p>当前后端不是 Day13/Day14 导出执行版本。请停止旧的 <code>make dev</code> 进程，重新启动后再执行真实导出。</p>
        </article>
      `;
      updateWorkflow("export", "failed");
      return;
    }
    const res = await fetch(`${API}/export?session_id=${sessionId || ""}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: sessionId,
        accepted_recommendation_ids: accepted.map((item) => item.id),
        export_mode: exportModeEl?.value || "local_preview",
        export_target_path: exportTargetPathEl?.value || undefined,
      }),
    });
    data = await res.json();
    if (!res.ok) {
      data = {
        ...data,
        status: "failed",
        error_message: data.error_message || `HTTP ${res.status}`,
      };
    }
  } catch (error) {
    data = {
      status: "failed",
      error_code: "request_failed",
      error_message: String(error),
      export_root: "",
      tree: [],
      sample_items: [],
      skipped_items: [],
    };
  }

  if (data.status === "waiting_for_confirmation") {
    exportEl.innerHTML = `
      <article class="row medium">
        <strong>还没有采纳建议</strong>
        <span>waiting_for_confirmation</span>
        <p>请先点击“全部采纳”，或在单张建议卡中点击“采纳”，然后再执行真实导出。</p>
      </article>
    `;
    updateWorkflow("export", "waiting");
    return;
  }

  if (data.status === "planned") {
    exportEl.innerHTML = `
      <article class="row high">
        <strong>后端仍是旧版导出接口</strong>
        <span>legacy_export_mock</span>
        <p>当前 API 返回了旧 mock 导出计划：<code>${data.export_root || "unknown"}</code>。请停止旧的 <code>make dev</code> 进程，重新启动后再执行真实导出。</p>
      </article>
    `;
    updateWorkflow("export", "failed");
    return;
  }

  if (data.status === "failed" || data.error_code) {
    exportEl.innerHTML = `
      <article class="row high">
        <strong>导出请求失败</strong>
        <span>${data.error_code || data.status}</span>
        <p>${data.error_message || "请确认后端服务已重启到 Day14 版本。"}</p>
      </article>
    `;
    updateWorkflow("export", "failed");
    return;
  }

  const copied = (data.sample_items || [])
    .map(
      (item) => `
        <article class="row">
          <strong>${item.source_path}</strong>
          <span>${item.action} / ${item.risk_level}</span>
          <p>导出到 <code>${item.target_path}</code></p>
        </article>
      `
    )
    .join("");
  const skipped = (data.skipped_items || [])
    .map(
      (item) => `
        <article class="row">
          <strong>${item.source_path}</strong>
          <span>${item.action}</span>
          <p>${item.reason}</p>
        </article>
      `
    )
    .join("");
  exportEl.innerHTML = `
    <p>状态：<strong>${data.status}</strong></p>
    <p>目标目录：<code>${data.export_root}</code></p>
    <p>复制文件：<strong>${data.copied_file_count || 0}</strong> 个；跳过/待处理：<strong>${data.skipped_file_count || 0}</strong> 个</p>
    <p>清单：<code>${data.migration_list_path || "未生成"}</code>；manifest：<code>${data.manifest_path || "未生成"}</code></p>
    <p>已采纳建议：<strong>${accepted.length}</strong> 张</p>
    <div class="list">${
      accepted
        .map(
          (item) => `
            <article class="row accepted">
              <strong>${item.title}</strong>
              <span>${item.type} / ${item.priority}</span>
              <p>${item.action}</p>
            </article>
          `
        )
        .join("") || "<p>还没有采纳建议。先在 Day 12 建议卡里点击“采纳”。</p>"
    }</div>
    <article class="dataset-card full">
      <span>导出目录预览</span>
      <ul>${(data.tree || []).slice(0, 24).map((item) => `<li>${item}</li>`).join("") || "<li>暂无</li>"}</ul>
    </article>
    <article class="dataset-card full">
      <span>样例复制文件</span>
      <div class="list">${copied || "<p>暂无复制文件。</p>"}</div>
    </article>
    <article class="dataset-card full">
      <span>跳过/待处理文件</span>
      <div class="list">${skipped || "<p>暂无跳过文件。</p>"}</div>
    </article>
  `;
  updateWorkflow("export", data.status === "completed" ? "done" : "waiting");
  exportEl.scrollIntoView({ behavior: "smooth", block: "start" });
}

markBoot("绑定按钮事件");
bindClick(startScanBtn, () => withButtonBusy(startScanBtn, "扫描中", startRealScan));
bindClick(refreshScanBtn, () => withButtonBusy(refreshScanBtn, "刷新中", startScan));
bindClick(refreshStorageBtn, () => withButtonBusy(refreshStorageBtn, "刷新中", refreshStorage));
bindClick(refreshPerformanceBtn, () =>
  withButtonBusy(refreshPerformanceBtn, "刷新中", refreshPerformance)
);
bindClick(prewarmCacheBtn, () => withButtonBusy(prewarmCacheBtn, "预热中", prewarmCache));
bindClick(extractTextBtn, () => withButtonBusy(extractTextBtn, "抽取中", extractText));
bindClick(analyzeDuplicatesBtn, () =>
  withButtonBusy(analyzeDuplicatesBtn, "分析中", analyzeDuplicates)
);
bindClick(analyzeVersionsBtn, () =>
  withButtonBusy(analyzeVersionsBtn, "分析中", analyzeVersions)
);
bindClick(analyzeRisksBtn, () => withButtonBusy(analyzeRisksBtn, "分析中", analyzeRisks));
bindClick(buildSearchIndexBtn, () =>
  withButtonBusy(buildSearchIndexBtn, "构建中", buildSearchIndex)
);
bindClick(searchBtn, () => withButtonBusy(searchBtn, "检索中", search));
bindClick(exportBtn, () => withButtonBusy(exportBtn, "生成中", exportPlan));
bindClick(refreshDatasetBtn, () =>
  withButtonBusy(refreshDatasetBtn, "刷新中", refreshDataset)
);
bindClick(refreshDevicesBtn, () => withButtonBusy(refreshDevicesBtn, "刷新中", refreshDevices));
bindClick(scanManualPathBtn, () => withButtonBusy(scanManualPathBtn, "扫描中", scanManualPath));
bindClick(runAnalysisBtn, () => withButtonBusy(runAnalysisBtn, "分析中", runFullAnalysis));
bindClick(acceptAllBtn, acceptAllRecommendations);
viewTabs.forEach((tab) => {
  bindClick(tab, () => setActiveView(tab.dataset.viewTarget));
});
bindClick(recsEl, (event) => {
  const button = event.target.closest("[data-rec-action]");
  if (!button) return;
  setRecommendationDecision(button.dataset.recId, button.dataset.recAction);
});
bindClick(deviceEl, (event) => {
  const button = event.target.closest("[data-device-action]");
  if (!button) return;
  const action = button.dataset.deviceAction;
  const deviceId = button.dataset.deviceId;
  if (action === "select") selectDevice(deviceId);
  if (action === "scan") withButtonBusy(button, "扫描中", () => scanDevice(deviceId));
});

markBoot("渲染迁移流程");
renderWorkflow();
setScanStatus(isTauri ? "桌面壳已加载，点击“开始真实扫描”会查找并扫描 U 盘。" : "Web 模式已加载。", false);
window.__MIGRATEMATE_APP_READY = true;
markBoot("初始化完成");
refreshDataset();
refreshDevices({ silent: true });
refreshStorage();
refreshPerformance();
refreshTextSummary();
refreshDuplicateSummary();
refreshVersionSummary();
refreshSearchIndexSummary();
refreshRiskSummary();
refreshRecommendations();
if (isTauri) {
  setActiveView("diagnostics");
  setDeviceStatus("桌面模式已启用，正在监听移动盘变化。");
  window.setInterval(() => refreshDevices({ silent: true }), 2000);
} else {
  startScan();
}
