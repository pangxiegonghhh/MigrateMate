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
const aiReviewStatusEl = document.querySelector("#aiReviewStatus");
const deepReviewDialog = document.querySelector("#deepReviewDialog");
const deepReviewTitleEl = document.querySelector("#deepReviewTitle");
const deepReviewStatusEl = document.querySelector("#deepReviewStatus");
const deepReviewPreviewEl = document.querySelector("#deepReviewPreview");
const deepReviewSampleCountEl = document.querySelector("#deepReviewSampleCount");
const confirmDeepReviewBtn = document.querySelector("#confirmDeepReview");
const cancelDeepReviewBtn = document.querySelector("#cancelDeepReview");
const closeDeepReviewBtn = document.querySelector("#closeDeepReview");
const directoryPlanDialog = document.querySelector("#directoryPlanDialog");
const directoryPlanStatusEl = document.querySelector("#directoryPlanStatus");
const directoryPlanPreviewEl = document.querySelector("#directoryPlanPreview");
const confirmDirectoryPlanBtn = document.querySelector("#confirmDirectoryPlan");
const cancelDirectoryPlanBtn = document.querySelector("#cancelDirectoryPlan");
const closeDirectoryPlanBtn = document.querySelector("#closeDirectoryPlan");
const aiProviderEl = document.querySelector("#aiProviderSummary");
const aiReviewSummaryEl = document.querySelector("#aiReviewSummary");
const preflightRootPathEl = document.querySelector("#preflightRootPath");
const preflightQueryEl = document.querySelector("#preflightQuery");
const preflightResultsEl = document.querySelector("#preflightResults");
const locateQueryEl = document.querySelector("#locateQuery");
const locateResultsEl = document.querySelector("#locateResults");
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
const preflightSearchBtn = document.querySelector("#preflightSearch");
const searchBtn = document.querySelector("#search");
const locateTargetBtn = document.querySelector("#locateTarget");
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
const reviewWithAiBtn = document.querySelector("#reviewWithAi");
const aiProviderSelect = document.querySelector("#aiProviderSelect");
const testAiProviderBtn = document.querySelector("#testAiProvider");
const workflowEl = document.querySelector("#workflow");
const viewPanels = document.querySelectorAll("[data-view]");

markBoot("初始化状态变量");
const recommendationDecisions = {};
let latestRecommendations = [];
let latestRecommendationPayload = null;
let latestAiReviewPayload = null;
let latestAiReviewByRecId = {};
let latestAiProviders = [];
let aiReviewPollTimer = null;
let latestDeepReviewByRecId = {};
let activeDeepReviewPreview = null;
let activeDeepReviewId = null;
let deepReviewPollTimer = null;
let latestDirectoryPlan = null;
let activeDirectoryPlanPreview = null;
let latestDevices = [];
let selectedDevice = null;
let previousDeviceIds = new Set();
const overviewMetrics = {
  fileCount: 0,
  duplicateFiles: 0,
  versionConflicts: 0,
  highRisk: 0,
  recommendations: 0,
};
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

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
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

function setAiReviewStatus(message, busy = false, level = "info", progress = null) {
  if (!aiReviewStatusEl) return;
  if (!message) {
    aiReviewStatusEl.hidden = true;
    aiReviewStatusEl.innerHTML = "";
    aiReviewStatusEl.className = "status-strip ai-status";
    return;
  }
  aiReviewStatusEl.hidden = false;
  const percent = Math.max(0, Math.min(Number(progress?.percent || 0), 100));
  aiReviewStatusEl.className = `status-strip ai-status ${level}${progress ? " has-progress" : ""}`;
  aiReviewStatusEl.innerHTML = `
    <div class="ai-status-line">
      ${busy ? '<span class="spinner" aria-hidden="true"></span>' : ""}
      <strong>${message}</strong>
      ${progress ? `<span>${progress.completed}/${progress.total}</span>` : ""}
    </div>
    ${
      progress
        ? `<div class="ai-progress" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}">
             <span style="width: ${percent}%"></span>
           </div>`
        : ""
    }
  `;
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

function renderOverviewStats() {
  if (!statsEl) return;
  statsEl.innerHTML = [
    statCard("总文件", overviewMetrics.fileCount),
    statCard("重复文件", overviewMetrics.duplicateFiles),
    statCard("版本冲突", overviewMetrics.versionConflicts),
    statCard("高风险", overviewMetrics.highRisk),
    statCard("建议项", overviewMetrics.recommendations),
  ].join("");
}

