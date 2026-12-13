# FlowRadar Studio

本地运行的开源选题雷达与视频制片工作台。FastAPI + SQLite + 原生 JavaScript，无前端构建步骤，无 CDN 依赖。

## 启动

当前电脑已经配置独立便携 Python：双击桌面的 **FlowRadar Studio** 即可启动后台并打开 `http://127.0.0.1:8765`。服务绑定本机回环地址。

其他 Windows 电脑安装 Python 3.11+ 后：

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1
powershell -ExecutionPolicy Bypass -File launch.ps1
```

macOS / Linux：

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.main:app --host 127.0.0.1 --port 8765
```

## 使用流程

1. 打开“工作台设置”，选择 DeepSeek 官方或 NUS SoCLaaS 学校网关。官方使用 `DEEPSEEK_API_KEY`，学校网关使用 `SOCLAAS_API_KEY`，也可在网页填写对应服务密钥。模型下拉菜单自动从所选服务读取当前密钥可用的聊天模型，可点击“刷新模型”重新获取；语音、绘图、嵌入和重排模型不会混入。当前模型仍可用时保留选择，不需要手填模型名。新填写密钥可在保存前预览模型列表，不会自动保存密钥。可选 GitHub Token 提高抓取额度。
2. 切换“可落地流水线”或“热门黑马项目”，扫描真实仓库，或投喂 GitHub 地址、论文摘要页和技术文本。候选历史包含淘汰记录，永久去重。
3. 智能评分后生成探索剧本；在双轨编辑器审阅痛点、类比、结论，修改口播、字幕、视觉指令和标题。
4. 修复质检问题，下载纯口播稿。可上传整轨音频，或逐镜上传。逐镜必须全部就绪后才进入配音就绪状态。支持在线试听与替换。
5. 打包真实演示图、剧本、配音、发布文案和 `package.json`，下载 ZIP。失败的图片链接会明确列入清单。整轨音频的分镜时间为按字数估算，标记需要人工对齐；逐镜音频使用真实文件时长。
6. 成片后填写发布链接与复盘记录。支持淘汰、恢复、退回重修。更改剧本需要重新上传配音，避免音画错配。

## 能力边界

- 未配置当前模型服务密钥时可抓取、手动收录和编辑，评分显示“—”；不会伪造评分或模型生成结果。真实模型调用消耗所选服务额度。
- SoCLaaS 复用本机 `SOCLAAS_API_KEY`，Windows 上也能读取当前用户环境变量，因此无需向项目数据库复制已有密钥。两家服务的密钥分开管理，不会把官方密钥发到学校网关，或把学校密钥发到官方。应用使用网关支持的 Chat Completions API，与 Codex CLI 的 Responses 协议独立。
- 网关返回 HTTP 200 但内容为 HTML、模型正文为空、JSON 不合法或输出截断时，会明确报错，不把它当作成功结果。SoCLaaS 模型池和额度以网关及门户实际状态为准。
- GitHub Trending 日/周榜、新建三十天且超过二百 Stars 的仓库搜索、日均 Stars 排序；流水线使用独立关键词检索与权重。API 受 GitHub 配额限制。
- YouTube 公开页面与 B站公开接口尽力探测真实热度。TikTok/抖音直链保存为证据，不绕过认证抓数。平台限制、风控或未知数据明确记录，不能据此得出“零竞争”结论。B站关联搜索属于关键词线索，需人工核验相关性。
- 论文支持公开 HTML 摘要页或粘贴文本；不内置 PDF 解析。
- 网页自身的每日更新由后台 APScheduler 执行，可在网页设置时间、开关、自动编剧及最低分。每日依次扫描两个模块，再为达到阈值的新候选生成待审剧本，完整结果记录在“扫描记录”。页面显示下次运行时间；正在浏览时每五秒同步执行进展。已有剧本和人工编辑不会被每日任务覆盖。
- 关闭浏览器页面不影响后台定时更新；需要电脑开机且本机服务保持运行。它不依赖 Codex 定时任务；本项目不会自动设置系统开机启动。
- 本次实现到标准制片包交接。GPT / Gemini 绘图、横竖屏 MP4 渲染是文档中的后续挂载阶段，未伪装为已完成能力。
- SQLite、音轨、密钥与便携运行时都保留本地并被 Git 忽略。请备份 `workspace/`，不要上传到公开仓库。密钥在本机数据库中明文保存，受当前 Windows 用户文件权限保护。

## 工程

接口文档：`http://127.0.0.1:8765/docs`。主要模块对应 `backend/database.py`、`scanner.py`、`ai_engine.py`、`exporter.py`。前端位于 `frontend/`。

```powershell
.\.runtime\python.exe -m pytest -q
```

测试覆盖真实 SQLite 状态流转、音频校验、ZIP 内容、口播质检、重复导入、密钥脱敏、同源访问与私网地址拦截。模型与抓取的网络成功结果需要使用实际网络与密钥单独验证。

DeepSeek 请求格式依据[官方 Chat Completions 文档](https://api-docs.deepseek.com/api/create-chat-completion/)。模型名称可在设置中修改。原始需求保存在 `PROJECT_SPEC.md`。
