const state = {
  data: null,
  tab: "overview",
  sortKey: "avg_overall",
  sortDir: -1,
  activeCase: null,
  selectedModels: new Set(),
  compareCaseQuery: "",
  filters: { q: "", task: "", source: "", spreadOnly: false },
};

const SIGNIFICANT_MIN_SPREAD = 30;
const MIN_MODELS_FOR_SPREAD = 2;
const DEFAULT_COMPARE_MODELS = ["deepseek-flash", "gemini-4-neon"];
const spreadCache = new Map();

const VENDOR_NOTES = {
  "Zhipu · routing": "智谱 GLM，经 magpie 的 auto/ 路由组动态选择上游渠道；不是固定 CM/DP 渠道。",
};

const KIND_COLORS = {
  real_single: "#2563eb",
  real_multi: "#0d9488",
  synthetic_annotate: "#d97706",
  synthetic_ground: "#dc2626",
};

const KIND_LABELS = {
  real_single: "真实 · 单目标",
  real_multi: "真实 · 多元素",
  synthetic_annotate: "合成 · 多元素",
  synthetic_ground: "合成 · 单目标",
};

const I18N = window.I18N_ZH || { sources: {}, kinds: {}, tasks: {}, actions: {}, cases: {} };

function zhCase(caseData) {
  return I18N.cases[caseData.id] || { title: caseData.title, instruction: caseData.instruction };
}

function sourceLabel(source) {
  return I18N.sources[source] || source;
}

function kindLabel(kind) {
  return I18N.kinds[kind] || KIND_LABELS[kind] || kind;
}

function taskLabel(task) {
  return I18N.tasks[task] || (task === "annotate" ? "多元素标注" : "单目标定位");
}

function actionLabel(type) {
  return I18N.actions[type] || type || "未知";
}

