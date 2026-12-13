# 《FlowRadar Studio》自动化工作流挖掘与视频制片协同平台 · 完整项目落地方案

**文档版本：** V1.0（Web 工程落地版）
**核心架构：** 三阶段解耦 · 人机协同状态机（Human-in-the-Loop）
**模型分工：** DeepSeek（当前：双模块雷达筛选 + 跨平台热度评估 + 叙事编剧） → 人工 / 自选 TTS（中游：配音轨制作） → GPT / Gemini（远期额度恢复：视觉插画生成与视频合成）

---

## 一、 项目定位与核心业务闭环

### 1.1 解决的核心痛点
1. **单纯搬运死路一条：** 跨平台侵权、查重限流，无法沉淀长期账号资产。
2. **纯全自动 AI 视频质量不可控：** 黑盒流水线容易产生“AI 垃圾内容（AI Slop）”，导致开头无聊、音画脱节、TTS 读错缩写。
3. **算力与额度分阶段受限：** 当前仅具备文本与推理能力（DeepSeek），视觉与视频渲染能力（GPT / Gemini）需在后续阶段挂载，因此系统必须在工程层面实现**“上游数据资产囤积”与“下游音画渲染”彻底解耦**。

### 1.2 三阶段流水线状态机

整个 Web 系统围绕以下 **5 个核心状态**流转，任何一步均可由人工在网页端拦截、修改或打回重跑：

| 阶段 | Web 看板状态 | 执行主体 | 核心动作 | 阶段交付物 |
| :--- | :--- | :--- | :--- | :--- |
| **Phase 1**<br>（当前可全量跑通） | `1. candidate`（雷达初筛池）<br>→ `2. scripted`（剧本待审） | **DeepSeek + Web 后端** | 双模块自动抓榜 → 视频平台热度检索 → 四维打分 → 三层探索与四幕双轨编剧 → 规则质检 | 评分报告、三层探索逻辑、双轨分镜脚本、README 真实演示素材链接 |
| **Phase 2**<br>（随时独立完成） | `3. audio_ready`（配音就绪） | **创作者本人 / 自选 TTS** | 下载清洗后的纯口播稿，真人录音或用自选 TTS 合成，上传回网页对应项目 | 标准化 `audio/` 音轨文件夹与逐句时长元数据 |
| **Phase 3**<br>（额度恢复后挂载） | `4. ready_for_render`（待渲染）<br>→ `5. published`（已发布） | **GPT / Gemini + 渲染引擎** | 读取标准化制片包 JSON，结合真实演示图与 AI 原理插画渲染横/竖屏成片 | 16:9（B站/YouTube）与 9:16（抖音/快手/Shorts）成品 MP4 |

---

## 二、 双模块筛选引擎与视频热度评估模型

### 2.1 双模块业务拆分

系统首页顶部设立双模块独立工作台，底层共用数据库但采用**完全独立的检索公式与评价权重**：

| 维度 | 模块一：可落地流水线（主攻 · `pipeline`） | 模块二：热门黑马项目（辅助 · `trending`） |
| :--- | :--- | :--- |
| **核心定位** | **重实用与变现闭环**。寻找能直接跑通业务、自动产内容、替代高价 SaaS 的完整工作流。 | **重流量与传播反差**。捕捉近期全网关注度飙升的新锐 AI 工具与开源平替神器。 |
| **检索数据源** | 1. GitHub Search（`workflow-automation` / `video-automation` / `n8n` / `dify` / `mcp`）<br>2. 关键词检索（`video pipeline` / `auto publish` / `end-to-end`）<br>3. **手动投喂入口**（支持直接粘贴任意 GitHub 链接或论文链接） | 1. GitHub 官方 Trending 日榜与周榜实时抓取<br>2. 30 天内新建且 Stars 大于 200 的黑马新星仓库（剔除老牌巨无霸） |
| **前置硬过滤** | 1. SQLite 历史去重（已抓/已淘汰永不重复）<br>2. 剔除 `awesome-` / `roadmap` / `interview` 等纯文档合集<br>3. 剔除无 README 或长度小于 400 字符的空壳仓库 | 同左，额外增加**日均涨星速度**（`Stars / 创建天数`）计算与排序 |
| **内容切入角度** | 适合 B站/YouTube 中长视频：保姆级工作流拆解、自动化赚钱管线实测 | 适合抖音/快手/Shorts 短视频：60 秒开源神器速递、免费平替昂贵订阅 |

### 2.2 跨平台视频热度联动评价机制（核心亮点）

系统在抓取仓库 README 时，自动执行**“三步视频平台嗅探与外部热度验证”**，并将结果作为重要维度纳入评分：

