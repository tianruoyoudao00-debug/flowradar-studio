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

1. 打开“工作台设置”，填写自己的 DeepSeek API Key，可选 GitHub Token。也可复制 `.env.example` 为 `.env`。密钥读取接口仅返回配置状态。
2. 切换“可落地流水线”或“热门黑马项目”，扫描真实仓库，或投喂 GitHub 地址、论文摘要页和技术文本。候选历史包含淘汰记录，永久去重。
3. 智能评分后生成探索剧本；在双轨编辑器审阅痛点、类比、结论，修改口播、字幕、视觉指令和标题。
4. 修复质检问题，下载纯口播稿。可上传整轨音频，或逐镜上传。逐镜必须全部就绪后才进入配音就绪状态。支持在线试听与替换。
5. 打包真实演示图、剧本、配音、发布文案和 `package.json`，下载 ZIP。失败的图片链接会明确列入清单。整轨音频的分镜时间为按字数估算，标记需要人工对齐；逐镜音频使用真实文件时长。
6. 成片后填写发布链接与复盘记录。支持淘汰、恢复、退回重修。更改剧本需要重新上传配音，避免音画错配。

## 能力边界

- 未配置 DeepSeek 时可抓取、手动收录和编辑，评分显示“—”；不会伪造评分或模型生成结果。真实模型调用需用户密钥与额度，本次交付未使用用户密钥完成付费调用。
- GitHub Trending 日/周榜、新建三十天且超过二百 Stars 的仓库搜索、日均 Stars 排序；流水线使用独立关键词检索与权重。API 受 GitHub 配额限制。
- YouTube 公开页面与 B站公开接口尽力探测真实热度。TikTok/抖音直链保存为证据，不绕过认证抓数。平台限制、风控或未知数据明确记录，不能据此得出“零竞争”结论。B站关联搜索属于关键词线索，需人工核验相关性。
- 论文支持公开 HTML 摘要页或粘贴文本；不内置 PDF 解析。
- 每日扫描由 APScheduler 执行，可在设置启用，需电脑开机且服务运行；本项目不会自动设置系统开机启动。
- 本次实现到标准制片包交接。GPT / Gemini 绘图、横竖屏 MP4 渲染是文档中的后续挂载阶段，未伪装为已完成能力。
- SQLite、音轨、密钥与便携运行时都保留本地并被 Git 忽略。请备份 `workspace/`，不要上传到公开仓库。密钥在本机数据库中明文保存，受当前 Windows 用户文件权限保护。

## 工程

接口文档：`http://127.0.0.1:8765/docs`。主要模块对应 `backend/database.py`、`scanner.py`、`ai_engine.py`、`exporter.py`。前端位于 `frontend/`。

```powershell
.\.runtime\python.exe -m pytest -q
```

测试覆盖真实 SQLite 状态流转、音频校验、ZIP 内容、口播质检、重复导入、密钥脱敏、同源访问与私网地址拦截。模型与抓取的网络成功结果需要使用实际网络与密钥单独验证。

DeepSeek 请求格式依据[官方 Chat Completions 文档](https://api-docs.deepseek.com/api/create-chat-completion/)。模型名称可在设置中修改。原始需求保存在 `PROJECT_SPEC.md`。
