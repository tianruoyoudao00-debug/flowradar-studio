# SoCLaaS 接入验证

日期：2026-12-14；环境：当前 Windows 本机，FlowRadar Studio 本地服务。

- 通过当前用户的 `SOCLAAS_API_KEY` 请求学校网关 `/v1/models`：HTTP 200、JSON、28 个模型，包含 `deepseek-v4.1-flash` 与 `qwen4:35b`。
- 本机设置选用 `provider=soclaas`、`model=deepseek-v4.1-flash`。已有密钥从环境读取，没有复制进项目数据库或提交 Git。
- `POST /api/projects/1/score`：HTTP 200；真实项目 `n8n-io/n8n` 获得模型评分 86，四项明细 33 / 20 / 22 / 11。分数是模型编辑判断，不代表独立质量认证。
- `POST /api/projects/1/script`：HTTP 200；生成八镜剧本、三个备选标题，状态进入 `scripted`，规则质检零提醒。叙事与事实仍由创作者审阅。
- 浏览器设置弹窗已验证显示 NUS SoCLaaS、密钥已配置、模型名正确；未向页面回传密钥。
- 自动测试：21 passed。覆盖两家服务请求路由与密钥隔离、环境变量继承、脱敏、HTML 回落、空正文、截断、非 JSON，以及既有音频和制片流程。
- 所有真实模型调用消耗了学校网关额度；未通过接口推断剩余额度。未修改 Codex 主配置及其他项目。

真实评分、剧本与数据库仅保留本机 `workspace/`。本记录不包含密钥或完整模型响应。