function renderStats(stats) {
  overviewMetrics.fileCount = stats.file_count || 0;
  renderOverviewStats();
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function setActiveView(viewName) {
  const panel = [...viewPanels].find((item) => item.dataset.view === viewName);
  if (panel) {
    panel.scrollIntoView({ behavior: "smooth", block: "start" });
  } else {
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
}

function updateWorkflow(step, status) {
  workflowState[step] = status;
  renderWorkflow();
}

function renderWorkflow() {
  if (!workflowEl) return;
  const labels = [
    ["scan", "扫描文件"],
    ["text", "读取内容"],
    ["duplicates", "查找重复"],
    ["versions", "整理版本"],
    ["risks", "检查风险"],
    ["export", "生成导出"],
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
  overviewMetrics.recommendations = summary?.total || items.length || 0;
  renderOverviewStats();
  const acceptedCount = items.filter((item) => recommendationDecisions[item.id] === "accepted").length;
  const rejectedCount = items.filter((item) => recommendationDecisions[item.id] === "rejected").length;
  const typeLabels = {
    cleanup_duplicates: "重复清理",
    review_near_duplicates: "近重图片",
    keep_latest: "版本决策",
    isolate_risk: "风险隔离",
    rebuild_tree: "目录重构",
    manual_review: "人工复核",
  };
  const priorityLabels = {
    critical: "最高优先级",
    high: "高优先级",
    medium: "中优先级",
    low: "低优先级",
  };
  const cards = items
    .map((item) => {
      const decision = recommendationDecisions[item.id] || item.status || "pending";
      const decisionLabels = {
        accepted: "已采纳",
        pending: "待确认",
        rejected: "已忽略",
      };
      const evidenceCount = item.evidence?.length || 0;
      const aiReview = latestAiReviewByRecId[item.id];
      const localJudgment = item.action || item.title || "等待本地判断";
      const modelReview = aiReview?.model_review || "未复核";
      const modelRationale = aiReview?.model_rationale;
      const reviewClass = aiReview ? "reviewed" : "pending";
      const deepReview = latestDeepReviewByRecId[item.id];
      const deepStatus = deepReview?.status || "not_started";
      const deepReviewText =
        deepStatus === "completed"
          ? `${deepReview.deep_review}。${deepReview.deep_rationale || ""} ${deepReview.coverage_notice || ""}${
              deepReview.actual_cost ? ` 实际费用约 ¥${Number(deepReview.actual_cost).toFixed(4)}` : ""
            }`
          : deepStatus === "failed"
          ? `失败：${deepReview.error_message || "未知错误"}`
          : deepStatus === "calling_model"
          ? `模型正在分析脱敏片段（${deepReview.completed_batches || 0}/${deepReview.batch_count || 1} 批）`
          : deepStatus === "preparing_context"
          ? "正在准备抽样文件和脱敏片段"
          : "未执行";
      const deepReviewClass =
        deepStatus === "completed" ? "completed" : deepStatus === "failed" ? "failed" : "pending";
      const deepUnsupported = item.type === "review_near_duplicates";
      const deepRecommended = aiReview?.model_action === "deep_review" || aiReview?.model_review === "建议深度复核";
      const directoryPlanReady = item.type === "rebuild_tree" && latestDirectoryPlan?.status === "completed";
      const directoryPlanText = directoryPlanReady
        ? `已生成 ${latestDirectoryPlan.tree?.length || 0} 个智能目录，${latestDirectoryPlan.items?.length || 0} 个文件映射。${latestDirectoryPlan.rationale || ""}`
        : item.type === "rebuild_tree"
        ? "未生成，导出会使用旧规则目录。"
        : "";
      return `
        <article class="card ${item.priority} ${decision}" data-rec-id="${item.id}">
          <div>
            <div class="card-topline">
              <span>${typeLabels[item.type] || item.type}</span>
              <b>${priorityLabels[item.priority] || item.priority}</b>
            </div>
            <h3>${item.title}</h3>
            <div class="judgment-lines">
              <p><b>本地判断：</b>${localJudgment}</p>
              <p class="model-review ${reviewClass}"><b>模型复核：</b>${modelReview}${modelRationale ? `。${modelRationale}` : ""}</p>
              <p class="deep-review-line ${deepReviewClass}"><b>深度复核：</b>${deepReviewText}</p>
              ${item.type === "rebuild_tree" ? `<p class="deep-review-line ${directoryPlanReady ? "completed" : "pending"}"><b>智能目录：</b>${directoryPlanText}</p>` : ""}
            </div>
            <div class="rec-actions">
              <button type="button" class="rec-confirm" data-rec-action="accepted" data-rec-id="${item.id}">采纳</button>
              <button type="button" class="rec-hold" data-rec-action="pending" data-rec-id="${item.id}">暂缓</button>
              <button type="button" class="rec-reject" data-rec-action="rejected" data-rec-id="${item.id}">忽略</button>
              <button
                type="button"
                class="deep-review-button ${deepRecommended ? "recommended" : ""}"
                data-deep-review-id="${item.id}"
                ${deepUnsupported || ["preparing_context", "calling_model"].includes(deepStatus) ? "disabled" : ""}
                title="${deepUnsupported ? "当前模型不能直接查看图片，等待接入视觉模型" : "查看抽样范围并确认深度复核"}"
              >${deepUnsupported ? "暂不支持图片深度复核" : deepStatus === "completed" ? "重新深度复核" : "深度复核"}</button>
              ${
                item.type === "rebuild_tree"
                  ? `<button type="button" class="directory-plan-button ${directoryPlanReady ? "recommended" : ""}" data-directory-plan="1">${
                      directoryPlanReady ? "查看智能目录规划" : "生成智能目录规划"
                    }</button>`
                  : ""
              }
              <span class="decision-pill ${decision}">${decisionLabels[decision] || decision}</span>
            </div>
          </div>
          <div class="card-metric">
            <span>关联项</span>
            <strong>${evidenceCount || "-"}</strong>
            <code>${item.target_path}</code>
          </div>
        </article>
      `;
    })
    .join("");
  recsEl.innerHTML =
    (cards ||
      `<article class="row"><strong>等待分析输入</strong><p>先完成重复、版本和风险分析，系统会生成可确认的迁移建议。</p></article>`);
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
  await refreshAiReviewSummary({ silent: true });
  await refreshDeepReviewSummary({ silent: true });
  await refreshDirectoryPlanSummary({ silent: true });
}

function renderAiReviewSummary(data) {
  latestAiReviewPayload = data;
  latestAiReviewByRecId = {};
  (data.results || []).forEach((item) => {
    latestAiReviewByRecId[item.recommendation_id] = item;
  });
  if (data.status === "completed") {
    const notice = data.switched_provider_notice || "AI 复核完成";
    setAiReviewStatus(notice, false, data.switched_provider_notice ? "warning" : "success");
  } else if (data.status === "running") {
    const completed = Number(data.reviewed_count || data.results?.length || 0);
    const total = Number(data.total_count || 0);
    const current = data.current_item ? `，正在复核：${data.current_item}` : "";
    setAiReviewStatus(
      `AI 复核中，已完成 ${completed}/${total}${current}`,
      true,
      "info",
      {
        completed,
        total,
        percent: total ? Math.round((completed / total) * 100) : 0,
      }
    );
    scheduleAiReviewPolling();
  } else if (data.status === "paid_confirmation_required") {
    setAiReviewStatus("免费/试用模型额度不可用，未自动进入付费模型。", false, "warning");
  } else if (data.status === "failed") {
    const completed = Number(data.reviewed_count || data.results?.length || 0);
    const total = Number(data.total_count || 0);
    setAiReviewStatus(
      `AI 复核失败，已完成 ${completed}/${total}：${data.error_message || "未知错误"}`,
      false,
      "error"
    );
  } else if (!data.results?.length) {
    setAiReviewStatus("本地判断完成，等待 AI 复核。", false, "info");
  }
  if (aiReviewSummaryEl) {
    const rows = (data.results || [])
      .slice(0, 8)
      .map(
        (item) => `
          <article class="row">
            <strong>${item.recommendation_id}</strong>
            <p>本地判断：${item.local_judgment}</p>
            <p>模型复核：${item.model_review}</p>
            ${item.model_rationale ? `<p>说明：${item.model_rationale}</p>` : ""}
          </article>
        `
      )
      .join("");
    aiReviewSummaryEl.innerHTML =
      rows ||
      `<article class="row"><strong>${data.status || "not_started"}</strong><p>${data.error_message || "尚未执行 AI 复核。"}</p></article>`;
  }
  renderRecommendations(latestRecommendationPayload || { recommendations: latestRecommendations });
}

function scheduleAiReviewPolling() {
  if (aiReviewPollTimer || !sessionId) return;
  aiReviewPollTimer = window.setTimeout(async () => {
    aiReviewPollTimer = null;
    const data = await refreshAiReviewSummary({ silent: true });
    if (data?.status === "running") scheduleAiReviewPolling();
  }, 1000);
}

function renderAiProviders(data) {
  latestAiProviders = data.providers || [];
  if (aiProviderSelect) {
    const selected = aiProviderSelect.value;
    const defaultProvider = latestAiProviders.find((provider) => provider.default);
    aiProviderSelect.innerHTML = [
      `<option value="">自动选择免费/试用模型</option>`,
      ...latestAiProviders.map((provider) => {
        const tierLabel = provider.paid ? "付费" : "免费/试用";
        const configuredLabel = provider.configured ? "已配置" : "未配置";
        return `<option value="${provider.id}">${provider.name} · ${tierLabel} · ${configuredLabel}</option>`;
      }),
    ].join("");
    if ([...aiProviderSelect.options].some((option) => option.value === selected)) {
      aiProviderSelect.value = selected;
    } else if (defaultProvider) {
      aiProviderSelect.value = defaultProvider.id;
    }
  }
  if (!aiProviderEl) return;
  aiProviderEl.innerHTML = (data.providers || [])
    .map(
      (provider) => `
        <article class="dataset-card">
          <span>${provider.tier === "paid" ? "付费模型" : "免费/试用"}</span>
          <strong>${provider.name}</strong>
          <p>${provider.configured ? "已配置" : "未配置"} · ${provider.quota_label || "额度状态未知"}</p>
        </article>
      `
    )
    .join("");
}

async function refreshAiProviders() {
  const data = await fetchJson(`${API}/ai/providers`);
  renderAiProviders(data);
  return data;
}

async function refreshAiReviewSummary(options = {}) {
  if (!sessionId) {
    renderAiReviewSummary({ status: "not_started", results: [] });
    return null;
  }
  try {
    const data = await fetchJson(`${API}/ai/reviews/summary?session_id=${sessionId}`);
    renderAiReviewSummary(data);
    return data;
  } catch (error) {
    if (!options.silent) setAiReviewStatus(`复核状态读取失败：${error.message}`, false, "error");
    return null;
  }
}

async function runAiReview() {
  if (!sessionId) {
    setAiReviewStatus("请先完成扫描和本地分析，再执行 AI 复核。", false, "warning");
    return;
  }
  const providerId = aiProviderSelect?.value || "";
  const selectedProvider = latestAiProviders.find((provider) => provider.id === providerId);
  const allowPaid = Boolean(
    selectedProvider?.paid &&
      window.confirm("当前选择的是付费模型。免费/试用模型不可用时才建议继续，确认本次复核允许调用付费模型吗？")
  );
  if (selectedProvider?.paid && !allowPaid) {
    setAiReviewStatus("已取消付费模型复核，请切换免费/试用模型。", false, "warning");
    return;
  }
  renderAiReviewSummary({
    status: "running",
    reviewed_count: 0,
    total_count: latestRecommendations.length,
    current_item: "准备复核任务",
    results: [],
  });
  const body = {
    provider_id: providerId || undefined,
    allow_paid: allowPaid,
  };
  const data = await fetchJson(
    `${API}/ai/reviews/run?session_id=${sessionId}`,
    { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
    20 * 60 * 1000
  );
  renderAiReviewSummary(data);
  await refreshAiProviders();
}

async function testAiProvider() {
  const providerId = aiProviderSelect?.value || undefined;
  const data = await fetchJson(`${API}/ai/providers/test`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ provider_id: providerId }),
  });
  setAiReviewStatus(data.message || "模型连接测试完成", false, data.ok ? "success" : "warning");
  await refreshAiProviders();
}

function setDeepReviewStatus(message, level = "info", busy = false) {
  if (!deepReviewStatusEl) return;
  deepReviewStatusEl.hidden = !message;
  deepReviewStatusEl.className = `status-strip ${level}`;
  deepReviewStatusEl.innerHTML = message
    ? `${busy ? '<span class="spinner" aria-hidden="true"></span>' : ""}<strong>${escapeHtml(message)}</strong>`
    : "";
}

function renderDeepReviewPreview(preview) {
  activeDeepReviewPreview = preview;
  if (deepReviewTitleEl) deepReviewTitleEl.textContent = preview.recommendation?.title || "深度复核";
  if (!deepReviewPreviewEl) return;
  const provider = preview.provider || {};
  const pricingAvailable = preview.provider?.id === "deepseek_v4_pro";
  const estimatedCost = pricingAvailable
    ? `¥${Number(preview.estimated_cost_min || 0).toFixed(4)}–¥${Number(
        preview.estimated_cost_max || 0
      ).toFixed(4)}`
    : "暂不可估";
  const files = (preview.files || [])
    .map((file) => {
      const segments = (file.segments || [])
        .map((segment, index) => `<p class="deep-segment"><b>片段 ${index + 1}</b><br>${escapeHtml(segment)}</p>`)
        .join("");
      return `
        <details>
          <summary>${escapeHtml(file.path)}</summary>
          <p>${escapeHtml(file.extension)} · ${file.size_bytes} bytes · 风险级别 ${escapeHtml(file.risk_level)}</p>
          ${segments || '<p class="deep-segment">该文件没有可发送的文本片段，仅发送文件元信息。</p>'}
        </details>
      `;
    })
    .join("");
  deepReviewPreviewEl.innerHTML = `
    <div class="deep-preview-summary">
      <div><span>使用模型</span><strong>${escapeHtml(provider.name || "自动选择")}</strong></div>
      <div><span>调用属性</span><strong>${provider.paid ? "付费模型" : "免费/试用"}</strong></div>
      <div><span>抽样文件</span><strong>${preview.sampled_file_count}/${preview.total_file_count}</strong></div>
      <div><span>脱敏片段</span><strong>${preview.segment_count} 段</strong></div>
      <div><span>预计请求</span><strong>${preview.batch_count} 批</strong></div>
      <div><span>预估费用</span><strong>${estimatedCost}</strong></div>
    </div>
    ${
      preview.full_coverage
        ? `<p class="deep-full-warning"><b>全量模式：</b>将分 ${preview.batch_count} 批覆盖全部 ${preview.total_file_count} 个关联文件，并在最后汇总结论。耗时和实际费用会明显增加。</p>`
        : ""
    }
    <p class="deep-privacy-note">${escapeHtml(preview.privacy_notice)}</p>
    <p class="deep-privacy-note"><b>${escapeHtml(preview.coverage_notice)}</b></p>
    <p class="deep-privacy-note">${escapeHtml(preview.pricing_basis || "")}。最终费用以 API 返回的实际 token 用量为准。</p>
    ${
      preview.sampled_file_count > preview.preview_file_count
        ? `<p class="deep-privacy-note">下方仅预览前 ${preview.preview_file_count} 个文件；确认后会按所选范围处理 ${preview.sampled_file_count} 个文件。</p>`
        : ""
    }
    <div class="deep-file-list">${files || "<p>没有可供深度复核的关联文件。</p>"}</div>
  `;
  if (confirmDeepReviewBtn) {
    confirmDeepReviewBtn.disabled = !preview.supported || !preview.sampled_file_count;
    confirmDeepReviewBtn.textContent = provider.paid
      ? `${pricingAvailable ? `预计 ${estimatedCost}，` : ""}确认调用付费模型`
      : "确认上传脱敏片段并开始复核";
  }
}

async function refreshDeepReviewSummary(options = {}) {
  if (!sessionId) return null;
  try {
    const data = await fetchJson(`${API}/ai/reviews/deep/summary?session_id=${sessionId}`);
    latestDeepReviewByRecId = {};
    (data.results || []).forEach((item) => {
      latestDeepReviewByRecId[item.recommendation_id] = item;
      if (["preparing_context", "calling_model"].includes(item.status)) {
        scheduleDeepReviewPolling(item.recommendation_id);
      }
    });
    renderRecommendations(latestRecommendationPayload || { recommendations: latestRecommendations });
    return data;
  } catch (error) {
    if (!options.silent) setAppStatus(`深度复核状态读取失败：${error.message}`, false, "error");
    return null;
  }
}

async function openDeepReview(recommendationId) {
  activeDeepReviewId = recommendationId;
  const providerId = aiProviderSelect?.value || "";
  setDeepReviewStatus("正在准备抽样范围和脱敏预览", "info", true);
  if (deepReviewPreviewEl) deepReviewPreviewEl.innerHTML = "";
  if (confirmDeepReviewBtn) confirmDeepReviewBtn.disabled = true;
  if (deepReviewDialog && !deepReviewDialog.open) deepReviewDialog.showModal();
  const params = new URLSearchParams({
    session_id: sessionId || "",
    recommendation_id: recommendationId,
    requested_file_count: deepReviewSampleCountEl?.value || "10",
  });
  if (providerId) params.set("provider_id", providerId);
  try {
    const preview = await fetchJson(`${API}/ai/reviews/deep/preview?${params.toString()}`, {}, 30000);
    if (!preview.supported) {
      setDeepReviewStatus(preview.error_message || "当前建议不支持深度复核", "warning");
      return;
    }
    renderDeepReviewPreview(preview);
    setDeepReviewStatus("请检查抽样文件和脱敏片段，确认后才会调用模型。", "warning");
  } catch (error) {
    setDeepReviewStatus(`预览生成失败：${error.message}`, "error");
  }
}

function scheduleDeepReviewPolling(recommendationId) {
  if (deepReviewPollTimer || !sessionId || !recommendationId) return;
  deepReviewPollTimer = window.setTimeout(async () => {
    deepReviewPollTimer = null;
    try {
      const data = await fetchJson(
        `${API}/ai/reviews/deep/summary?session_id=${sessionId}&recommendation_id=${recommendationId}`
      );
      latestDeepReviewByRecId[recommendationId] = data;
      renderRecommendations(latestRecommendationPayload || { recommendations: latestRecommendations });
      if (["preparing_context", "calling_model"].includes(data.status)) {
        setDeepReviewStatus(
          data.status === "preparing_context"
            ? "正在准备脱敏上下文"
            : `模型正在深度分析，第 ${data.completed_batches || 0}/${data.batch_count || 1} 批`,
          "info",
          true
        );
        scheduleDeepReviewPolling(recommendationId);
      }
    } catch (_error) {
      scheduleDeepReviewPolling(recommendationId);
    }
  }, 800);
}

async function confirmDeepReview() {
  const preview = activeDeepReviewPreview;
  if (!preview?.recommendation_id) return;
  const providerId = aiProviderSelect?.value || preview.provider?.id || "";
  setButtonBusy(confirmDeepReviewBtn, true, "深度复核中");
  setDeepReviewStatus("正在准备脱敏上下文", "info", true);
  scheduleDeepReviewPolling(preview.recommendation_id);
  try {
    const data = await fetchJson(
      `${API}/ai/reviews/deep/run?session_id=${sessionId}&recommendation_id=${preview.recommendation_id}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: sessionId,
          recommendation_id: preview.recommendation_id,
          provider_id: providerId || undefined,
          allow_paid: Boolean(preview.provider?.paid),
          confirmed: true,
          requested_file_count: preview.requested_file_count,
        }),
      },
      preview.full_coverage ? 2 * 60 * 60 * 1000 : 10 * 60 * 1000
    );
    latestDeepReviewByRecId[preview.recommendation_id] = data;
    renderRecommendations(latestRecommendationPayload || { recommendations: latestRecommendations });
    if (data.status === "completed") {
      setDeepReviewStatus(
        `${data.deep_review}：${data.deep_rationale || ""} ${data.coverage_notice || ""} 实际费用约 ¥${Number(
          data.actual_cost || 0
        ).toFixed(4)}`,
        "success"
      );
    } else {
      setDeepReviewStatus(data.error_message || "深度复核未完成", "error");
    }
  } catch (error) {
    setDeepReviewStatus(`深度复核失败：${error.message}`, "error");
  } finally {
    setButtonBusy(confirmDeepReviewBtn, false);
    await refreshDeepReviewSummary({ silent: true });
  }
}

function closeDeepReviewDialog() {
  deepReviewDialog?.close();
  activeDeepReviewPreview = null;
  activeDeepReviewId = null;
}

async function changeDeepReviewSampleCount() {
  if (!activeDeepReviewId) return;
  await openDeepReview(activeDeepReviewId);
}

function setDirectoryPlanStatus(message, level = "info", busy = false) {
  if (!directoryPlanStatusEl) return;
  directoryPlanStatusEl.hidden = !message;
  directoryPlanStatusEl.className = `status-strip ${level}`;
  directoryPlanStatusEl.innerHTML = message
    ? `${busy ? '<span class="spinner" aria-hidden="true"></span>' : ""}<strong>${escapeHtml(message)}</strong>`
    : "";
}

function renderDirectoryPlanPreview(preview) {
  activeDirectoryPlanPreview = preview;
  if (!directoryPlanPreviewEl) return;
  const provider = preview.provider || {};
  const pricingAvailable = provider.id === "deepseek_v4_pro";
  const estimatedCost = pricingAvailable
    ? `¥${Number(preview.estimated_cost_min || 0).toFixed(4)}–¥${Number(
        preview.estimated_cost_max || 0
      ).toFixed(4)}`
    : "暂不可估";
  const samples = (preview.sample_files || [])
    .map(
      (item) => `
        <article class="row">
          <strong>${escapeHtml(item.source_path)}</strong>
          <span>${escapeHtml(item.extension)} / ${escapeHtml(item.risk_level)}</span>
          <p>${escapeHtml(item.snippet || "仅发送文件元信息。")}</p>
        </article>
      `
    )
    .join("");
  directoryPlanPreviewEl.innerHTML = `
    <div class="deep-preview-summary">
      <div><span>使用模型</span><strong>${escapeHtml(provider.name || "自动选择")}</strong></div>
      <div><span>调用属性</span><strong>${provider.paid ? "付费模型" : "免费/试用"}</strong></div>
      <div><span>规划文件</span><strong>${preview.context_file_count}/${preview.total_file_count}</strong></div>
      <div><span>预估费用</span><strong>${estimatedCost}</strong></div>
    </div>
    <p class="deep-privacy-note">${escapeHtml(preview.privacy_notice || "")}</p>
    <p class="deep-privacy-note"><b>${escapeHtml(preview.coverage_notice || "")}</b></p>
    <p class="deep-privacy-note">${escapeHtml(preview.pricing_basis || "")}。最终费用以 API 返回的实际 token 用量为准。</p>
    <article class="dataset-card full">
      <span>将发送给模型的样本预览</span>
      <div class="list">${samples || "<p>暂无样本。</p>"}</div>
    </article>
  `;
  if (confirmDirectoryPlanBtn) {
    confirmDirectoryPlanBtn.disabled = !preview.supported;
    confirmDirectoryPlanBtn.textContent = provider.paid
      ? `${pricingAvailable ? `预计 ${estimatedCost}，` : ""}确认调用付费模型`
      : "确认并生成智能目录";
  }
}

function renderDirectoryPlanResult(plan) {
  latestDirectoryPlan = plan;
  if (!directoryPlanPreviewEl) return;
  const tree = (plan.tree || []).slice(0, 24).map((item) => `<li>${escapeHtml(item)}</li>`).join("");
  const items = (plan.items || [])
    .slice(0, 12)
    .map(
      (item) => `
        <article class="row">
          <strong>${escapeHtml(item.source_path)}</strong>
          <span>confidence ${Number(item.confidence || 0).toFixed(2)}</span>
          <p>规划到 <code>${escapeHtml(item.target_path)}</code></p>
          <p>${escapeHtml(item.reason || "")}</p>
        </article>
      `
    )
    .join("");
  directoryPlanPreviewEl.innerHTML = `
    <div class="deep-preview-summary">
      <div><span>状态</span><strong>${escapeHtml(plan.status)}</strong></div>
      <div><span>目录数</span><strong>${plan.tree?.length || 0}</strong></div>
      <div><span>文件映射</span><strong>${plan.items?.length || 0}</strong></div>
      <div><span>实际费用</span><strong>¥${Number(plan.actual_cost || 0).toFixed(4)}</strong></div>
    </div>
    <p class="deep-privacy-note">${escapeHtml(plan.rationale || "")}</p>
    <article class="dataset-card full">
      <span>智能目录树</span>
      <ul>${tree || "<li>暂无</li>"}</ul>
    </article>
    <article class="dataset-card full">
      <span>文件映射预览</span>
      <div class="list">${items || "<p>暂无映射。</p>"}</div>
    </article>
    <div class="dialog-actions">
      <button type="button" class="secondary-button" data-open-locate="1">查找整理后位置</button>
    </div>
  `;
  if (confirmDirectoryPlanBtn) {
    confirmDirectoryPlanBtn.disabled = false;
    confirmDirectoryPlanBtn.textContent = "重新生成智能目录";
  }
  renderRecommendations(latestRecommendationPayload || { recommendations: latestRecommendations });
}

function openLocateView(query = "") {
  directoryPlanDialog?.close();
  deepReviewDialog?.close();
  setActiveView("search");
  if (query && locateQueryEl) locateQueryEl.value = query;
  locateQueryEl?.focus();
  locateResultsEl?.scrollIntoView({ behavior: "smooth", block: "center" });
}

async function refreshDirectoryPlanSummary(options = {}) {
  if (!sessionId) return null;
  try {
    const plan = await fetchJson(`${API}/directory/plan/summary?session_id=${sessionId}`);
    latestDirectoryPlan = plan;
    renderRecommendations(latestRecommendationPayload || { recommendations: latestRecommendations });
    return plan;
  } catch (error) {
    if (!options.silent) setAppStatus(`智能目录状态读取失败：${error.message}`, false, "error");
    return null;
  }
}

async function openDirectoryPlan() {
  if (!sessionId) {
    setAppStatus("请先完成扫描和一键分析，再生成智能目录规划。", false, "warning");
    return;
  }
  const existing = await refreshDirectoryPlanSummary({ silent: true });
  if (existing?.status === "completed") {
    activeDirectoryPlanPreview = null;
    if (directoryPlanDialog && !directoryPlanDialog.open) directoryPlanDialog.showModal();
    renderDirectoryPlanResult(existing);
    setDirectoryPlanStatus("已显示上次生成的智能目录规划，不会再次调用模型。需要重算时点击“重新生成智能目录”。", "success");
    return;
  }
  await openDirectoryPlanPreview();
}

async function openDirectoryPlanPreview() {
  const providerId = aiProviderSelect?.value || "";
  setDirectoryPlanStatus("正在准备目录规划授权预览", "info", true);
  if (directoryPlanPreviewEl) directoryPlanPreviewEl.innerHTML = "";
  if (confirmDirectoryPlanBtn) confirmDirectoryPlanBtn.disabled = true;
  if (directoryPlanDialog && !directoryPlanDialog.open) directoryPlanDialog.showModal();
  const params = new URLSearchParams({ session_id: sessionId });
  if (providerId) params.set("provider_id", providerId);
  try {
    const preview = await fetchJson(`${API}/directory/plan/preview?${params.toString()}`, {}, 30000);
    if (!preview.supported) {
      setDirectoryPlanStatus(preview.error_message || "当前无法生成智能目录规划", "warning");
      return;
    }
    renderDirectoryPlanPreview(preview);
    setDirectoryPlanStatus("请检查脱敏样本和费用预估，确认后才会调用模型。", "warning");
  } catch (error) {
    setDirectoryPlanStatus(`预览生成失败：${error.message}`, "error");
  }
}

async function confirmDirectoryPlan() {
  if (!activeDirectoryPlanPreview && latestDirectoryPlan?.status === "completed") {
    await openDirectoryPlanPreview();
    return;
  }
  const preview = activeDirectoryPlanPreview;
  if (!preview?.session_id) return;
  const providerId = aiProviderSelect?.value || preview.provider?.id || "";
  setButtonBusy(confirmDirectoryPlanBtn, true, "规划中");
  setDirectoryPlanStatus("正在生成智能目录规划", "info", true);
  try {
    const data = await fetchJson(
      `${API}/directory/plan/run?session_id=${sessionId}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: sessionId,
          provider_id: providerId || undefined,
          allow_paid: Boolean(preview.provider?.paid),
          confirmed: true,
        }),
      },
      10 * 60 * 1000
    );
    latestDirectoryPlan = data;
    if (data.status === "completed") {
      renderDirectoryPlanResult(data);
      setDirectoryPlanStatus(
        `智能目录规划完成：${data.items?.length || 0} 个文件映射，实际费用约 ¥${Number(
          data.actual_cost || 0
        ).toFixed(4)}`,
        "success"
      );
    } else {
      setDirectoryPlanStatus(data.error_message || "智能目录规划未完成", "error");
    }
  } catch (error) {
    setDirectoryPlanStatus(`智能目录规划失败：${error.message}`, "error");
  } finally {
    setButtonBusy(confirmDirectoryPlanBtn, false);
    await refreshDirectoryPlanSummary({ silent: true });
  }
}