function normalizeText(value) {
  return String(value || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
}

function targetLabel(caseData, target) {
  if (normalizeText(target.name) === normalizeText(caseData.instruction)) {
    return zhCase(caseData).instruction;
  }
  return target.name;
}

function directionLabel(direction) {
  return { up: "向上", down: "向下", left: "向左", right: "向右" }[direction] || direction || "滚动";
}

function actionDetail(caseData) {
  const action = caseData.action || {};
  if (action.type === "type") return `输入文字：${action.text || "（空）"}`;
  if (action.type === "scroll") return `滚动方向：${directionLabel(action.direction)}`;
  if (action.type === "press_key") return `按键：${action.key || "（未指定）"}`;
  const box = action.bbox || [0, 0, 0, 0];
  return `目标中心：(${Math.round(box[0] + box[2] / 2)}, ${Math.round(box[1] + box[3] / 2)})`;
}

function selectedModelIds() {
  return state.data.models.map((model) => model.model_id).filter((id) => state.selectedModels.has(id));
}

function caseSpreadMeta(caseData, modelIds = selectedModelIds()) {
  const allowed = new Set(modelIds);
  const entries = Object.entries(caseData.results || {})
    .filter(([modelId, result]) => allowed.has(modelId) && Number.isFinite(result?.overall))
    .sort(([, left], [, right]) => right.overall - left.overall);
  if (entries.length < 2) {
    return { spread: 0, min: 0, max: 0, minLabel: "—", maxLabel: "—" };
  }
  const [maxId, maxResult] = entries[0];
  const [minId, minResult] = entries[entries.length - 1];
  return {
    spread: maxResult.overall - minResult.overall,
    min: minResult.overall,
    max: maxResult.overall,
    minLabel: modelById(minId)?.label || minId,
    maxLabel: modelById(maxId)?.label || maxId,
  };
}

function caseSpread(caseData) {
  return caseSpreadMeta(caseData).spread;
}

function spreadBadge(caseData) {
  const significant = selectedSignificant();
  const rank = significant.rank.get(caseData.id);
  if (!rank) return "";
  const tier = rank <= 5 ? "high" : "medium";
  return `<span class="spread-badge ${tier}">分差 ${fmt(caseSpread(caseData))}</span>`;
}

function significantFor(modelIds = selectedModelIds()) {
  const ids = [...new Set(modelIds)];
  if (ids.length < MIN_MODELS_FOR_SPREAD) {
    return { list: [], cases: new Set(), rank: new Map(), modelIds: ids };
  }
  const key = [...ids].sort().join("|");
  if (spreadCache.has(key)) return spreadCache.get(key);
  const list = state.data.cases
    .map((caseData) => ({ caseData, meta: caseSpreadMeta(caseData, ids) }))
    .filter((item) => item.meta.spread >= SIGNIFICANT_MIN_SPREAD)
    .sort((left, right) => right.meta.spread - left.meta.spread)
    .map((item, index) => ({ ...item, rank: index + 1 }));
  const result = {
    list,
    cases: new Set(list.map((item) => item.caseData.id)),
    rank: new Map(list.map((item) => [item.caseData.id, item.rank])),
    modelIds: ids,
  };
  spreadCache.set(key, result);
  return result;
}

function selectedSignificant() {
  return significantFor(selectedModelIds());
}

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function truncate(value, length = 42) {
  const text = String(value ?? "");
  return text.length > length ? `${text.slice(0, length - 1)}…` : text;
}

function fmt(value, digits = 1) {
  return Number(value ?? 0).toFixed(digits);
}

function scoreHue(value) {
  return Math.round(Math.max(0, Math.min(100, value)) * 1.18);
}

function scoreColor(value) {
  return `hsl(${scoreHue(value)}, 62%, 38%)`;
}

function heatColor(value) {
  const hue = scoreHue(value);
  const alpha = 0.08 + (Math.max(0, Math.min(100, value)) / 100) * 0.28;
  return `hsla(${hue}, 70%, 48%, ${alpha})`;
}

function latency(ms) {
  if (!ms) return "—";
  return `${(ms / 1000).toFixed(1)}s`;
}

function money(value) {
  if (value === null || value === undefined || value === "") return "—";
  return `$${Number(value).toFixed(4)}`;
}

function parseStamp(value) {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

function formatStamp(value) {
  const date = parseStamp(value);
  if (!date) return "—";
  const parts = new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(date);
  const pick = (type) => parts.find((part) => part.type === type)?.value || "";
  return `${pick("year")}-${pick("month")}-${pick("day")} ${pick("hour")}:${pick("minute")}`;
}

function testWindow() {
  const started = formatStamp(state.data?.started_at);
  const finished = formatStamp(state.data?.finished_at);
  const rescored = formatStamp(state.data?.rescored_at);
  const sameDay = started.slice(0, 10) === finished.slice(0, 10);
  const range = sameDay ? `${started} → ${finished.slice(11)}` : `${started} → ${finished}`;
  return {
    range,
    short: sameDay ? `评测 ${started.slice(5)} → ${finished.slice(11)}` : `评测 ${started.slice(5)} → ${finished.slice(5)}`,
    title: `评测窗口（UTC+8）：${started} → ${finished}${rescored !== finished ? `；评分更新 ${rescored}` : ""}`,
    rescored: rescored !== finished ? rescored : "",
  };
}

function modelById(id) {
  return state.data.models.find((model) => model.model_id === id);
}

function shortModelLabel(model) {
  return (
    {
      "Gemini 4 Neon": "G4 Neon",
      "Gemini 4 Hydrogen": "G4 Hydrogen",
      "Gemini 4 Carbon": "G4 Carbon",
      "Gemini 3.8 Flash": "G3.8",
    }[model.label] || model.label.split(" ")[0]
  );
}

function sortedModels() {
  const models = [...state.data.models];
  const key = state.sortKey;
  const dir = state.sortDir;
  models.sort((a, b) => {
    const av = Number(a[key] ?? 0);
    const bv = Number(b[key] ?? 0);
    return (av - bv) * dir;
  });
  return models;
}

function bestModelForCase(caseData, modelIds = selectedModelIds()) {
  const allowed = new Set(modelIds);
  let best = null;
  for (const [modelId, result] of Object.entries(caseData.results || {})) {
    if (!allowed.has(modelId)) continue;
    if (!best || result.overall > best.result.overall) {
      best = { modelId, result };
    }
  }
  return best;
}

function sortedCaseModels(caseData, modelIds = selectedModelIds()) {
  const allowed = new Set(modelIds);
  return state.data.models
    .filter((model) => allowed.has(model.model_id))
    .map((model) => ({ model, result: caseData.results?.[model.model_id] }))
    .filter((item) => item.result)
    .sort((a, b) => b.result.overall - a.result.overall);
}

function filteredCases() {
  const { q, task, source, spreadOnly } = state.filters;
  const needle = q.trim().toLowerCase();
  const significant = selectedSignificant();
  const cases = state.data.cases.filter((caseData) => {
    if (spreadOnly && !significant.cases.has(caseData.id)) return false;
    if (task && caseData.task !== task) return false;
    if (source && caseData.source !== source) return false;
    if (!needle) return true;
    const haystack = [
      caseData.id,
      caseData.title,
      caseData.instruction,
      zhCase(caseData).title,
      zhCase(caseData).instruction,
      caseData.source,
      caseData.kind,
      ...(caseData.targets || []).map((target) => target.name),
    ]
      .join(" ")
      .toLowerCase();
    return haystack.includes(needle);
  });
  if (spreadOnly) {
    cases.sort(
      (left, right) =>
        (significant.rank.get(left.id) || Number.MAX_SAFE_INTEGER) -
        (significant.rank.get(right.id) || Number.MAX_SAFE_INTEGER),
    );
  }
  return cases;
}

function caseById(id) {
  return state.data.cases.find((caseData) => caseData.id === id);
}

function pct(value, total) {
  return `${(Number(value) / Number(total)) * 100}%`;
}

function boxStyle(bbox, width, height, color, className, label) {
  const [x, y, w, h] = bbox;
  const fill = color.startsWith("#") ? `${color}14` : "rgba(255,255,255,.04)";
  const labelClass = y / height < 0.045 ? "label-inside" : "";
  return `<div class="box ${className}" style="left:${pct(x, width)};top:${pct(y, height)};width:${pct(w, width)};height:${pct(h, height)};border-color:${color};background:${fill}">
    <span class="${labelClass}" style="border-color:${color}55">${label}</span>
  </div>`;
}

function actionMarker(action, bbox, width, height, color) {
  if (!action) return "";
  let x = action.x;
  let y = action.y;
  if (x == null || y == null) {
    if (action.type === "press_key") {
      x = bbox[0] + bbox[2] / 2;
      y = bbox[1] + bbox[3] / 2;
    } else {
      return "";
    }
  }
  const typeLabel = action.type === "press_key"
    ? `⌨ ${action.key || "按键"}`
    : action.type === "type"
      ? "⌨ 输入"
      : action.type === "scroll"
        ? `↕ ${directionLabel(action.direction)}`
        : "点击";
  return `<div class="action-marker" style="left:${pct(x, width)};top:${pct(y, height)};border-color:${color};background:${color}44"></div>
  <div class="action-label" style="left:${pct(x, width)};top:${pct(y, height)};border-color:${color}55">${escapeHtml(typeLabel)}</div>`;
}

function overlayHtml(caseData, modelIds) {
  const { width, height } = caseData;
  const parts = [];
  for (const target of caseData.targets) {
    parts.push(
      boxStyle(
        target.bbox,
        width,
        height,
        "#111827",
        "gt",
        `GT · ${escapeHtml(truncate(targetLabel(caseData, target), 26))}`,
      ),
    );
  }
  for (const modelId of modelIds) {
    const result = caseData.results?.[modelId];
    const model = modelById(modelId);
    if (!result || !model) continue;
    const color = model.color || "#7c8cff";
    for (const [index, element] of (result.prediction?.elements || []).entries()) {
      const match = (result.matches || []).find((item) => item.pred_index === index);
      const suffix = match ? ` <span class="iou">IoU ${fmt(match.iou, 2)}</span>` : "";
      parts.push(
        boxStyle(
          element.bbox,
          width,
          height,
          color,
          "pred",
          `${escapeHtml(truncate(model.label, 18))} · ${escapeHtml(truncate(element.name || "?", 20))}${suffix}`,
        ),
      );
    }
    if (result.prediction?.action && caseData.action) {
      parts.push(actionMarker(result.prediction.action, caseData.action.bbox, width, height, color));
    }
  }
  return parts.join("");
}

function renderHero() {
  const { dataset, models, run_id: runId } = state.data;
  const timing = testWindow();
  $("#runMeta").innerHTML = `<span class="pulse"></span><span>${escapeHtml(runId)} · ${dataset.total} 个用例 · ${models.length} 个模型 · ${escapeHtml(timing.short)}</span>`;
  if ($("#runTime")) {
    $("#runTime").textContent = timing.range;
    $("#runTime").title = timing.title;
  }
  if ($("#methodTime")) {
    $("#methodTime").textContent = timing.title;
  }
  $("#heroStats").innerHTML = `
    <div class="stat-pill"><strong>${dataset.total}</strong><span>测试用例</span></div>
    <div class="stat-pill"><strong>${dataset.targets}</strong><span>GT 标注目标</span></div>
    <div class="stat-pill"><strong>${Object.keys(dataset.by_source).length}</strong><span>场景来源</span></div>
    <div class="stat-pill"><strong>${models.length}</strong><span>参评模型</span></div>
  `;
  const best = models.filter((model) => model.cases).sort((a, b) => (b.avg_overall || 0) - (a.avg_overall || 0))[0];
  if (best) {
    $("#heroScore").innerHTML = `
      <span class="hero-score-label">本次最佳</span>
      <strong style="color:${scoreColor(best.avg_overall)}">${fmt(best.avg_overall)}</strong>
      <span class="hero-score-model">${escapeHtml(best.label)}</span>
      <div class="hero-score-metrics">
        <div><span>元素分</span><b>${fmt(best.element_score)}</b></div>
        <div><span>动作分</span><b>${fmt(best.action_score)}</b></div>
        <div><span>通过率</span><b>${fmt((best.pass_rate || 0) * 100, 0)}%</b></div>
      </div>
    `;
  }
  $("#footerMeta").textContent = `${runId} · ${dataset.total} 个用例 · ${dataset.targets} 个标注目标`;
}

function renderLeaderboard() {
  const models = sortedModels().filter((model) => model.cases);
  const headers = $$("#leaderboard th[data-sort]");
  for (const header of headers) {
    header.classList.toggle("sorted", header.dataset.sort === state.sortKey);
  }
  $("#leaderboardBody").innerHTML = models
    .map((model, index) => {
      const rank = index + 1;
      const rankClass = rank <= 3 ? `top-${rank}` : "";
      const passClass = model.pass_rate >= 0.8 ? "" : model.pass_rate >= 0.5 ? "warn" : "bad";
      const vendorTitle = VENDOR_NOTES[model.vendor]
        ? `${model.vendor}：${VENDOR_NOTES[model.vendor]}`
        : model.vendor || "";
      const rawNote =
        model.raw_overall == null
          ? ""
          : `；原始坐标分 ${fmt(model.raw_overall)}（元素 ${fmt(model.raw_element_score)} / 动作 ${fmt(model.raw_action_score)} / 通过 ${fmt((model.raw_pass_rate || 0) * 100, 0)}%）`;
      const coordBadge = model.coordinate_space
        ? `<span class="coord-badge" title="${escapeHtml(`通道坐标为 ${model.coordinate_space.join("×")}，评分已映射回原图${rawNote}`)}">坐标 ${model.coordinate_space.join("×")}→原图</span>`
        : "";
      const testedAt = model.evaluated_at
        ? `<div class="model-time" title="该模型最后一次用例请求完成时间">测试完成 ${escapeHtml(formatStamp(model.evaluated_at))}</div>`
        : "";
      return `
        <tr>
          <td><span class="rank ${rankClass}">${rank}</span></td>
          <td>
            <div class="model-cell">
              <i class="model-dot" style="background:${model.color || "#7c8cff"};color:${model.color || "#7c8cff"}"></i>
              <div>
                <div class="model-name">${escapeHtml(model.label)}</div>
                <div class="model-vendor" title="${escapeHtml(vendorTitle + rawNote)}">${escapeHtml(model.vendor || "")}${coordBadge}</div>
                ${testedAt}
              </div>
            </div>
          </td>
          <td>
            <div class="score-main">
              <div>
                <strong style="color:${scoreColor(model.avg_overall)}">${fmt(model.avg_overall)}</strong>
                <div class="score-bar"><i style="width:${Math.max(0, Math.min(100, model.avg_overall))}%"></i></div>
              </div>
            </div>
          </td>
          <td><span class="submetric"><b>${fmt(model.element_score)}</b> · F1 ${fmt(model.element_f1, 2)}</span></td>
          <td><span class="submetric"><b>${fmt(model.action_score)}</b> · 点中 ${fmt((model.click_hit_rate || 0) * 100, 0)}%</span></td>
          <td><span class="pill ${passClass}">${fmt((model.pass_rate || 0) * 100, 0)}%</span></td>
          <td><span class="submetric">${latency(model.latency_p50_ms)}</span></td>
          <td><span class="submetric">${money(model.cost_usd)}</span></td>
        </tr>
      `;
    })
    .join("");
}

function renderMetricBars() {
  const models = state.data.models.filter((model) => model.cases).sort((a, b) => (b.avg_overall || 0) - (a.avg_overall || 0));
  $("#metricBars").innerHTML = models
    .map(
      (model) => `
      <div class="bar-row">
        <div class="bar-label" title="${escapeHtml(model.label)}">${escapeHtml(model.label)}</div>
        <div class="dual-bars" title="元素 ${fmt(model.element_score)} · 动作 ${fmt(model.action_score)}">
          <i class="e" style="width:${Math.max(0, Math.min(100, model.element_score))}%"></i>
          <i class="a" style="width:${Math.max(0, Math.min(100, model.action_score))}%"></i>
        </div>
        <b>${fmt(model.avg_overall)}</b>
      </div>
    `,
    )
    .join("");
}

function renderHeatmap() {
  const models = state.data.models.filter((model) => model.cases).sort((a, b) => (b.avg_overall || 0) - (a.avg_overall || 0));
  const sources = Object.keys(state.data.dataset.by_source).sort();
  $("#sourceHeatmap").innerHTML = `
    <table class="heatmap">
      <thead>
        <tr>
          <th>来源</th>
          ${models.map((model) => `<th title="${escapeHtml(model.label)}">${escapeHtml(shortModelLabel(model))}</th>`).join("")}
        </tr>
      </thead>
      <tbody>
        ${sources
          .map(
            (source) => `
            <tr>
              <td class="source-name">${escapeHtml(sourceLabel(source))}</td>
              ${models
                .map((model) => {
                  const value = model.by_source?.[source]?.avg_overall ?? 0;
                  return `<td style="background:${heatColor(value)};color:#18181b" title="${escapeHtml(model.label)} · ${escapeHtml(sourceLabel(source))}: ${fmt(value)}">${fmt(value, 0)}</td>`;
                })
                .join("")}
            </tr>
          `,
          )
          .join("")}
      </tbody>
    </table>
  `;
}

function renderDonut() {
  const counts = state.data.dataset.by_kind || {};
  const entries = Object.entries(counts);
  const total = entries.reduce((sum, [, value]) => sum + value, 0);
  let cursor = 0;
  const stops = entries.map(([kind, value]) => {
    const start = cursor;
    cursor += (value / total) * 100;
    return `${KIND_COLORS[kind] || "#5866e8"} ${start}% ${cursor}%`;
  });
  $("#kindDonut").style.background = `conic-gradient(${stops.join(",")})`;
  $("#kindDonut").innerHTML = `<div class="donut-center"><strong>${total}</strong><span>用例</span></div>`;
  $("#kindLegend").innerHTML = entries
    .map(
      ([kind, value]) => `
      <div><i style="background:${KIND_COLORS[kind] || "#5866e8"}"></i>${escapeHtml(kindLabel(kind))} <b style="color:var(--foreground)">${value}</b></div>
    `,
    )
    .join("");
}

function renderFilters() {
  const sources = [...new Set(state.data.cases.map((caseData) => caseData.source))].sort();
  $("#sourceFilter").innerHTML = `<option value="">全部来源</option>${sources
    .map((source) => `<option value="${escapeHtml(source)}">${escapeHtml(sourceLabel(source))}</option>`)
    .join("")}`;
}

function updateSpreadOnlyControl() {
  const significant = selectedSignificant();
  const label = $("#spreadOnlyLabel");
  const checkbox = $("#spreadOnly");
  if (label) {
    label.textContent =
      significant.modelIds.length < MIN_MODELS_FOR_SPREAD
        ? "只看显著分差（至少选 2 个模型）"
        : `只看显著分差（${significant.list.length} 个）`;
  }
  if (checkbox) checkbox.disabled = significant.list.length === 0;
  if (checkbox && significant.list.length === 0 && state.filters.spreadOnly) {
    state.filters.spreadOnly = false;
    checkbox.checked = false;
  }
}

function renderCaseList() {
  updateSpreadOnlyControl();
  const cases = filteredCases();
  $("#caseCount").textContent = `${cases.length} / ${state.data.cases.length} 个用例 · ${selectedModelIds().length} 个模型`;
  $("#caseList").innerHTML = cases
    .map((caseData) => {
      const best = bestModelForCase(caseData);
      const zh = zhCase(caseData);
      return `
        <button class="case-item ${state.activeCase === caseData.id ? "active" : ""}" data-case-id="${escapeHtml(caseData.id)}">
          <div class="case-item-top">
            <span class="case-id">${escapeHtml(caseData.id)}</span>
            <span class="case-score" style="color:${best ? scoreColor(best.result.overall) : "var(--muted-foreground)"}">${best ? fmt(best.result.overall) : "—"}</span>
          </div>
          <div class="case-title" title="原始指令：${escapeHtml(caseData.instruction)}">${escapeHtml(zh.title)}</div>
          <div class="case-sub">
            <span class="tag">${escapeHtml(sourceLabel(caseData.source))}</span>
            <span class="tag">${escapeHtml(taskLabel(caseData.task))}</span>
            <span class="tag">${(caseData.targets || []).length} GT</span>
            ${spreadBadge(caseData)}
          </div>
        </button>
      `;
    })
    .join("");
}

function renderSpreadList() {
  const container = $("#spreadList");
  if (!container) return;
  const significant = selectedSignificant();
  const note = $("#spreadNote");
  const button = $("#spreadViewAll");
  const labels = significant.modelIds.map((id) => modelById(id)?.label || id);
  if (significant.modelIds.length < MIN_MODELS_FOR_SPREAD) {
    container.innerHTML = `<div class="spread-empty">至少选择 2 个模型后才能判断分差。</div>`;
    if (note) note.textContent = "当前选中模型不足 2 个；请在用例浏览或并排对比中勾选至少 2 个模型。";
    if (button) {
      button.disabled = false;
      button.textContent = "去选择模型";
    }
    return;
  }
  if (note) {
    note.textContent = `当前选中 ${significant.modelIds.length} 个模型（${labels.join(" / ")}）；分差 = 最高分 − 最低分，阈值 ≥ ${SIGNIFICANT_MIN_SPREAD} 分。`;
  }
  if (button) {
    button.disabled = significant.list.length === 0;
    button.textContent = significant.list.length ? `查看全部 ${significant.list.length} 个 →` : "暂无显著分差";
  }
  container.innerHTML =
    significant.list
      .slice(0, 8)
      .map(({ caseData, meta, rank }) => {
        return `
        <button class="spread-row" data-spread-case="${escapeHtml(caseData.id)}" title="查看 ${escapeHtml(caseData.id)} 的模型输出对比">
          <span class="spread-rank">${rank}</span>
          <span class="spread-main">
            <span class="spread-title">${escapeHtml(zhCase(caseData).title)}</span>
            <span class="spread-meta">${escapeHtml(caseData.id)} · 最高 ${escapeHtml(meta.maxLabel)} ${fmt(meta.max)} · 最低 ${escapeHtml(meta.minLabel)} ${fmt(meta.min)}</span>
          </span>
          <span class="spread-value">${fmt(meta.spread)}</span>
        </button>
      `;
      })
      .join("") || `<div class="spread-empty">当前选中的模型之间没有 ≥ ${SIGNIFICANT_MIN_SPREAD} 分的用例。</div>`;
}

function renderModelChips(container, selected, clickHandler) {
  container.innerHTML = state.data.models
    .map(
      (model) => `
      <button class="model-chip ${selected.has(model.model_id) ? "on" : "off"}" data-model-id="${escapeHtml(model.model_id)}">
        <i style="background:${model.color || "#7c8cff"}"></i>${escapeHtml(model.label)}
      </button>
    `,
    )
    .join("");
  container.onclick = (event) => {
    const chip = event.target.closest("[data-model-id]");
    if (!chip) return;
    clickHandler(chip.dataset.modelId);
  };
}

function renderCaseView() {
  const caseData = caseById(state.activeCase);
  if (!caseData) return;
  const zh = zhCase(caseData);
  const best = bestModelForCase(caseData);
  const caseModels = sortedCaseModels(caseData);
  const visibleIds = selectedModelIds().filter((id) => caseData.results?.[id]);
  const width = caseData.width;
  const height = caseData.height;

  const gtRows = caseData.targets
    .map((target, gtIndex) => {
      let bestMatch = null;
      for (const { model, result } of caseModels) {
        const match = (result.matches || []).find((item) => item.gt_index === gtIndex);
        if (match && (!bestMatch || match.iou > bestMatch.match.iou)) {
          bestMatch = { model, match };
        }
      }
      return `
        <div class="gt-row">
          <span class="gt-name" title="${escapeHtml(target.name)}">${escapeHtml(targetLabel(caseData, target))}</span>
          <span class="mono">${target.bbox.map((value) => Math.round(value)).join(",")}</span>
          ${
            bestMatch
              ? `<span class="gt-ok" title="${escapeHtml(bestMatch.model.label)}">${fmt(bestMatch.match.iou, 2)}</span>`
              : '<span class="gt-miss">未命中</span>'
          }
        </div>
      `;
    })
    .join("");

  const resultCards = caseModels
    .map(({ model, result }, index) => {
      const action = result.action_metrics || {};
      const element = result.element_metrics || {};
      return `
        <div class="model-result ${index === 0 ? "open" : ""}">
          <div class="model-result-head" data-toggle-result>
            <i class="mr-dot" style="background:${model.color || "#7c8cff"}"></i>
            <span class="mr-name">${escapeHtml(model.label)}</span>
            <span class="mr-score" style="color:${scoreColor(result.overall)}">${fmt(result.overall)}</span>
          </div>
          <div class="mr-metrics">
            <span>元素 <b>${fmt(result.element_score)}</b></span>
            <span>动作 <b>${fmt(result.action_score)}</b></span>
            <span>${result.parse_ok ? "JSON ✓" : "JSON ✗"}</span>
            <span>${latency(result.response?.latency_ms)}</span>
            ${result.coordinate_space ? `<span class="coord-note">坐标 ${result.coordinate_space.join("×")}→原图</span>` : ""}
          </div>
          <div class="mr-body">
            <div class="metric-grid">
              <div class="metric-cell"><span>F1</span><b>${fmt(element.f1, 2)}</b></div>
              <div class="metric-cell"><span>IoU</span><b>${fmt(element.mean_iou, 2)}</b></div>
              <div class="metric-cell"><span>中心命中</span><b>${fmt((element.center_hit_rate || 0) * 100, 0)}%</b></div>
              <div class="metric-cell"><span>动作类型</span><b>${fmt((action.type_score || 0) * 100, 0)}%</b></div>
              <div class="metric-cell"><span>落点</span><b>${fmt((action.point_score || 0) * 100, 0)}%</b></div>
              <div class="metric-cell"><span>参数</span><b>${fmt((action.parameter_score || 0) * 100, 0)}%</b></div>
            </div>
            <div class="json-block">${escapeHtml(JSON.stringify(result.prediction, null, 2))}</div>
            ${result.error ? `<p class="gt-miss">${escapeHtml(truncate(result.error, 240))}</p>` : ""}
          </div>
        </div>
      `;
    })
    .join("");

  $("#caseMain").innerHTML = `
    <div class="case-view">
      <div class="view-main">
        <div class="view-head">
          <div>
            <span class="eyebrow">${escapeHtml(kindLabel(caseData.kind))}</span>
            <h3>${escapeHtml(zh.title)}</h3>
            <p>${escapeHtml(sourceLabel(caseData.source))} · ${caseData.width}×${caseData.height} · ${(caseData.targets || []).length} 个 GT · 最佳 ${best ? fmt(best.result.overall) : "—"}</p>
            ${
              caseModels.length >= 2
                ? `<div class="view-spread-line">${spreadBadge(caseData)}<span>最高 ${escapeHtml(caseSpreadMeta(caseData).maxLabel)} ${fmt(caseSpreadMeta(caseData).max)} · 最低 ${escapeHtml(caseSpreadMeta(caseData).minLabel)} ${fmt(caseSpreadMeta(caseData).min)}</span></div>`
                : ""
            }
          </div>
        </div>
        <div class="model-chips" id="viewModelChips"></div>
        <div class="viewport">
          <img src="${escapeHtml(caseData.image)}" alt="${escapeHtml(caseData.id)}">
          <div class="overlay">${overlayHtml(caseData, visibleIds)}</div>
        </div>
        <div class="legend-strip">
          <span><i class="dash"></i>GT 框</span>
          ${caseModels
            .filter(({ model }) => visibleIds.includes(model.model_id))
            .map(
              ({ model }) => `<span><i style="background:${model.color || "#7c8cff"}"></i>${escapeHtml(model.label)}</span>`,
            )
            .join("")}
          <span>⊕ 动作落点</span>
        </div>
      </div>
      <aside class="inspector">
        <div class="instruction-card">
          <h4>任务指令</h4>
          <p>${escapeHtml(zh.instruction)}</p>
          <p class="original">原始指令：${escapeHtml(caseData.instruction)}</p>
          <div class="action-line">
            <div class="expected">下一步动作 · ${escapeHtml(actionLabel(caseData.action.type))}</div>
            <p style="margin-top:6px">${escapeHtml(actionDetail(caseData))}</p>
          </div>
        </div>
        <div class="instruction-card">
          <h4>GT 目标 · 最佳匹配 IoU</h4>
          <div class="gt-list">${gtRows}</div>
        </div>
        <div class="instruction-card">
          <h4>模型输出</h4>
          ${resultCards || '<p class="muted">该用例暂无模型结果。</p>'}
        </div>
      </aside>
    </div>
  `;

  renderModelChips($("#viewModelChips"), state.selectedModels, (modelId) => {
    if (state.selectedModels.has(modelId)) state.selectedModels.delete(modelId);
    else state.selectedModels.add(modelId);
    refreshModelViews();
  });
  $$("[data-toggle-result]").forEach((header) => {
    header.addEventListener("click", () => header.parentElement.classList.toggle("open"));
  });
}

function renderCompareCaseSelect() {
  const cases = state.data.cases || [];
  if (!state.compareCase || !cases.some((caseData) => caseData.id === state.compareCase)) {
    state.compareCase = selectedSignificant().list[0]?.caseData.id || cases[0]?.id || null;
  }
  renderCompareCaseValue();
  renderCompareCaseList();
  updateCompareSpreadBadge(caseById(state.compareCase));
}

function renderCompareCaseValue() {
  const value = $("#compareCaseValue");
  const trigger = $("#compareCaseTrigger");
  const caseData = caseById(state.compareCase);
  if (!value || !caseData) return;
  const rank = selectedSignificant().rank.get(caseData.id);
  const meta = caseSpreadMeta(caseData);
  if (trigger) trigger.classList.toggle("significant", Boolean(rank));
  value.innerHTML = `
    ${rank ? '<span class="case-value-star">★</span>' : ""}
    <span class="case-value-id">${escapeHtml(caseData.id)}</span>
    <span class="case-value-title">${escapeHtml(zhCase(caseData).title)}</span>
    ${rank ? `<span class="spread-badge ${rank <= 5 ? "high" : "medium"}">分差 ${fmt(meta.spread)}</span>` : ""}
  `;
}

function caseMatchesQuery(caseData, needle) {
  if (!needle) return true;
  const haystack = [
    caseData.id,
    caseData.title,
    caseData.instruction,
    zhCase(caseData).title,
    zhCase(caseData).instruction,
    caseData.source,
    caseData.kind,
    ...(caseData.targets || []).map((target) => target.name),
  ]
    .join(" ")
    .toLowerCase();
  return haystack.includes(needle);
}

function compareCaseOption(caseData, rank) {
  const selected = caseData.id === state.compareCase;
  const meta = caseSpreadMeta(caseData);
  const significant = selectedSignificant();
  const hasSpread = significant.modelIds.length >= MIN_MODELS_FOR_SPREAD;
  return `
    <button type="button" role="option" aria-selected="${selected}" class="case-option ${selected ? "selected" : ""} ${rank ? "significant" : ""}" data-compare-case="${escapeHtml(caseData.id)}">
      <span class="case-option-main">
        <span class="case-option-title">
          ${rank ? '<span class="case-option-star">★</span>' : ""}
          <span class="case-option-id">${escapeHtml(caseData.id)}</span>
          <span class="case-option-name">${escapeHtml(zhCase(caseData).title)}</span>
        </span>
        <span class="case-option-meta">${escapeHtml(sourceLabel(caseData.source))} · ${escapeHtml(taskLabel(caseData.task))} · ${(caseData.targets || []).length} GT</span>
      </span>
      ${
        rank
          ? `<span class="spread-badge ${rank <= 5 ? "high" : "medium"}">分差 ${fmt(meta.spread)}</span>`
          : `<span class="case-option-spread">${hasSpread ? fmt(meta.spread) : "—"}</span>`
      }
      <span class="case-option-check" aria-hidden="true">✓</span>
    </button>
  `;
}

function renderCompareCaseList() {
  const list = $("#compareCaseList");
  if (!list) return;
  const significant = selectedSignificant();
  const needle = state.compareCaseQuery.trim().toLowerCase();
  const significantItems = significant.list.filter(({ caseData }) => caseMatchesQuery(caseData, needle));
  const otherCases = state.data.cases
    .filter((caseData) => !significant.cases.has(caseData.id) && caseMatchesQuery(caseData, needle))
    .sort((left, right) => caseSpread(right) - caseSpread(left));
  if (!significantItems.length && !otherCases.length) {
    list.innerHTML = `<div class="case-option-note">没有匹配的用例。</div>`;
    return;
  }
  const parts = [];
  if (significant.modelIds.length < MIN_MODELS_FOR_SPREAD) {
    parts.push(`<div class="case-option-note">当前仅选中 ${significant.modelIds.length} 个模型，至少需要 ${MIN_MODELS_FOR_SPREAD} 个才能判断分差。</div>`);
  }
  if (significantItems.length) {
    parts.push(`<div class="case-option-group-label">显著分差 · 当前选中模型 · ${significantItems.length} 个</div>`);
    parts.push(significantItems.map(({ caseData, rank }) => compareCaseOption(caseData, rank)).join(""));
  }
  if (otherCases.length) {
    parts.push(`<div class="case-option-group-label">其他用例 · ${otherCases.length} 个</div>`);
    parts.push(otherCases.map((caseData) => compareCaseOption(caseData, 0)).join(""));
  }
  list.innerHTML = parts.join("");
}

function updateCompareSpreadBadge(caseData) {
  const trigger = $("#compareCaseTrigger");
  const badge = $("#compareSpreadBadge");
  const hint = $("#compareHint");
  if (!caseData) return;
  const significant = selectedSignificant();
  const rank = significant.rank.get(caseData.id);
  const meta = caseSpreadMeta(caseData);
  if (trigger) trigger.classList.toggle("significant", Boolean(rank));
  if (hint) {
    hint.textContent =
      significant.modelIds.length >= MIN_MODELS_FOR_SPREAD
        ? `★ 显著分差 ≥ ${SIGNIFICANT_MIN_SPREAD} · 当前 ${significant.modelIds.length} 个模型`
        : `至少选择 ${MIN_MODELS_FOR_SPREAD} 个模型才能判断分差`;
  }
  if (!badge) return;
  if (!rank) {
    badge.hidden = true;
    badge.textContent = "";
    return;
  }
  badge.hidden = false;
  badge.className = `spread-badge compare-spread-badge ${rank <= 5 ? "high" : "medium"}`;
  badge.textContent = `显著分差 #${rank} · 分差 ${fmt(meta.spread)}`;
}

