const $ = (s) => document.querySelector(s),
  esc = (s) =>
    String(s ?? "").replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );
let module = "pipeline",
  projects = [],
  settings = {},
  jobList = [],
  toastTimer;
async function api(path, method = "GET", body) {
  const opt = { method };
  if (body instanceof FormData) opt.body = body;
  else if (body !== undefined) {
    opt.headers = { "Content-Type": "application/json" };
    opt.body = JSON.stringify(body);
  }
  const r = await fetch("/api" + path, opt);
  const d = await r.json();
  if (!r.ok)
    throw Error(
      typeof d.detail === "string" ? d.detail : JSON.stringify(d.detail),
    );
  return d;
}
function toast(message, error = false) {
  clearTimeout(toastTimer);
  $("#toast").textContent = message;
  $("#toast").className = error ? "error" : "";
  $("#toast").hidden = false;
  toastTimer = setTimeout(() => ($("#toast").hidden = true), 6500);
}
function bind(id, fn) {
  $(id).onclick = async (e) => {
    const b = e.currentTarget;
    b.disabled = true;
    try {
      await fn(e);
    } catch (error) {
      toast(error.message, true);
    } finally {
      b.disabled = false;
    }
  };
}
function modal(title, content) {
  $("#modal-title").textContent = title;
  $("#modal-content").innerHTML = content;
  if (!$("#modal").open) $("#modal").showModal();
}
$("#close-modal").onclick = () => $("#modal").close();
const names = {
  candidate: "雷达初筛池",
  scripted: "探索剧本待审",
  audio_ready: "配音轨制作",
  ready_for_render: "制片包就绪",
  published: "已发布归档",
  rejected: "已淘汰",
};
const hints = {
  candidate: "01 / DISCOVER",
  scripted: "02 / EXPLORE & WRITE",
  audio_ready: "03 / VOICE & REVIEW",
  ready_for_render: "04 / READY TO RENDER",
  published: "05 / PUBLISHED",
};
const btn = (action, text, id) =>
  `<button data-action="${action}" data-id="${id}">${text}</button>`;