1. **官方主页嗅探：** 正则扫描 README 中是否包含 **YouTube**（`youtube.com` / `youtu.be`）、**B站**（`bilibili.com/video/BV...`）、**TikTok / 抖音** 链接或“视频教程 / Demo Video”字样。
2. **直链真实数据提取：**
   * 命中 YouTube 链接：解析页面元数据提取真实 `viewCount`（播放量）与标题。
   * 命中 B站 BV 链接：调用 B站公开接口提取播放量、点赞与收藏数。
3. **关联热搜补充验证：** 若项目提及视频平台或进入初筛池，自动以项目核心名称检索 B站关联视频，统计**外网已有相关视频数**与**单条最高播放量**。
   * **高播放量项目（如外网已有 10 万+ 播放）：** 证明市场需求已被验证，适合做本土化深度拆解或差异化切入。
   * **零视频高分项目：** 判定为“未充分挖掘的蓝海首发热题”，在看板上给予高亮提示。

### 2.3 双模块差异化评分卡（满分 100 分）

| 评估维度 | 模块一（可落地流水线）权重 | 模块二（热门黑马项目）权重 | DeepSeek 评估判定标准 |
| :--- | :--- | :--- | :--- |
| **闭环完整度 / 痛点共鸣** | **35 分**（端到端闭环度） | **35 分**（大众痛点共鸣） | 流水线看是否直接产出可用结果；热门项目看普通人能否一秒听懂价值 |
| **部署门槛 / 付费平替力** | **25 分**（一键部署友好度） | **30 分**（付费软件平替力） | 是否有 Docker / WebUI / 现成工作流文件；能否平替高价订阅制工具 |
| **商业变现 / 画面可拍性** | **25 分**（直接变现与提效） | **20 分**（界面与演示动图） | 能否直接用于批量内容生产或副业交付；README 是否自带清晰演示 GIF |
| **关联视频平台热度验证** | **15 分** | **15 分** | 结合外网已有关联视频播放量，评估题材的市场验证度与蓝海潜力 |
| **强制负面预警字段** | **必填 1 条劝退提示** | **必填 1 条劝退提示** | 强制 AI 指出最大短板（如“依赖昂贵 API”、“纯命令行无 UI 画面枯燥”） |

---

## 三、 Web 系统架构与目录规范

### 3.1 技术栈选型（兼顾快速落地与后期扩展）

* **后端服务：** Python 3.11+ / **FastAPI**（轻量、异步高性能、原生支持自动 API 文档）
* **数据存储：** **SQLite**（单文件零配置，便于本地迁移） + 本地文件系统存储标准化制片包
* **前端 Web 界面：**
  * **阶段一（快速启动版）：** 单页现代 Web 应用（HTML5 + TailwindCSS + 原生模块化 JS / Alpine.js），无需复杂构建工具即可运行。
  * **阶段二（标准工程版）：** 前后端分离（Vue 3 / React + Vite + TailwindCSS），直接复用同一套 FastAPI 接口。
* **任务调度：** APScheduler（支持每日定时自动执行雷达扫描并更新看板）。

### 3.2 标准工程目录与“制片交接包”协议

```text
flowradar-studio/
├── backend/
│   ├── main.py                 # FastAPI 入口与静态资源托管
│   ├── database.py             # SQLite 连接池与表结构迁移
│   ├── scanner.py              # 双模块 GitHub 抓取 + README 解析 + 跨平台视频热度探测
│   ├── ai_engine.py            # DeepSeek 评分器 + 三层探索与四幕叙事双轨编剧
│   └── exporter.py             # 标准化“制片交接包”打包器
├── frontend/
│   └── index.html              # Web 看板主界面（双模块切换 + 五列状态机 + 分镜编辑器）
├── workspace/
│   ├── studio.db               # 核心数据库
│   └── packages/               # 【核心交接资产目录】每个确认的项目生成独立文件夹
│       └── pipeline_owner_repo/
│           ├── package.json         # 下游 GPT/Gemini 读取的唯一标准协议文件
│           ├── voiceover_clean.txt  # 净化后的纯中文口播台词（供真人录音或自选 TTS）
│           ├── publish_copy.md      # 3个备选高点击标题 + 简介 + 评论区引流文案
│           ├── media_assets/        # 自动下载的 README 真实演示 GIF 与截图
│           └── audio/               # 创作者上传的配音文件（支持整轨 full.mp3 或分镜 01.mp3）
├── .env                        # DEEPSEEK_API_KEY, GITHUB_TOKEN
└── requirements.txt
```

---

## 四、 核心数据库与 RESTful API 接口规范

### 4.1 数据库核心表 (`projects`)