function spreadForCase(caseData) {
  return caseSpread(caseData);
}

function openCompareCase() {
  const popover = $("#compareCasePopover");
  const trigger = $("#compareCaseTrigger");
  const search = $("#compareCaseSearch");
  if (!popover || !trigger) return;
  state.compareCaseQuery = "";
  renderCompareCaseList();
  popover.hidden = false;
  trigger.setAttribute("aria-expanded", "true");
  if (search) search.value = "";
  requestAnimationFrame(() => {
    if (search) search.focus();
    const selected = $$("#compareCaseList [data-compare-case]").find(
      (option) => option.dataset.compareCase === state.compareCase,
    );
    selected?.scrollIntoView({ block: "nearest" });
  });
}

function closeCompareCase() {
  const popover = $("#compareCasePopover");
  const trigger = $("#compareCaseTrigger");
  if (!popover || !trigger) return;
  popover.hidden = true;
  trigger.setAttribute("aria-expanded", "false");
}

function toggleCompareCase() {
  const popover = $("#compareCasePopover");
  if (!popover) return;
  if (popover.hidden) openCompareCase();
  else closeCompareCase();
}

function selectCompareCase(caseId) {
  state.compareCase = caseId;
  state.compareCaseQuery = "";
  closeCompareCase();
  renderCompareCaseSelect();
  renderCompare();
  writeUrlState();
}