function closeDirectoryPlanDialog() {
  directoryPlanDialog?.close();
  activeDirectoryPlanPreview = null;
}

function renderDevices(data) {
  latestDevices = data.devices || [];
  if (selectedDevice && !latestDevices.some((device) => device.id === selectedDevice.id)) {
    setDeviceStatus(`设备已拔出：${selectedDevice.name}，写回 U 盘已暂不可用。`);
    selectedDevice = null;
  }

  const rankedDevices = [...latestDevices].sort((left, right) => deviceRank(left) - deviceRank(right));
  const primary = selectedDevice || rankedDevices[0];
  if (!primary) {
    deviceEl.innerHTML = `
      <article class="device-info empty">
        <strong>未检测到移动盘</strong>
        <p>可插入 U 盘后刷新设备，或直接输入真实路径扫描。</p>
      </article>
    `;
    return;
  }
  const signals = primary.signals || {};
  const tagText = [
    primary.is_sandisk_candidate ? "SanDisk / 移动盘候选" : "普通挂载目录",
    signals.writable ? "可写" : "只读/未知",
    signals.has_manifest ? "已有 manifest" : "",
  ]
    .filter(Boolean)
    .join(" / ");
  deviceEl.innerHTML = `
    <article class="device-info ${selectedDevice?.id === primary.id ? "device-selected" : ""}">
      <strong>${primary.name}</strong>
      <span>${tagText}</span>
      <dl>
        <div><dt>挂载路径</dt><dd><code>${primary.root_path}</code></dd></div>
        <div><dt>候选设备</dt><dd>${latestDevices.length}</dd></div>
      </dl>
      <div class="button-group">
        <button type="button" data-device-action="select" data-device-id="${primary.id}">设为当前设备</button>
        <button type="button" data-device-action="scan" data-device-id="${primary.id}">扫描此设备</button>
      </div>
    </article>
  `;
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
    setActiveView("results");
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
    if (preflightRootPathEl) preflightRootPathEl.value = selectedDevice.root_path;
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
      <span>本地数据库</span>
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
  overviewMetrics.duplicateFiles = data.exact_duplicates?.duplicate_file_count || 0;
  renderOverviewStats();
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
  overviewMetrics.versionConflicts = data.conflict_file_count || 0;
  renderOverviewStats();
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
  overviewMetrics.highRisk = data.high_count || 0;
  renderOverviewStats();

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
    setActiveView("results");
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
    setActiveView("results");
    setDeviceStatus("没有找到这个设备，请点击“刷新设备”后重试。");
    return null;
  }
  selectedDevice = device;
  manualRootPathInput.value = device.root_path;
  exportTargetPathEl.value = `${device.root_path.replace(/[\\/]$/, "")}/MigrateMate`;
  if (preflightRootPathEl) preflightRootPathEl.value = device.root_path;
  return startScan({
    source_mode: "device",
    root_path: device.root_path,
    device_id: device.id,
  });
}