```sql
CREATE TABLE projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL DEFAULT 'pipeline',   -- 'pipeline' 或 'trending'
    source_type TEXT DEFAULT 'auto_radar',     -- 'auto_radar' 或 'manual_url'
    full_name TEXT UNIQUE NOT NULL,
    url TEXT NOT NULL,
    source_channel TEXT,                       -- 命中通道标签
    stars INTEGER DEFAULT 0,
    star_velocity REAL DEFAULT 0.0,            -- 日均涨星速度
    deploy_level TEXT,                         -- 落地形态标签（如 n8n工作流 / Docker一键包）
    score INTEGER DEFAULT 0,                   -- 综合评分 (0-100)
    score_breakdown TEXT DEFAULT '{}',         -- 四维得分明细 JSON
    hook TEXT,                                 -- 一句话核心爆点
    monetization TEXT,                         -- 变现/提效切入点
    cons_warning TEXT,                         -- 强制负面劝退提示
    has_video_platform INTEGER DEFAULT 0,      -- 是否关联视频平台
    video_max_views INTEGER DEFAULT 0,         -- 关联视频最高播放量
    video_heat_json TEXT DEFAULT '{}',         -- 关联视频列表详情 JSON
    readme_excerpt TEXT,                       -- 截取后的核心说明文档
    media_urls_json TEXT DEFAULT '[]',         -- 提取的演示图/GIF直链
    status TEXT DEFAULT 'candidate',           -- candidate / scripted / audio_ready / ready_for_render / published / rejected
    exploration_json TEXT DEFAULT '{}',        -- 三层自主探索结果（痛点、生活化类比、反常识结论）
    script_json TEXT DEFAULT '[]',             -- 四幕双轨分镜数组
    titles_json TEXT DEFAULT '[]',             -- 备选标题数组
    qa_warnings_json TEXT DEFAULT '[]',        -- 自动质检提醒列表
    created_at TEXT,
    updated_at TEXT
);
```

### 4.2 后端 API 接口清单

| 方法 | 路由路径 | 功能说明 | 对应前端交互 |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/projects?module=pipeline` | 获取指定模块下所有未淘汰项目，按分数降序排列 | 切换模块 Tab、刷新看板 |
| `POST` | `/api/scan/{module}` | 触发指定模块的自动化雷达扫描、视频热度检索与 AI 评分 | 点击顶部“扫描当前模块” |
| `POST` | `/api/projects/manual` | 接收用户手动输入的 GitHub URL 或技术文本，直接评估入库 | 顶部“手动投喂项目/链接”弹窗 |
| `POST` | `/api/projects/{id}/script` | 调用 DeepSeek 执行三层自主探索并生成四幕双轨分镜脚本 | 卡片点击“生成探索剧本” |
| `PUT` | `/api/projects/{id}/script` | 保存用户在网页分镜编辑器中修改的台词、字幕与画面提示，并重跑规则质检 | 审阅弹窗点击“保存修改” |
| `POST` | `/api/projects/{id}/audio` | 上传真人录音或自选 TTS 生成的音频文件，推进状态至 `audio_ready` | 第三列上传配音文件 |
| `POST` | `/api/projects/{id}/package` | 自动下载 README 演示图，生成标准 `package.json` 与纯口播文本 | 确认音稿无误后点击“打包就绪” |
| `PATCH` | `/api/projects/{id}/status` | 更新项目状态（如淘汰 `rejected`、打回重修、标记已发布 `published`） | 卡片状态流转按钮 |

---

## 五、 Web 前端页面与交互设计规范

### 5.1 布局结构（深色极客工作台风格）
1. **顶部全局导航栏：**
   * **双模块切换胶囊按钮：** `⚙️ 模块一：可落地流水线（主攻）` | `🔥 模块二：热门黑马项目（辅助）`
   * **操作工具组：** `[🔍 扫描当前模块]`、`[➕ 手动投喂仓库/想法]`、`[⚙️ 检索词与权重配置]`
2. **五列水平状态机看板：**
   * **第 1 列（雷达初筛池）：** 展示项目名、总分徽章、落地形态标签（如 `Docker一键包`）、`📺 视频最高 XX 播放` 徽章、一句话钩子与 `⚠️ 劝退提示`。
   * **第 2 列（探索剧本待审）：** 展示质检状态灯（`✅ 质检通过` 或 `⚠️ 含数字/套话提醒`），点击打开**分镜双轨编辑器**。
   * **第 3 列（配音轨制作）：** 提供一键下载 `voiceover_clean.txt` 按钮，以及音频拖拽上传区（支持在线试听已上传的配音）。
   * **第 4 列（制片包就绪 · 待渲染）：** 展示本地交接目录路径，标记“已备好全部素材，等待 GPT/Gemini 渲染”。
   * **第 5 列（已发布归档）：** 记录已上线视频链接与复盘数据。
3. **核心弹窗——分镜双轨审阅编辑器：**
   * **顶部卡片（三层探索摘要）：** 直观展示 AI 提炼的“现实痛点 → 生活化类比 → 反常识结论”，确保叙事逻辑有深度。
   * **中部列表（7–9 镜时间轴）：** 每镜包含幕次标签、**口播净化轨输入框**（实时高亮数字/英文缩写等易读错字符）、**屏幕字幕输入框**、**视觉分镜指令**（标注使用真实截图还是 AI 插画）。

---

## 六、 核心 AI 引擎提示词规范（内置于 `ai_engine.py`）

### 6.1 剧本探索与双轨编剧系统提示词

```text
你是兼具深度技术理解力与爆款短视频叙事能力的科学/科技总编剧。
请针对输入的开源项目或技术方案，严格按以下两步输出 JSON：