function renderCompare() {
  const caseData = caseById(state.compareCase) || state.data.cases[0];
  if (!caseData) return;
  updateCompareSpreadBadge(caseData);
  const zh = zhCase(caseData);
  const models = state.data.models.filter((model) => state.selectedModels.has(model.model_id));
  const sorted = models
    .map((model) => ({ model, result: caseData.results?.[model.model_id] }))
    .filter((item) => item.result)
    .sort((a, b) => b.result.overall - a.result.overall);
  const scores = sorted.map((item) => item.result.overall);
  const spread = scores.length ? Math.max(...scores) - Math.min(...scores) : 0;
  $("#compareNote").innerHTML = `
    <strong style="color:var(--foreground)">${escapeHtml(caseData.id)}</strong> · ${escapeHtml(zh.instruction)}
    · 当前选中 ${models.length} 个模型
    ${scores.length >= 2 ? ` · 分差 <b style="color:${scoreColor(50 + spread)}">${fmt(spread)}</b>` : ""}
  `;
  $("#compareGrid").innerHTML = sorted
    .map(({ model, result }) => {
      const element = result.element_metrics || {};
      const action = result.action_metrics || {};
      return `
        <article class="compare-card">
          <div class="compare-card-head">
            <i class="mr-dot" style="background:${model.color || "#7c8cff"}"></i>
            <span class="model-name">${escapeHtml(model.label)}</span>
            <span class="score" style="color:${scoreColor(result.overall)}">${fmt(result.overall)}</span>
          </div>
          <div class="viewport">
            <img src="${escapeHtml(caseData.image)}" alt="${escapeHtml(caseData.id)}">
            <div class="overlay">${overlayHtml(caseData, [model.model_id])}</div>
          </div>
          <div class="compare-metrics">
            <span>元素 <b>${fmt(result.element_score)}</b></span>
            <span>动作 <b>${fmt(result.action_score)}</b></span>
            <span>F1 <b>${fmt(element.f1, 2)}</b></span>
            <span>IoU <b>${fmt(element.mean_iou, 2)}</b></span>
            <span>点中 <b>${fmt((action.point_score || 0) * 100, 0)}%</b></span>
            <span>${result.parse_ok ? "JSON ✓" : "JSON ✗"}</span>
            ${result.coordinate_space ? `<span class="coord-note">坐标 ${result.coordinate_space.join("×")}→原图</span>` : ""}
          </div>
        </article>
      `;
    })
    .join("") || '<div class="empty-state"><h3>没有可对比的模型结果</h3><p>请选择至少一个有结果的模型。</p></div>';
}

