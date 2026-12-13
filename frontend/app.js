const $ = (s) => document.querySelector(s);
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
let module = localStorage.getItem("flowradar.module") || "pipeline";
if (!["pipeline", "trending", "tools"].includes(module)) module = "pipeline";
let projects = [],
  settings = {},
  jobList = [],
  filter = "all",
  toastTimer,
  refreshVersion = 0;
const projectCache = {};
async function api(path, method = "GET", body) {
  const options = { method };
  if (body !== undefined) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(body);
  }
  const response = await fetch("/api" + path, options);
  const data = await response.json();
  if (!response.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : JSON.stringify(data.detail),
    );
  return data;
}
function toast(message, error = false) {
  clearTimeout(toastTimer);
  $("#toast").textContent = message;
  $("#toast").className = error ? "error" : "";
  $("#toast").hidden = false;
  toastTimer = setTimeout(() => ($("#toast").hidden = true), 5000);
}
function bind(selector, callback) {
  $(selector).onclick = async (e) => {
    const button = e.currentTarget;
    button.disabled = true;
    try {
      await callback(e);
    } catch (error) {
      toast(error.message, true);
    } finally {
      button.disabled = false;
    }
  };
}
function modal(title, content) {
  $("#modal-title").textContent = title;
  $("#modal-content").innerHTML = content;
  if (!$("#modal").open) $("#modal").showModal();
}
$("#close-modal").onclick = () => $("#modal").close();
$("#modal").onclick = (e) => {
  if (e.target === $("#modal")) {
    const rect = $("#modal").getBoundingClientRect();
    if (
      e.clientX < rect.left ||
      e.clientX > rect.right ||
      e.clientY < rect.top ||
      e.clientY > rect.bottom
    )
      $("#modal").close();
  }
};
function safeUrl(value) {
  try {
    const u = new URL(value);
    return ["https:", "http:"].includes(u.protocol) &&
      !u.username &&
      !u.password
      ? u.href
      : null;
  } catch {
    return null;
  }
}
const count = (n) =>
  new Intl.NumberFormat("en", {
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(n || 0);
const projectName = (p) => p.full_name.split("/").pop();
function logo(p) {
  return `<span class="project-logo v${p.id % 4}" aria-hidden="true">${esc(projectName(p).slice(0, 1).toUpperCase())}</span>`;
}
function score(p) {
  return Object.keys(p.score_breakdown || {}).length ? p.score : "—";
}
function favorite(p) {
  return `<button class="save-button ${p.is_saved ? "saved" : ""}" data-save="${p.id}" aria-label="${p.is_saved ? "取消收藏" : "收藏"} ${esc(projectName(p))}" aria-pressed="${!!p.is_saved}" title="${p.is_saved ? "取消收藏" : "收藏项目"}">${p.is_saved ? "★" : "☆"}</button>`;
}
function linksFor(p) {
  return (p.access_links || []).filter((x) => safeUrl(x.url));
}
function repoLink(p) {
  return linksFor(p).find((x) => x.kind === "repository");
}
function entryLink(p) {
  const links = linksFor(p);
  return (
    links.find((x) => x.kind === "deploy") ||
    links.find((x) => x.kind === "deploy_docs") ||
    links.find((x) => x.kind === "demo") ||
    links.find((x) => x.kind === "homepage") ||
    links.find((x) => x.kind === "docs")
  );
}
function anchor(url, label, classes = "") {
  return `<a class="${classes}" href="${esc(safeUrl(url))}" target="_blank" rel="noopener noreferrer">${esc(label)} <span aria-hidden="true">↗</span></a>`;
}
function deployTags(p) {
  const raw = p.deploy_level || "",
    readme = p.readme_excerpt || "";
  const tags = module === "tools" ? ["平台 / 通用工具"] : [];
  if (/docker/i.test(raw) || /docker (compose|run)/i.test(readme))
    tags.push("Docker 部署");
  if (module !== "tools" && /n8n/i.test(p.full_name + " " + raw))
    tags.push("n8n 工作流");
  if (/dify/i.test(p.full_name + " " + raw)) tags.push("Dify");
  if (/webui|web ui|可视化/i.test(raw + " " + p.hook)) tags.push("可视化界面");
  if (/api|接口/i.test(p.hook)) tags.push("API 接入");
  if (!tags.length)
    tags.push(
      /高/.test(raw)
        ? "需配置运行环境"
        : /低/.test(raw)
          ? "较低部署门槛"
          : "查看部署说明",
    );
  return tags.slice(0, 3);
}
function pipelineCard(p) {
  const repo = repoLink(p),
    entry = entryLink(p),
    extra = linksFor(p).filter((x) => x !== repo && x !== entry);
  const title = repo ? anchor(repo.url, projectName(p)) : esc(projectName(p));
  const caution =
    p.cons_warning || "运行前请核对项目文档、所需密钥与运行环境。";
  const w = p.workflow_json || {};
  const flow = w.eligible
    ? `<div class="workflow-summary"><p><b>输入</b><span title="${esc(w.input)}">${esc(w.summary_input || w.input)}</span></p><p><b>处理</b><span title="${esc((w.steps || []).join(" → "))}">${(w.summary_steps || w.steps || []).map(esc).join(" → ")}</span></p><p><b>产出</b><span title="${esc(w.output)}">${esc(w.summary_output || w.output)}</span></p></div>`
    : "";
  return `<article class="project-card"><div class="project-heading">${logo(p)}<div class="project-identity"><h2>${title}</h2><div class="owner">${esc(p.full_name.split("/")[0])} / ${esc(projectName(p))}</div></div><div class="score">${score(p)}<small>综合评分</small></div></div><p class="description" title="${esc(p.hook)}">${esc(p.hook || "项目说明待补充，可先查看仓库文档。")}</p>${flow}<div class="tags">${p.score >= 80 ? '<span class="tag green">值得一试</span>' : ""}${deployTags(
    p,
  )
    .map((t) => `<span class="tag">${esc(t)}</span>`)
    .join(
      "",
    )}</div><div class="project-metrics"><span>☆ <strong>${count(p.stars)}</strong> Stars</span><span title="Stars 除以创建天数，并非最近一天新增">↗ ${count(p.star_velocity)} Stars / 天均</span><span class="video">${p.video_max_views ? "视频热度 " + count(p.video_max_views) : "视频热度待验证"}</span></div><details><summary>部署门槛与使用注意</summary><p>${esc(p.deploy_level || "部署方式待确认")}<br>${esc(caution)}</p>${extra.length ? `<div class="extra-links">${extra.map((l) => anchor(l.url, l.label)).join("")}</div>` : ""}</details><div class="project-actions">${repo ? anchor(repo.url, repo.label, entry ? "" : "main-link") : '<span class="no-link">暂无项目链接</span>'}${entry ? anchor(entry.url, entry.label, "main-link") : ""}${favorite(p)}</div></article>`;
}
function trendRow(p, index) {
  const repo = repoLink(p),
    entry = entryLink(p),
    target = repo || entry;
  return `<article class="trend-row"><span class="rank ${index < 3 ? "top" : ""}">${String(index + 1).padStart(2, "0")}</span><div class="trend-project"><div class="project-heading">${logo(p)}<div class="project-identity"><h2>${target ? anchor(target.url, projectName(p)) : esc(projectName(p))}</h2><div class="owner">${esc(p.full_name)}</div></div></div><div class="trend-description" title="${esc(p.hook)}">${esc(p.hook || "暂无描述")}</div></div><div class="trend-number trend-stars">${count(p.stars)}<small>Stars</small></div><div class="trend-number trend-velocity" title="Stars 除以创建天数，并非最近一天新增">+${count(p.star_velocity)}<small>Stars / 天均</small></div><div class="trend-score">${score(p)}</div><div class="trend-actions">${target ? anchor(target.url, repo ? "项目仓库" : target.label) : '<span class="no-link">暂无链接</span>'}${favorite(p)}</div></article>`;
}
function render() {
  const query = $("#search").value.trim().toLowerCase();
  let items = projects.filter(
    (p) =>
      (filter !== "high" || p.score >= 80) &&
      (filter !== "saved" || p.is_saved) &&
      [p.full_name, p.hook, p.deploy_level]
        .join(" ")
        .toLowerCase()
        .includes(query),
  );
  const order = $("#sort").value;
  items.sort((a, b) =>
    order === "stars"
      ? b.stars - a.stars
      : order === "velocity"
        ? b.star_velocity - a.star_velocity
        : order === "newest"
          ? b.id - a.id
          : b.score - a.score || b.stars - a.stars,
  );
  $("#stat-total").textContent = projects.length;
  $("#stat-high").textContent = projects.filter((p) => p.score >= 80).length;
  $("#stat-links").textContent = projects.filter((p) =>
    linksFor(p).some((x) =>
      ["deploy", "deploy_docs", "demo", "homepage"].includes(x.kind),
    ),
  ).length;
  $("#tab-total").textContent = projects.length;
  $("#tab-saved").textContent = projects.filter((p) => p.is_saved).length;
  $("#results-summary").textContent =
    `${filter === "saved" ? "我的收藏" : filter === "high" ? "综合评分 ≥ 80" : "全部项目"} · ${items.length} 个结果`;
  $("#board").className = module !== "trending" ? "project-grid" : "trend-list";
  if (!items.length) {
    $("#board").innerHTML =
      `<div class="empty"><b>${filter === "saved" ? "☆" : "⌕"}</b>${filter === "saved" ? "还没有收藏项目" : query ? "没有找到匹配的项目" : "暂时没有符合条件的项目"}<p>${filter === "saved" ? "点击项目旁的星标，下次更容易找到。" : "试试调整筛选条件，或发现一批新项目。"}</p></div>`;
    return;
  }
  $("#board").innerHTML =
    module !== "trending"
      ? items.map(pipelineCard).join("")
      : `<div class="trend-head"><span>#</span><span>项目 / 它能做什么</span><span class="trend-stars">社区关注</span><span class="trend-velocity">平均增长</span><span>评分</span><span style="text-align:right">项目入口</span></div>${items.map(trendRow).join("")}`;
}
function updateModule() {
  const info = {
    pipeline: {
      name: "可落地流水线",
      eyebrow: "COMPLETE WORKFLOWS, READY TO RUN",
      heading: "输入到产出，<span>一条完整流水线。</span>",
      description: "只收录已有完整业务闭环、运行文件和部署说明的自动化方案。",
      hint: "已核对运行文件与部署说明 · 尚未在本机执行",
    },
    trending: {
      name: "热门黑马",
      eyebrow: "SMALL PROJECTS. BIG POTENTIAL.",
      heading: "下一个好工具，<span>先发现。</span>",
      description: "从开源社区的新变化中，挑选值得关注和实际体验的项目。",
      hint: "新锐开源项目 · 按关注度与实用价值发现",
    },
    tools: {
      name: "重要工具",
      eyebrow: "YOUR TOOLBOX, FOR LATER",
      heading: "重要的工具，<span>先收在这里。</span>",
      description:
        "通用平台、框架和组件单独保存，有时间再研究，不混进完整工作流。",
      hint: "平台与通用工具 · 保留仓库与部署入口",
    },
  }[module];
  for (const name of ["pipeline", "trending", "tools"])
    $("#nav-" + name).classList.toggle("active", module === name);
  $("#breadcrumb").textContent = info.name;
  $("#eyebrow").textContent = info.eyebrow;
  $("#heading").innerHTML = info.heading;
  $("#subheading").textContent = info.description;
  $("#view-description").textContent = info.hint;
  $("#scan").hidden = module === "tools";
  $("#manual").textContent = module === "tools" ? "＋ 添加工具" : "＋ 添加项目";
}
async function refresh() {
  const version = ++refreshVersion,
    current = module;
  const list = await api("/projects?module=" + current);
  if (version !== refreshVersion || current !== module) return;
  projects = list;
  projectCache[current] = list;
  $("#count-" + current).textContent = list.length;
  render();
}
async function loadCounts() {
  await Promise.all(
    ["pipeline", "trending", "tools"]
      .filter((name) => name !== module)
      .map(async (name) => {
        const list = await api("/projects?module=" + name);
        projectCache[name] = list;
        $("#count-" + name).textContent = list.length;
      }),
  );
}
async function loadSettings() {
  settings = await api("/settings");
  $("#key-banner").hidden = settings.ai_configured;
  $("#schedule-summary").textContent = settings.schedule_enabled
    ? `每日 ${String(settings.schedule_hour).padStart(2, "0")}:00 自动更新`
    : "自动更新未开启";
  $("#schedule-open").title = settings.next_scan_at
    ? "下次更新：" +
      new Date(settings.next_scan_at).toLocaleString("zh-CN", {
        timeZone: "Asia/Shanghai",
        hour12: false,
      })
    : "设置网页后台每日扫描";
}
function jobReport(j) {
  const r = j.report,
    scans =
      j.module === "daily" ? Object.entries(r.scans || {}) : [[j.module, r]],
    errors = [
      ...(r.errors || []),
      ...(j.module === "daily" ? scans.flatMap(([, s]) => s.errors || []) : []),
    ];
  return `${scans.map(([m, s]) => `<p class="hint">${m === "pipeline" ? "流水线" : "热门黑马"}：新增 ${s.added || 0} 个，跳过 ${s.skipped || 0} 个${s.tools_added ? `，转存重要工具 ${s.tools_added} 个` : ""}</p>`).join("")}${errors.map((e) => `<p class="warning">${esc(typeof e === "string" ? e : e.message || "更新未完成，请稍后重试")}</p>`).join("")}`;
}
function displayJobs() {
  modal(
    "项目更新记录",
    jobList.length
      ? jobList
          .map(
            (j) =>
              `<section class="job"><b>${esc({ daily: "双模块每日更新", pipeline: "流水线扫描", trending: "热门黑马扫描" }[j.module] || j.module)} · ${esc({ running: "更新中", done: "已完成", failed: "未完成" }[j.state] || j.state)}</b><p class="hint">${new Date(j.created_at).toLocaleString("zh-CN")}</p>${jobReport(j)}</section>`,
          )
          .join("")
      : '<div class="empty">还没有更新记录<p>发现新项目后，结果会记录在这里。</p></div>',
  );
}
async function jobs() {
  jobList = await api("/jobs");
  const active = jobList.find((j) => j.state === "running");
  $("#job-banner").hidden = !active;
  if (active)
    $("#job-banner").textContent =
      "◌ 正在扫描项目、读取部署入口并评分，完成后会自动更新列表。";
  $("#scan").disabled = !!active;
  return !!active;
}
async function switchModule(next) {
  module = next;
  localStorage.setItem("flowradar.module", next);
  filter = "all";
  $("#search").value = "";
  document.querySelectorAll("[data-filter]").forEach((b) => {
    b.classList.toggle("selected", b.dataset.filter === "all");
    b.setAttribute("aria-selected", b.dataset.filter === "all");
  });
  updateModule();
  if (projectCache[next]) {
    projects = projectCache[next];
    render();
  }
  await refresh();
}
bind("#nav-pipeline", () => switchModule("pipeline"));
bind("#nav-trending", () => switchModule("trending"));
bind("#nav-tools", () => switchModule("tools"));
bind("#refresh", async () => {
  await refresh();
  await jobs();
});
$("#search").oninput = render;
$("#sort").onchange = render;
document.querySelectorAll("[data-filter]").forEach(
  (button) =>
    (button.onclick = () => {
      filter = button.dataset.filter;
      document.querySelectorAll("[data-filter]").forEach((b) => {
        b.classList.toggle("selected", b === button);
        b.setAttribute("aria-selected", b === button);
      });
      render();
    }),
);
bind("#show-jobs", async () => {
  await jobs();
  displayJobs();
});
bind("#scan", async () => {
  await api("/scan/" + module, "POST");
  toast("正在发现新项目，可在更新记录中查看结果");
  await jobs();
});
bind("#manual", async () => {
  modal(
    "添加一个自动化项目",
    '<p class="hint">粘贴 GitHub 仓库首页或项目链接，也可以补充技术方案。系统会读取说明并评估。</p><label class="field">项目链接 / 方案说明<textarea id="manual-text" rows="5" placeholder="https://github.com/owner/repository"></textarea></label><div class="form-actions"><button id="submit-manual" class="primary">添加到当前模块</button></div>',
  );
  bind("#submit-manual", async () => {
    const added = await api("/projects/manual", "POST", {
      module,
      text: $("#manual-text").value,
    });
    $("#modal").close();
    await refresh();
    await loadCounts();
    toast(
      added.module === "tools" && module !== "tools"
        ? "这是平台或通用组件，已保存到重要工具。"
        : "项目已添加",
    );
  });
});
$("#board").onclick = async (event) => {
  const button = event.target.closest("[data-save]");
  if (!button) return;
  const p = projects.find((p) => p.id === Number(button.dataset.save));
  button.disabled = true;
  try {
    const saved = await api(`/projects/${p.id}/saved`, "PATCH", {
      saved: !p.is_saved,
    });
    projects = projects.map((p) => (p.id === saved.id ? saved : p));
    projectCache[module] = projects;
    render();
  } catch (error) {
    toast(error.message, true);
    button.disabled = false;
  }
};

async function showSettings() {
  await loadSettings();
  const providerFields = `<label class="field">模型服务<select id="provider"><option value="deepseek" ${settings.provider === "deepseek" ? "selected" : ""}>DeepSeek 官方</option><option value="soclaas" ${settings.provider === "soclaas" ? "selected" : ""}>NUS SoCLaaS 学校网关</option></select></label><p class="hint">SoCLaaS 可直接读取本机 SOCLAAS_API_KEY，无需复制密钥。切换服务后自动读取该密钥可用的聊天模型。</p>`;
  modal(
    "模型与自动更新设置",
    `<p class="hint">密钥仅保存在本机数据库，读取接口不返回密钥。留空保持现有密钥；勾选清除后移除本机保存值。环境变量另行管理。</p><label class="field">DeepSeek API Key ${settings.deepseek_configured ? "（已配置）" : ""}<input id="deepseek-key" type="password" autocomplete="new-password" placeholder="sk-…"></label><label class="hint"><input type="checkbox" id="clear-deepseek"> 清除已保存的 DeepSeek 密钥</label><label class="field">模型名称<input id="model" value="${esc(settings.model)}"></label><label class="field">GitHub Token ${settings.github_configured ? "（已配置）" : ""}<input id="github-key" type="password" autocomplete="new-password" placeholder="可选，提高仓库抓取额度"></label><label class="hint"><input type="checkbox" id="clear-github"> 清除已保存的 GitHub Token</label><label class="field">流水线检索公式（每行一条，留空使用默认检索词）<textarea id="queries">${esc(settings.pipeline_queries.join("\n"))}</textarea></label><div class="inline"><label class="field">流水线四项权重，逗号分隔<input id="wp" value="${settings.weights_pipeline.join(",")}"></label><label class="field">黑马四项权重，逗号分隔<input id="wt" value="${settings.weights_trending.join(",")}"></label></div><p class="hint">流水线：闭环 / 部署可复现 / 自动化 / 文档维护；黑马：痛点 / 平替 / 画面 / 视频。各组总和为一百。</p><div class="inline"><label class="field">每次最多新增项目<input id="scan-limit" type="number" min="1" max="30" value="${settings.scan_limit}"></label><label class="field">每日扫描时间（北京时间，小时）<input id="schedule-hour" type="number" min="0" max="23" value="${settings.schedule_hour}"></label></div><label class="hint"><input id="schedule-enabled" type="checkbox" ${settings.schedule_enabled ? "checked" : ""}> 启用每日扫描（需要本机服务持续运行）</label><div class="form-actions"><button class="primary" id="save-settings">保存设置</button></div>`,
  );
  $("#modal-content").insertAdjacentHTML("afterbegin", providerFields);
  $("#model").outerHTML =
    '<select id="model" aria-label="模型名称" aria-describedby="models-hint"><option value="">正在读取可用模型…</option></select>';
  const modelSelect = $("#model");
  modelSelect
    .closest("label")
    .insertAdjacentHTML(
      "afterend",
      '<div class="model-tools"><span id="models-hint" class="hint" role="status"></span><button id="refresh-models" type="button">↻ 刷新模型</button></div>',
    );
  const modelHint = $("#models-hint"),
    refreshModelsButton = $("#refresh-models");
  const preferredModels = { [settings.provider]: settings.model };
  let displayedProvider = settings.provider,
    modelsRequest = 0,
    modelsLoading = false;
  const refreshModels = async () => {
    const version = ++modelsRequest;
    const provider = $("#provider").value;
    const preferred = modelSelect.value || preferredModels[provider];
    const body = { provider };
    if ($("#clear-deepseek").checked) body.api_key = "";
    else if ($("#deepseek-key").value.trim())
      body.api_key = $("#deepseek-key").value.trim();
    modelsLoading = true;
    modelSelect.disabled = true;
    refreshModelsButton.disabled = true;
    modelHint.textContent = "正在从所选服务读取聊天模型…";
    try {
      const result = await api("/models", "POST", body);
      if (version !== modelsRequest || $("#model") !== modelSelect) return;
      modelSelect.innerHTML = result.models
        .map(
          (m) =>
            `<option value="${esc(m.id)}">${esc(m.name === m.id ? m.id : m.name + " · " + m.id)}</option>`,
        )
        .join("");
      const selected = result.models.some((m) => m.id === preferred);
      if (selected) modelSelect.value = preferred;
      else if (preferred && preferred === preferredModels[provider]) {
        modelSelect.insertAdjacentHTML(
          "afterbegin",
          `<option value="${esc(preferred)}" disabled>${esc(preferred)}（当前不可用，请重新选择）</option>`,
        );
        modelSelect.value = preferred;
      }
      modelHint.textContent =
        selected || !preferred
          ? `已读取 ${result.models.length} 个可用聊天模型。`
          : "当前配置的模型已不在可用列表中，请选择一个模型后保存。";
    } catch (error) {
      if (version !== modelsRequest || $("#model") !== modelSelect) return;
      const existing =
        provider === settings.provider ? preferredModels[provider] : "";
      modelSelect.innerHTML = existing
        ? `<option value="${esc(existing)}">${esc(existing)}（保留当前配置）</option>`
        : '<option value="">请配置密钥后刷新模型列表</option>';
      modelHint.textContent = `读取失败：${error.message}${existing ? " 当前配置已保留，可刷新重试。" : ""}`;
    } finally {
      if (version === modelsRequest && $("#model") === modelSelect) {
        modelsLoading = false;
        modelSelect.disabled = false;
        refreshModelsButton.disabled = false;
      }
    }
  };
  refreshModelsButton.onclick = refreshModels;
  $("#deepseek-key").onchange = refreshModels;
  $("#clear-deepseek").onchange = refreshModels;
  const keyLabel = $("#deepseek-key").closest("label");
  const keyLabelText = keyLabel.firstChild;
  const clearLabelText = $("#clear-deepseek").nextSibling;
  const updateProvider = (resetModel = false) => {
    if (
      resetModel &&
      modelSelect.value &&
      !modelSelect.selectedOptions[0]?.disabled
    )
      preferredModels[displayedProvider] = modelSelect.value;
    const school = $("#provider").value === "soclaas";
    const configured = school
      ? settings.soclaas_configured
      : settings.deepseek_configured;
    keyLabelText.textContent = `${school ? "SoCLaaS" : "DeepSeek"} API Key${configured ? "（已配置，可留空）" : ""}`;
    clearLabelText.textContent = ` 清除已保存的 ${school ? "SoCLaaS" : "DeepSeek"} 密钥`;
    $("#deepseek-key").value = "";
    $("#clear-deepseek").checked = false;
    displayedProvider = $("#provider").value;
    const preferred = preferredModels[displayedProvider];
    modelSelect.innerHTML = preferred
      ? `<option value="${esc(preferred)}">${esc(preferred)}</option>`
      : '<option value="">正在读取可用模型…</option>';
    refreshModels();
  };
  $("#provider").onchange = () => updateProvider(true);
  updateProvider();
  $("#schedule-enabled").nextSibling.textContent =
    " 启用网页后台每日更新（关闭网页后仍运行，需要后台服务保持运行）";
  bind("#save-settings", async () => {
    if (modelsLoading) throw Error("模型列表正在读取，请稍候再保存。");
    if (!modelSelect.value || modelSelect.selectedOptions[0]?.disabled)
      throw Error("请从下拉列表选择可用的聊天模型。");
    const body = {
      provider: $("#provider").value,
      model: $("#model").value,
      pipeline_queries: $("#queries")
        .value.split("\n")
        .map((s) => s.trim())
        .filter(Boolean),
      weights_pipeline: $("#wp").value.split(/[,，]/).map(Number),
      weights_trending: $("#wt").value.split(/[,，]/).map(Number),
      scan_limit: Number($("#scan-limit").value),
      schedule_hour: Number($("#schedule-hour").value),
      schedule_enabled: $("#schedule-enabled").checked,
      auto_script: false,
      score_threshold: settings.score_threshold || 80,
    };
    if ($("#deepseek-key").value || $("#clear-deepseek").checked)
      body[body.provider === "soclaas" ? "soclaas_key" : "deepseek_key"] = $(
        "#clear-deepseek",
      ).checked
        ? ""
        : $("#deepseek-key").value;
    if ($("#github-key").value || $("#clear-github").checked)
      body.github_token = $("#clear-github").checked
        ? ""
        : $("#github-key").value;
    await api("/settings", "PUT", body);
    $("#modal").close();
    await loadSettings();
    toast("设置已保存");
  });
}
bind("#settings", showSettings);
bind("#schedule-open", showSettings);
bind("#configure", showSettings);

updateModule();
await Promise.all([refresh(), loadSettings(), jobs(), loadCounts()]).catch(
  (error) => toast(error.message, true),
);
let polling = false;
setInterval(async () => {
  if (polling || document.hidden) return;
  polling = true;
  try {
    const wasRunning = jobList.some((j) => j.state === "running"),
      running = await jobs();
    if ((wasRunning || running) && !$("#modal").open) await refresh();
    if (wasRunning && !running) {
      await loadCounts();
      await loadSettings();
      toast("项目列表已更新");
    }
  } catch {
  } finally {
    polling = false;
  }
}, 5000);