async function startRealScan() {
  setActiveView("results");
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
  if (preflightRootPathEl) preflightRootPathEl.value = rootPath;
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
      <span>增量扫描</span>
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

async function preflightSearch() {
  const rootPath = (preflightRootPathEl?.value || manualRootPathInput?.value || selectedDevice?.root_path || "").trim();
  const q = (preflightQueryEl?.value || "").trim();
  setSearchStatus("正在做扫描前快速定位", true);
  if (preflightResultsEl) preflightResultsEl.innerHTML = renderBusy("正在读取文件名和路径");
  try {
    const params = new URLSearchParams({ root_path: rootPath, q, top_k: "12" });
    const data = await fetchJson(`${API}/preflight/search?${params.toString()}`, {}, 30000);
    const rows = (data.results || [])
      .map(
        (item) => `
          <article class="row">
            <strong>${escapeHtml(item.path)}</strong>
            <span>score ${item.score} / ${escapeHtml(item.source || "preflight")}</span>
            <p>${escapeHtml(item.reason || "")}</p>
            <p>${escapeHtml(item.extension || "无扩展名")} · ${formatBytes(item.size_bytes || 0)} · ${escapeHtml(item.mtime || "")}</p>
          </article>
        `
      )
      .join("");
    preflightResultsEl.innerHTML =
      rows ||
      `<article class="row"><strong>${escapeHtml(data.status || "completed")}</strong><p>${escapeHtml(data.error_message || "没有命中文件名或路径。")}</p></article>`;
  } finally {
    setSearchStatus("");
  }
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

async function locateTarget() {
  const q = (locateQueryEl?.value || "").trim();
  setSearchStatus("正在查询整理后位置", true);
  if (locateResultsEl) locateResultsEl.innerHTML = renderBusy("正在读取 manifest / 智能目录规划缓存");
  try {
    const params = new URLSearchParams({ session_id: sessionId || "", q, top_k: "12" });
    const data = await fetchJson(`${API}/directory/locate?${params.toString()}`, {}, 12000);
    const rows = (data.results || [])
      .map(
        (item) => `
          <article class="row">
            <strong>${escapeHtml(item.source_path)}</strong>
            <span>${escapeHtml(item.status)} / ${escapeHtml(item.source)} / score ${item.score}</span>
            <p>整理后位置：<code>${escapeHtml(item.target_path)}</code></p>
            <p>${escapeHtml(item.match_reason || item.reason || "")}</p>
          </article>
        `
      )
      .join("");
    locateResultsEl.innerHTML =
      rows ||
      `<article class="row"><strong>${escapeHtml(data.status || "not_started")}</strong><p>${escapeHtml(data.error_message || "没有找到对应的整理后位置。")}</p></article>`;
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
          <p>当前后端还不支持真实导出。请停止旧的 <code>make dev</code> 进程，重新启动后再执行。</p>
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
        <p>${data.error_message || "请确认后端服务已重启到最新版本。"}</p>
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
    <p>目录规划：<strong>${data.used_directory_plan ? "已使用智能目录规划" : "使用旧规则兜底"}</strong> <span>${data.directory_plan_source || ""}</span></p>
    <p><button type="button" class="secondary-button" data-open-locate="1">查找整理后位置</button></p>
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
        .join("") || "<p>还没有采纳建议。先在迁移建议里点击“采纳”。</p>"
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
bindClick(preflightSearchBtn, () => withButtonBusy(preflightSearchBtn, "定位中", preflightSearch));
bindClick(buildSearchIndexBtn, () =>
  withButtonBusy(buildSearchIndexBtn, "构建中", buildSearchIndex)
);
bindClick(searchBtn, () => withButtonBusy(searchBtn, "检索中", search));
bindClick(locateTargetBtn, () => withButtonBusy(locateTargetBtn, "查询中", locateTarget));
bindClick(exportBtn, () => withButtonBusy(exportBtn, "生成中", exportPlan));
bindClick(refreshDatasetBtn, () =>
  withButtonBusy(refreshDatasetBtn, "刷新中", refreshDataset)
);
bindClick(refreshDevicesBtn, () => withButtonBusy(refreshDevicesBtn, "刷新中", refreshDevices));
bindClick(scanManualPathBtn, () => withButtonBusy(scanManualPathBtn, "扫描中", scanManualPath));
bindClick(runAnalysisBtn, () => withButtonBusy(runAnalysisBtn, "分析中", runFullAnalysis));
bindClick(reviewWithAiBtn, () => withButtonBusy(reviewWithAiBtn, "复核中", runAiReview));
bindClick(testAiProviderBtn, () => withButtonBusy(testAiProviderBtn, "测试中", testAiProvider));
bindClick(acceptAllBtn, acceptAllRecommendations);
bindClick(recsEl, (event) => {
  const planButton = event.target.closest("[data-directory-plan]");
  if (planButton) {
    openDirectoryPlan();
    return;
  }
  const deepButton = event.target.closest("[data-deep-review-id]");
  if (deepButton) {
    openDeepReview(deepButton.dataset.deepReviewId);
    return;
  }
  const button = event.target.closest("[data-rec-action]");
  if (!button) return;
  setRecommendationDecision(button.dataset.recId, button.dataset.recAction);
});
bindClick(confirmDeepReviewBtn, confirmDeepReview);
bindClick(cancelDeepReviewBtn, closeDeepReviewDialog);
bindClick(closeDeepReviewBtn, closeDeepReviewDialog);
bindClick(confirmDirectoryPlanBtn, confirmDirectoryPlan);
bindClick(cancelDirectoryPlanBtn, closeDirectoryPlanDialog);
bindClick(closeDirectoryPlanBtn, closeDirectoryPlanDialog);
bindClick(directoryPlanPreviewEl, (event) => {
  if (event.target.closest("[data-open-locate]")) openLocateView();
});
bindClick(exportEl, (event) => {
  if (event.target.closest("[data-open-locate]")) openLocateView();
});
deepReviewSampleCountEl?.addEventListener("change", changeDeepReviewSampleCount);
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
renderOverviewStats();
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
refreshAiProviders();
if (isTauri) {
  setActiveView("results");
  setDeviceStatus("桌面模式已启用，正在监听移动盘变化。");
  window.setInterval(() => refreshDevices({ silent: true }), 2000);
} else {
  startScan();
}