function renderAvailability() {
  const modelIds = new Set(state.data.models.filter((model) => model.cases).map((model) => model.model_id));
  const missing = ["gemini-3.8-flash", "deepseek-flash", "gemini-4-neon"].filter((id) => !modelIds.has(id));
  if (!missing.length) {
    $("#availability").innerHTML = `
      <strong>数据完整性</strong><br>
      所有登记模型均返回了可用结果。Gemini 3.8 Flash 经本机 CM 上游补齐；
      CM 通道以 1024×1024 方形坐标返回，评分时已按比例映射回原图，原始坐标分见总榜悬浮提示。
    `;
    return;
  }
  $("#availability").innerHTML = `
    <strong>运行窗口提示</strong><br>
    ${missing.map((id) => escapeHtml(id === "gemini-3.8-flash" ? "Gemini 3.8 Flash" : id)).join("、")} 未出现在本次结果中。
    ${missing.includes("gemini-3.8-flash") ? " 可运行 <span class=\"mono\">python tools/run_gemini38_cm.py</span> 从 CM 上游补测后合并总榜。" : ""}
  `;
}

function renderRunAlert() {
  const alert = $("#runAlert");
  const ids = new Set(state.data.models.filter((model) => model.cases).map((model) => model.model_id));
  const missing = ["gemini-3.8-flash"].filter((id) => !ids.has(id));
  if (!missing.length) {
    alert.hidden = true;
    return;
  }
  alert.hidden = false;
  const current = state.data.models.filter((model) => model.cases).map((model) => model.label).join("、");
  alert.innerHTML = `
    <strong>运行窗口提示：</strong>
    Gemini 3.8 Flash 未出现在本次结果中。可运行 <span class="mono">python tools/run_gemini38_cm.py</span> 从 CM 上游补测并合并。
    当前榜单由 ${escapeHtml(current)} 构成；
    历史 DP 路由探测证据见 <span class="mono">results/availability/gemini-3.8-flash.json</span>。
  `;
}