function card(p) {
  let actions = btn("detail", "查看详情", p.id);
  if (p.status === "candidate")
    actions +=
      btn("score", "智能评分", p.id) + btn("script", "生成探索剧本", p.id);
  if (p.status === "scripted")
    actions += btn("edit", "审阅分镜", p.id) + btn("upload", "上传配音", p.id);
  if (p.status === "audio_ready")
    actions +=
      btn("upload", "替换配音", p.id) + btn("package", "打包就绪", p.id);
  if (p.status === "ready_for_render")
    actions +=
      `<a class="tag green" href="/api/projects/${p.id}/package">下载制片包 ↓</a>` +
      btn("publish", "标记已发布", p.id);
  if (["audio_ready", "ready_for_render"].includes(p.status))
    actions += btn("back", "退回剧本", p.id);
  if (p.status === "rejected") actions += btn("restore", "恢复到初筛", p.id);
  else actions += btn("reject", "淘汰", p.id);
  const heat = p.video_heat_json;
  let heatLabel =
    heat.search_status === "ok" && p.video_max_views === 0
      ? "蓝海线索 · 搜索未命中"
      : p.video_max_views
        ? `视频最高 ${(p.video_max_views / 10000).toFixed(1)} 万播放`
        : "热度待验证";
  return `<article class="card"><div class="card-top"><span>☆ ${p.stars.toLocaleString()} · ${p.star_velocity}/天</span><span class="score">${Object.keys(p.score_breakdown).length ? p.score : "—"}<small> /100</small></span></div><h3>${esc(p.full_name)}</h3>${p.deploy_level ? `<span class="tag">${esc(p.deploy_level)}</span>` : ""}<span class="tag">${heatLabel}</span><p>${esc(p.hook)}</p>${p.status === "scripted" ? `<span class="tag ${p.qa_warnings_json.length ? "" : "green"}">${p.qa_warnings_json.length ? "⚠ " + p.qa_warnings_json.length + " 项质检提醒" : "✓ 质检通过"}</span>` : ""}${p.status === "ready_for_render" ? "<p>全部制片资产已打包，等待下游渲染器接入。</p>" : ""}${p.status === "published" ? `<p><a href="${esc(safeUrl(p.published_url))}" target="_blank" rel="noopener">查看发布视频 ↗</a></p>` : ""}<p class="warning">⚠ ${esc(p.cons_warning)}</p>${p.audio_json.map((a) => `<audio controls preload="none" src="/api/projects/${p.id}/audio/${encodeURIComponent(a.name)}"></audio><p>配音 ${a.duration_seconds} 秒</p>`).join("")}<div class="card-bottom">${actions}</div></article>`;
}
function safeUrl(value) {
  try {
    const u = new URL(value);
    return ["https:", "http:"].includes(u.protocol) ? u.href : "#";
  } catch {
    return "#";
  }
}
function render() {
  const q = $("#search").value.toLowerCase(),
    filtered = projects.filter((p) =>
      [p.full_name, p.hook, p.deploy_level].join(" ").toLowerCase().includes(q),
    );
  const statuses = [
    "candidate",
    "scripted",
    "audio_ready",
    "ready_for_render",
    "published",
    ...($("#rejected").checked ? ["rejected"] : []),
  ];
  $("#board").style.gridTemplateColumns =
    `repeat(${statuses.length},minmax(232px,1fr))`;
  $("#board").innerHTML = statuses
    .map((s) => {
      const items = filtered.filter((p) => p.status === s);
      return `<div class="column"><div class="column-title"><span class="dot"></span>${names[s]}<b>${items.length}</b></div><div class="column-sub">${hints[s] || "HISTORY / 去重保留"}</div>${items.length ? items.map(card).join("") : `<div class="empty"><b>${s === "candidate" ? "⌕" : "◇"}</b>${s === "candidate" ? "扫描雷达或投喂一个项目" : "等待上一阶段的创作交付"}</div>`}</div>`;
    })
    .join("");
  $("#stat-total").textContent = projects.filter(
    (p) => p.status !== "rejected",
  ).length;
  $("#stat-high").textContent = projects.filter(
    (p) => p.status === "candidate" && p.score >= 80,
  ).length;
  $("#stat-active").textContent = projects.filter((p) =>
    ["scripted", "audio_ready"].includes(p.status),
  ).length;
  $("#stat-ready").textContent = projects.filter(
    (p) => p.status === "ready_for_render",
  ).length;
}
async function refresh() {
  projects = await api(
    `/projects?module=${module}&include_rejected=${$("#rejected").checked}`,
  );
  render();
}
async function loadSettings() {
  settings = await api("/settings");
  $("#key-banner").hidden = settings.ai_configured;
  $("#schedule-summary").textContent = settings.schedule_enabled
    ? `◷ 网页自动更新已开启 · 每天北京时间 ${String(settings.schedule_hour).padStart(2, "0")}:00 扫描两个模块${settings.auto_script ? `，为 ≥${settings.score_threshold} 分项目生成待审剧本` : ""} · 下次：${settings.next_scan_at ? new Date(settings.next_scan_at).toLocaleString("zh-CN", { timeZone: "Asia/Shanghai", hour12: false }) : "等待后台安排"}`
    : "◷ 网页自动更新未开启，可在设置中启用每日扫描与高分项目编剧。";
}
function jobReport(j) {
  const r = j.report;
  const scans =
    j.module === "daily" ? Object.entries(r.scans || {}) : [[j.module, r]];
  const errors = [
    ...(r.errors || []),
    ...(j.module === "daily" ? scans.flatMap(([, s]) => s.errors || []) : []),
  ];
  return `${scans.map(([m, s]) => `<p class="hint">${m === "pipeline" ? "流水线" : "热门黑马"}：新增 ${s.added || 0} 个，跳过 ${s.skipped || 0} 个</p>`).join("")}${r.current_project ? `<p>正在生成剧本：${esc(r.current_project)}</p>` : ""}${(r.scripts || []).map((p) => `<p class="hint">✓ ${esc(p.name)} · ${p.score} 分 · ${p.qa_warnings.length ? "有质检提醒，待审阅" : "质检通过，待审阅"}</p>`).join("")}${errors.map((e) => `<p class="warning">${esc(typeof e === "string" ? e : e.message || "任务出现问题，请重试")}</p>`).join("")}`;
}
async function jobs() {
  jobList = await api("/jobs");
  $("#jobs").innerHTML = jobList.length
    ? jobList
        .map(
          (j) =>
            `<div class="job"><b>${esc({ daily: "双模块每日更新", pipeline: "流水线扫描", trending: "热门黑马扫描" }[j.module] || j.module)} · ${esc({ running: j.report.phase === "scripting" ? "生成剧本中" : "扫描中", done: "已完成", failed: "失败" }[j.state] || j.state)}</b><p class="hint">${new Date(j.created_at).toLocaleString()}</p>${jobReport(j)}</div>`,
        )
        .join("")
    : '<div class="empty">还没有扫描记录。开始扫描后，可在这里查看真实抓取结果与失败原因。</div>';
  const active = jobList.find((j) => j.state === "running");
  $("#job-banner").hidden = !active;
  if (active)
    $("#job-banner").textContent =
      active.report.phase === "scripting"
        ? `◌ 正在为高分候选生成剧本：${active.report.current_project || "准备中"}，结果将自动进入待审看板。`
        : "◌ 雷达正在抓取仓库、验证视频热度并评分，看板会自动更新。";
  $("#scan").disabled = !!active;
}
async function switchModule(m) {
  module = m;
  $("#nav-pipeline").classList.toggle("active", m === "pipeline");
  $("#nav-trending").classList.toggle("active", m === "trending");
  $("#breadcrumb").textContent =
    m === "pipeline" ? "可落地流水线" : "热门黑马项目";
  $("#heading").innerHTML =
    m === "pipeline"
      ? "让好项目，成为好内容<span>。</span>"
      : "捕捉下一个，值得讲的黑马<span>。</span>";
  await refresh();
}
bind("#nav-pipeline", () => switchModule("pipeline"));
bind("#nav-trending", () => switchModule("trending"));
bind("#refresh", async () => {
  await refresh();
  await jobs();
});
$("#search").oninput = render;
$("#rejected").onchange = () => refresh().catch((e) => toast(e.message, true));
$("#show-board").onclick = () => {
  $("#board").hidden = false;
  $("#jobs").hidden = true;
  $("#show-board").className = "selected";
  $("#show-jobs").className = "";
};
$("#show-jobs").onclick = () => {
  $("#board").hidden = true;
  $("#jobs").hidden = false;
  $("#show-board").className = "";
  $("#show-jobs").className = "selected";
  jobs().catch((e) => toast(e.message, true));
};
bind("#scan", async () => {
  await api("/scan/" + module, "POST");
  toast("雷达任务已启动，可在扫描记录中查看进度");
  await jobs();
});
bind("#manual", async () => {
  modal(
    "投喂一个值得探索的灵感",
    `<p class="hint">支持 GitHub 仓库首页、公开论文摘要页链接，或直接粘贴技术说明。PDF 请粘贴摘要。历史项目自动去重。</p><label class="field">仓库链接 / 论文摘要 / 技术想法<textarea id="manual-text" rows="7" placeholder="https://github.com/owner/repo"></textarea></label><div class="form-actions"><button id="submit-manual" class="primary">评估并加入当前模块</button></div>`,
  );
  bind("#submit-manual", async () => {
    await api("/projects/manual", "POST", {
      module,
      text: $("#manual-text").value,
    });
    $("#modal").close();
    toast("已收录项目");
    await refresh();
  });
});
async function showSettings() {
  await loadSettings();
  const providerFields = `<label class="field">模型服务<select id="provider"><option value="deepseek" ${settings.provider === "deepseek" ? "selected" : ""}>DeepSeek 官方</option><option value="soclaas" ${settings.provider === "soclaas" ? "selected" : ""}>NUS SoCLaaS 学校网关</option></select></label><p class="hint">SoCLaaS 可直接读取本机 SOCLAAS_API_KEY，无需复制密钥。切换服务后自动读取该密钥可用的聊天模型。</p>`;
  modal(
    "工作台设置",
    `<p class="hint">密钥仅保存在本机数据库，读取接口不返回密钥。留空保持现有密钥；勾选清除后移除本机保存值。环境变量另行管理。</p><label class="field">DeepSeek API Key ${settings.deepseek_configured ? "（已配置）" : ""}<input id="deepseek-key" type="password" autocomplete="new-password" placeholder="sk-…"></label><label class="hint"><input type="checkbox" id="clear-deepseek"> 清除已保存的 DeepSeek 密钥</label><label class="field">模型名称<input id="model" value="${esc(settings.model)}"></label><label class="field">GitHub Token ${settings.github_configured ? "（已配置）" : ""}<input id="github-key" type="password" autocomplete="new-password" placeholder="可选，提高仓库抓取额度"></label><label class="hint"><input type="checkbox" id="clear-github"> 清除已保存的 GitHub Token</label><label class="field">流水线检索公式（每行一条，留空使用默认检索词）<textarea id="queries">${esc(settings.pipeline_queries.join("\n"))}</textarea></label><div class="inline"><label class="field">流水线四项权重，逗号分隔<input id="wp" value="${settings.weights_pipeline.join(",")}"></label><label class="field">黑马四项权重，逗号分隔<input id="wt" value="${settings.weights_trending.join(",")}"></label></div><p class="hint">流水线：闭环 / 部署 / 变现 / 视频；黑马：痛点 / 平替 / 画面 / 视频。各组总和为一百。</p><div class="inline"><label class="field">每次最多新增项目<input id="scan-limit" type="number" min="1" max="30" value="${settings.scan_limit}"></label><label class="field">每日扫描时间（北京时间，小时）<input id="schedule-hour" type="number" min="0" max="23" value="${settings.schedule_hour}"></label></div><label class="hint"><input id="schedule-enabled" type="checkbox" ${settings.schedule_enabled ? "checked" : ""}> 启用每日扫描（需要本机服务持续运行）</label><div class="form-actions"><button class="primary" id="save-settings">保存设置</button></div>`,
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
  $("#schedule-enabled")
    .closest("label")
    .insertAdjacentHTML(
      "afterend",
      `<p class="hint">每天自动扫描流水线和热门黑马两个模块；候选历史去重，已审阅项目不会被覆盖。结果保存在本机看板与扫描记录中。</p><label class="hint"><input id="auto-script" type="checkbox" ${settings.auto_script ? "checked" : ""}> 扫描后自动为高分新候选生成剧本</label><label class="field">自动编剧最低分<input id="score-threshold" type="number" min="0" max="100" value="${settings.score_threshold}"></label>`,
    );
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
      auto_script: $("#auto-script").checked,
      score_threshold: Number($("#score-threshold").value),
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
function edit(p) {
  modal(
    "分镜双轨编辑 · " + p.full_name,
    `<div class="exploration">${["pain", "analogy", "conclusion"].map((k, i) => `<label class="field">${["现实痛点", "生活类比", "反常识结论"][i]}<textarea class="explore-input" data-key="${k}">${esc(p.exploration_json[k] || "")}</textarea></label>`).join("")}</div>${p.qa_warnings_json.length ? `<p class="warning">${p.qa_warnings_json.map(esc).join("<br>")}</p>` : '<p class="hint">✓ 当前质检通过。修改台词后会重新质检。</p>'}<div class="scene-list">${p.script_json.map((s, i) => `<section class="scene" data-index="${i}"><h4>SCENE ${String(i + 1).padStart(2, "0")} · 第${s.act}幕</h4><div class="inline"><label class="field">幕次<select class="act">${[1, 2, 3, 4].map((a) => `<option ${a === s.act ? "selected" : ""}>${a}</option>`).join("")}</select></label><label class="field">参考时长（秒）<input class="duration" type="number" min="0.1" value="${Number(s.duration_seconds) || 5}" step="0.1"></label></div><label class="field">口播净化轨 <span class="count"></span><textarea class="voice">${esc(s.voiceover_clean)}</textarea></label><label class="field">画面字幕轨<textarea class="subtitle">${esc(s.subtitle_text)}</textarea></label><label class="field">视觉分镜指令<textarea class="visual">${esc(s.visual_cue)}</textarea></label></section>`).join("")}</div>${p.titles_json.map((t, i) => `<label class="field">备选标题 ${i + 1}<input class="title-input" value="${esc(t)}"></label>`).join("")}<p class="hint">参考时长只供分镜规划；上传整轨后，交接包会按分镜字数估算逐句时间，实际剪辑仍需对齐。</p><div class="form-actions"><a href="/api/projects/${p.id}/voiceover">下载纯口播稿 ↓</a><button id="save-script" class="primary">保存并重新质检</button></div>`,
  );
  const live = () =>
    document.querySelectorAll(".scene").forEach((el) => {
      const v = el.querySelector(".voice"),
        n = (v.value.match(/[\u4e00-\u9fff]/g) || []).length,
        bad = /[\dA-Za-z%％=+*/<>]/.test(v.value) || n < 12 || n > 20;
      v.classList.toggle("invalid", bad);
      el.querySelector(".count").textContent =
        n + " 字" + (bad ? " · 请调整" : "");
    });
  document.querySelectorAll(".voice").forEach((el) => (el.oninput = live));
  live();
  bind("#save-script", async () => {
    const scenes = [...document.querySelectorAll(".scene")].map((el) => ({
      act: Number(el.querySelector(".act").value),
      voiceover_clean: el.querySelector(".voice").value,
      subtitle_text: el.querySelector(".subtitle").value,
      visual_cue: el.querySelector(".visual").value,
      duration_seconds: Number(el.querySelector(".duration").value),
    }));
    const exploration = Object.fromEntries(
      [...document.querySelectorAll(".explore-input")].map((el) => [
        el.dataset.key,
        el.value,
      ]),
    );
    const titles = [...document.querySelectorAll(".title-input")].map(
      (el) => el.value,
    );
    const saved = await api(`/projects/${p.id}/script`, "PUT", {
      scenes,
      exploration,
      titles,
    });
    toast(
      saved.qa_warnings_json.length
        ? "已保存，仍有质检问题需要修改"
        : "保存成功，质检通过",
    );
    edit(saved);
    await refresh();
  });
}
function upload(p) {
  modal(
    "上传配音 · " + p.full_name,
    `<p class="hint">支持整轨或逐镜配音，上传后自动读取时长。修改剧本需重新配音；支持 MP3、WAV、M4A、OGG、FLAC，最大一百兆。</p><p><a href="/api/projects/${p.id}/voiceover">先下载纯口播稿 ↓</a></p><label class="field">音轨对应<select id="audio-scene"><option value="">整轨配音</option>${p.script_json.map((s, i) => `<option value="${i}">第 ${i + 1} 镜</option>`).join("")}</select></label><div class="drop" id="drop">将配音文件拖到这里，或点击选择<input id="audio-file" type="file" accept="audio/*"></div><div class="form-actions"><button class="primary" id="upload-audio">上传并推进状态</button></div>`,
  );
  let chosen;
  const drop = $("#drop");
  drop.ondragover = (e) => {
    e.preventDefault();
    drop.classList.add("over");
  };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (e) => {
    e.preventDefault();
    drop.classList.remove("over");
    chosen = e.dataTransfer.files[0];
    toast("已选择：" + chosen.name);
  };
  bind("#upload-audio", async () => {
    const file = chosen || $("#audio-file").files[0];
    if (!file) throw Error("请选择音频文件");
    const f = new FormData();
    f.append("file", file);
    if ($("#audio-scene").value !== "")
      f.append("scene_index", $("#audio-scene").value);
    const saved = await api(`/projects/${p.id}/audio`, "POST", f);
    $("#modal").close();
    toast(
      saved.status === "audio_ready"
        ? "配音已就绪"
        : `已保存 ${saved.audio_json.length} 段配音，请继续补齐其余分镜`,
    );
    await refresh();
  });
}
$("#board").onclick = async (e) => {
  const b = e.target.closest("[data-action]");
  if (!b) return;
  const p = projects.find((p) => p.id === Number(b.dataset.id)),
    action = b.dataset.action;
  b.disabled = true;
  try {
    if (action === "edit") edit(p);
    if (action === "upload") upload(p);
    if (action === "score" || action === "script") {
      toast(
        action === "script"
          ? "正在探索并创作剧本，请稍候…"
          : "正在智能评分，请稍候…",
      );
      await api(`/projects/${p.id}/${action}`, "POST");
      toast("已完成");
      await refresh();
    }
    if (action === "package") {
      toast("正在下载真实素材并打包…");
      const d = await api(`/projects/${p.id}/package`, "POST");
      modal(
        "制片包已就绪",
        `<p>已生成标准制片包，等待下游渲染器接入。</p><p class="hint">目录：${esc(d.directory)}</p>${d.asset_failures.length ? `<p class="warning">${d.asset_failures.length} 个素材下载失败，源链接已写入 package.json，交付前请补齐。</p>` : ""}<a href="${d.download}">下载 ZIP 制片包 ↓</a>`,
      );
      await refresh();
    }
    if (["reject", "restore", "back"].includes(action)) {
      await api(`/projects/${p.id}/status`, "PATCH", {
        status:
          action === "reject"
            ? "rejected"
            : action === "restore"
              ? "candidate"
              : "scripted",
      });
      await refresh();
    }
    if (action === "publish") {
      modal(
        "记录发布与复盘",
        `<label class="field">已发布视频链接<input id="published-url" placeholder="https://…"></label><label class="field">复盘记录（播放量、互动、后续改进）<textarea id="review-notes"></textarea></label><div class="form-actions"><button class="primary" id="save-publish">标记已发布</button></div>`,
      );
      bind("#save-publish", async () => {
        await api(`/projects/${p.id}/status`, "PATCH", {
          status: "published",
          published_url: $("#published-url").value,
          review_notes: $("#review-notes").value,
        });
        $("#modal").close();
        await refresh();
        toast("发布记录已保存");
      });
    }
    if (action === "detail") {
      modal(
        p.full_name,
        `<p><a href="${esc(safeUrl(p.url))}" target="_blank" rel="noopener">访问项目来源 ↗</a> <span class="tag">${esc(p.source_channel)}</span></p><p>${esc(p.hook)}</p><p class="hint">变现 / 提效：${esc(p.monetization || "待评估")}</p><p class="warning">${esc(p.cons_warning)}</p><h4>四维评分</h4><pre class="hint">${esc(JSON.stringify(p.score_breakdown, null, 2))}</pre><h4>视频热度证据</h4><p class="hint">${esc(p.video_heat_json.search_status === "ok" ? "已尝试公开平台搜索；结果仅作选题线索。" : "数据未知或平台限制，不能据此判断没有相关视频。")}</p>${(p.video_heat_json.videos || []).map((v) => `<p class="hint"><a href="${esc(safeUrl(v.url))}" target="_blank" rel="noopener">${esc(v.title || v.url)}</a> · ${v.views} 播放</p>`).join("")}<p class="hint">${esc((p.video_heat_json.errors || []).join("；"))}</p><h4>来源摘要</h4><pre class="hint" style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(p.readme_excerpt || "")}</pre>${p.review_notes ? `<h4>发布复盘</h4><p>${esc(p.review_notes)}</p>` : ""}`,
      );
    }
  } catch (error) {
    toast(error.message, true);
  } finally {
    b.disabled = false;
  }
};
await Promise.all([refresh(), loadSettings(), jobs()]).catch((e) =>
  toast(e.message, true),
);
setInterval(async () => {
  try {
    const had = jobList.some((j) => j.state === "running");
    await jobs();
    const active = jobList.some((j) => j.state === "running");
    if (
      (had || active) &&
      !$("#modal").open &&
      ![...document.querySelectorAll("audio")].some((a) => !a.paused)
    )
      await refresh();
    if (had && !jobList.some((j) => j.state === "running")) {
      await loadSettings();
      toast("更新已完成，可查看待审看板与扫描记录");
    }
  } catch {}
}, 5000);