【第一步：三层自主探索（exploration）】
1. pain（痛点层）：用一句大白话点出传统做法或付费软件最让人崩溃的痛点。
2. analogy（类比层）：必须设计一个日常生活中人人秒懂的事物类比，解释该项目的核心运行机制，严禁堆砌专业黑话。
3. conclusion（结论层）：提炼一句不超过 30 字、有态度的反常识核心结论。

【第二步：四幕叙事双轨脚本（scenes，共 7 到 9 镜）】
严格按照“第一幕：反常识钩子(1-2镜) -> 第二幕：旧方案冲突(2镜) -> 第三幕：类比剥茧解密(3-4镜) -> 第四幕：落地变现闭环(1镜)”的弧线编写：
- voiceover_clean（口播净化轨，供真人配音或 TTS 朗读）：
  1. 严禁出现任何阿拉伯数字、百分号、数学符号和连续英文缩写（如 2026 必须写为“二零二六”，GitHub 写为“开源社区”，AI 写为“人工智能”）。
  2. 单句严格控制在 12 到 20 个汉字之间，使用“……”制造悬念停顿。
  3. 第 1 镜必须直接用反常识结论或具体省钱/省时反差开场，严禁出现“大家好”、“今天介绍”等套话。
- subtitle_text（画面字幕轨）：保留精准的项目英文名、Star 数与关键数据，单条不超过 18 字。
- visual_cue（下游视觉指令，供后续 GPT/Gemini 渲染使用）：明确标注该镜优先使用“项目真实演示图/网页截图”还是“生成深色极客风原理插画”。
```

---

## 七、 三阶段实施路线图（可直接交付执行）

### Phase 1：当前阶段（仅用 DeepSeek · 1 天内搭建并开始囤积选题）
1. 在本地新建项目目录 `flowradar-studio`，将本方案文档保存为 `PROJECT_SPEC.md`。
2. 打开 **DeepSeek Harness**，向其发送以下一键开发指令，自动生成完整的前后端代码并启动本地 Web 服务：
   > **给 DeepSeek Harness 的执行指令：**
   > “请严格阅读当前目录下的 `PROJECT_SPEC.md`，按照第三、四、五、六章的架构、数据库 Schema、API 规范与前端交互设计，为我完整编写并初始化 `flowradar-studio` Web 应用的所有前后端代码（FastAPI 后端 + TailwindCSS 单页看板前端），内置双模块雷达抓取、跨平台视频热度检测、DeepSeek 评分与双轨剧本生成功能，并编写自动化测试验证核心接口。”
3. 每天打开 `http://127.0.0.1:8000` 运行一次雷达扫描，筛选高分项目、审阅修改台词，先在 `workspace/packages/` 下囤积 **5–10 个高质量标准制片包**。

### Phase 2：配音准备阶段（随时进行 · 完全自主可控）
* 从网页看板下载已审阅通过的 `voiceover_clean.txt`，由你亲自录制旁白或使用你选定的 TTS 模型生成音频，通过网页第 3 列上传至对应项目的 `audio/` 目录。

### Phase 3：成片渲染阶段（GPT / Gemini 额度恢复后接入）
* 当 GPT / Codex 或 Gemini 额度恢复后，直接让它们在 `backend/` 下新增一个下游渲染工作流脚本：批量遍历 `workspace/packages/` 中状态为 `ready_for_render` 的文件夹，读取 `package.json` 中的分镜、真实演示图和 `audio/` 配音文件，自动生成原理配图与动态字幕，合成 16:9 与 9:16 双版本 MP4 交付发布。