function urlStateString() {
  const params = new URLSearchParams();
  if (state.activeCase) params.set("case", state.activeCase);
  if (state.compareCase) params.set("compare", state.compareCase);
  if (state.selectedModels.size) params.set("models", selectedModelIds().join(","));
  if (state.filters.q) params.set("q", state.filters.q);
  if (state.filters.task) params.set("task", state.filters.task);
  if (state.filters.source) params.set("source", state.filters.source);
  if (state.filters.spreadOnly) params.set("spread", "1");
  const query = params.toString();
  return `${location.pathname}${query ? `?${query}` : ""}#${state.tab}`;
}

function writeUrlState() {
  const url = urlStateString();
  if (url === `${location.pathname}${location.search}${location.hash}`) return;
  history.replaceState(null, "", url);
}

let urlTimer = null;
function scheduleUrlState() {
  clearTimeout(urlTimer);
  urlTimer = setTimeout(writeUrlState, 120);
}

function activateTab(tab) {
  const valid = ["overview", "explorer", "compare", "method"];
  state.tab = valid.includes(tab) ? tab : "overview";
  document.body.dataset.tab = state.tab;
  $$(".tab").forEach((button) => button.classList.toggle("active", button.dataset.tab === state.tab));
  $$(".tab-panel").forEach((panel) => panel.classList.toggle("active", panel.id === `panel-${state.tab}`));
  if (state.tab === "overview") renderSpreadList();
  if (state.tab === "explorer") {
    renderCaseList();
    ensureActiveCaseVisible();
    if (state.activeCase) renderCaseView();
  }
  if (state.tab === "compare") {
    renderCompareCaseSelect();
    renderCompare();
  }
  writeUrlState();
}

function bind() {
  $("#tabs").addEventListener("click", (event) => {
    const button = event.target.closest(".tab");
    if (button) activateTab(button.dataset.tab);
  });
  $$("#leaderboard th[data-sort]").forEach((header) => {
    header.addEventListener("click", () => {
      const key = header.dataset.sort;
      if (state.sortKey === key) state.sortDir *= -1;
      else {
        state.sortKey = key;
        state.sortDir = ["latency_p50_ms", "cost_usd"].includes(key) ? 1 : -1;
      }
      renderLeaderboard();
    });
  });
  $("#caseSearch").addEventListener("input", (event) => {
    state.filters.q = event.target.value;
    renderCaseList();
    scheduleUrlState();
  });
  $("#taskFilter").addEventListener("change", (event) => {
    state.filters.task = event.target.value;
    renderCaseList();
    writeUrlState();
  });
  $("#sourceFilter").addEventListener("change", (event) => {
    state.filters.source = event.target.value;
    renderCaseList();
    writeUrlState();
  });
  $("#spreadOnly").addEventListener("change", (event) => {
    state.filters.spreadOnly = event.target.checked;
    renderCaseList();
    ensureActiveCaseVisible();
    if (state.activeCase) renderCaseView();
    writeUrlState();
  });
  $("#spreadList").addEventListener("click", (event) => {
    const row = event.target.closest("[data-spread-case]");
    if (!row) return;
    openSignificantCase(row.dataset.spreadCase);
  });
  $("#spreadViewAll").addEventListener("click", () => {
    if (selectedModelIds().length < MIN_MODELS_FOR_SPREAD) {
      activateTab("explorer");
      return;
    }
    state.filters = { q: "", task: "", source: "", spreadOnly: true };
    syncFilterControls();
    activateTab("explorer");
  });
  $("#caseList").addEventListener("click", (event) => {
    const button = event.target.closest("[data-case-id]");
    if (!button) return;
    state.activeCase = button.dataset.caseId;
    renderCaseList();
    renderCaseView();
    writeUrlState();
  });
  $("#compareCaseTrigger").addEventListener("click", toggleCompareCase);
  $("#compareCaseSearch").addEventListener("input", (event) => {
    state.compareCaseQuery = event.target.value;
    renderCompareCaseList();
  });
  $("#compareCaseSearch").addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      $("#compareCaseList .case-option")?.focus();
    }
    if (event.key === "Enter") {
      const first = $("#compareCaseList .case-option");
      if (first) {
        event.preventDefault();
        first.click();
      }
    }
  });
  $("#compareCaseList").addEventListener("click", (event) => {
    const option = event.target.closest("[data-compare-case]");
    if (option) selectCompareCase(option.dataset.compareCase);
  });
  $("#compareCaseList").addEventListener("keydown", (event) => {
    const options = $$("#compareCaseList .case-option");
    const index = options.indexOf(document.activeElement);
    if (event.key === "ArrowDown") {
      event.preventDefault();
      options[Math.min(options.length - 1, index + 1)]?.focus();
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      if (index <= 0) $("#compareCaseSearch")?.focus();
      else options[index - 1]?.focus();
    }
  });
  document.addEventListener("click", (event) => {
    if (!event.target.closest("#compareCaseCombobox")) closeCompareCase();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !$("#compareCasePopover")?.hidden) {
      closeCompareCase();
      $("#compareCaseTrigger")?.focus();
    }
  });
  window.addEventListener("hashchange", () => activateTab(location.hash.slice(1)));
}

function syncFilterControls() {
  $("#caseSearch").value = state.filters.q;
  $("#taskFilter").value = state.filters.task;
  $("#sourceFilter").value = state.filters.source;
  $("#spreadOnly").checked = state.filters.spreadOnly;
}

function ensureActiveCaseVisible() {
  const cases = filteredCases();
  if (!cases.length || cases.some((caseData) => caseData.id === state.activeCase)) return false;
  state.activeCase = cases[0].id;
  return true;
}

function openSignificantCase(caseId) {
  state.filters = { q: "", task: "", source: "", spreadOnly: true };
  syncFilterControls();
  state.activeCase = caseId;
  activateTab("explorer");
}

function refreshModelViews() {
  if (state.selectedModels.size < MIN_MODELS_FOR_SPREAD) state.filters.spreadOnly = false;
  syncFilterControls();
  if (state.tab === "explorer") {
    renderCaseList();
    ensureActiveCaseVisible();
    if (state.activeCase) renderCaseView();
  }
  if (state.tab === "compare") {
    renderCompareCaseSelect();
    renderCompare();
  }
  renderSpreadList();
  renderCompareModelChips();
  writeUrlState();
}

function renderCompareModelChips() {
  renderModelChips($("#compareModels"), state.selectedModels, (modelId) => {
    if (state.selectedModels.has(modelId)) state.selectedModels.delete(modelId);
    else state.selectedModels.add(modelId);
    refreshModelViews();
  });
}

async function loadResults() {
  const candidates = ["results.json", "results/latest.json"];
  let lastError = null;
  for (const url of candidates) {
    try {
      const response = await fetch(url, { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return await response.json();
    } catch (error) {
      lastError = error;
    }
  }
  throw lastError || new Error("no results");
}

function renderFatal(error) {
  document.querySelector("main").innerHTML = `
    <section class="panel" style="margin-top:40px">
      <div class="empty-state">
        <div class="empty-icon">!</div>
        <h3>还没有可展示的评测结果</h3>
        <p>${escapeHtml(error.message)}</p>
    <p style="margin-top:14px">运行：<code>python run_benchmark.py --models deepseek-flash,gemini-4-neon,glm-5.3-flash,gpt-6.1-sol,claude-opus-5-5,hy4flash-free</code></p>
      </div>
    </section>
  `;
}

async function init() {
  try {
    state.data = await loadResults();
  } catch (error) {
    renderFatal(error);
    return;
  }
  const cases = state.data.cases || [];
  const models = state.data.models || [];
  const params = new URLSearchParams(location.search);
  const known = new Set(models.map((model) => model.model_id));

  const requestedModels = (params.get("models") || "").split(",").filter(Boolean);
  const chosenModels = requestedModels.filter((id) => known.has(id));
  const defaultModels = DEFAULT_COMPARE_MODELS.filter((id) => known.has(id));
  const fallbackModels = [...models]
    .sort((a, b) => (b.avg_overall || 0) - (a.avg_overall || 0))
    .slice(0, 3)
    .map((model) => model.model_id);
  state.selectedModels = new Set(
    chosenModels.length ? chosenModels : defaultModels.length >= 2 ? defaultModels : fallbackModels,
  );

  state.filters.q = params.get("q") || "";
  state.filters.task = params.get("task") || "";
  state.filters.source = params.get("source") || "";
  state.filters.spreadOnly = params.get("spread") === "1";

  const significant = selectedSignificant();
  const requestedCase = params.get("case");
  const requestedCompare = params.get("compare");
  state.compareCase =
    requestedCompare && cases.some((item) => item.id === requestedCompare)
      ? requestedCompare
      : significant.list[0]?.caseData.id || cases[0]?.id || null;
  state.activeCase =
    requestedCase && cases.some((item) => item.id === requestedCase)
      ? requestedCase
      : state.compareCase;

  renderHero();
  renderLeaderboard();
  renderMetricBars();
  renderHeatmap();
  renderDonut();
  renderFilters();
  syncFilterControls();
  renderCaseList();
  renderSpreadList();
  renderCompareCaseSelect();
  renderCompareModelChips();
  renderAvailability();
  renderRunAlert();
  bind();
  if (state.activeCase) renderCaseView();
  activateTab(params.get("tab") || location.hash.slice(1) || "overview");
}

init();
