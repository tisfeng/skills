# submit-issue 工作流契约

执行 `plan` 或默认模式前阅读。运行 [`submit_issue.py`](../scripts/submit_issue.py)（参数详情见 `--help`）须选用可用 Python 3.10+ 解释器且 `plan` 与 `apply` 复用同一解释器；不要修改目标项目 Python 配置，缺少兼容解释器时直接报告缺口。

## 仓库解析与固定模板

- **目标仓库**：显式 `--repo owner/repo` 或 `GH_REPO` 可在非 Git 目录运行；未指定时在 `GIT_OPTIONAL_LOCKS=0` 下读取当前 checkout 全部 GitHub remote，解析 fork 网络唯一根仓库（多个根仓库或无 remote 时停止并提示显式传入 `--repo`）。`preflight`/`plan`/`apply` 均实时校验 `isArchived == false` 与 `hasIssuesEnabled == true`，不跨调用缓存。
- **固定模板**：不读取或合并 `.github/ISSUE_TEMPLATE/`；若仓库显式规则与固定模板冲突则停止说明。脚本通过 `--kind` 与对应字段渲染双语模板并禁止跨类型混传参数：

| 类型 (`--kind`) | 固定模板 | 必填参数 | 选填参数（留空渲染 `N/A`） |
| --- | --- | --- | --- |
| `bug` | [bug_report_template.md](../assets/bug_report_template.md) | `--description`、`--reproducible`、`--steps`、`--expected`、`--environment` | `--solution`、`--logs`、`--reference`、截图参数 |
| `feature` | [feature_request_template.md](../assets/feature_request_template.md) | `--description`、`--use-case` | `--solution`、`--reference`、截图参数 |
| `dev` | [dev_issue_template.md](../assets/dev_issue_template.md) | `--context`、`--scope` | `--acceptance`、`--reference`、截图参数 |

`--reference` 支持 `#123`、`owner/repo#123`、GitHub Issue/PR URL 或 HTTPS 链接（可附单行关系说明，可重复）。

## 语言、标题与脱敏

- **正文与报告语言**：按顺序取首个可用来源作为 `{USR_PREFERRED_LANGUAGE}`：1) 当前请求明确偏好；2) 当前对话主要交流语言；3) 系统首选语言（`AppleLanguages`/`LC_ALL`/`LC_MESSAGES`/`LANG`/`locale`/PowerShell culture）；4) 英语。仓库明确要求特定 Issue 语言时作为硬约束并在预览说明，与用户明确偏好冲突时停止询问。模板 `中文 / English` 标题与 `N/A` 为固定结构，不参与语言推断。
- **标题规范**：非空单行（`<= 256` 字符），与正文自然语言一致，推荐前缀：`bug` 用 `🐞 <标题>`、`feature` 用 `🚀 <标题>`、`dev` 用 `dev: <标题>`。
- **真实性与脱敏**：单 Issue 单主题，禁止编造重现步骤、环境或日志（缺必填项先向用户确认）；提交前移除 API Key、Token、Cookie、Authorization 头、密码及含本机用户名的绝对路径（替换为 `~/...`）。

## 标签、查重与幂等验证

- **标签与元数据**：默认不设 `assignee`、`milestone`、`project`、`parent` 或 `blocked-by`。显式 `--label` 按仓库现有标签大小写不敏感匹配并规范化，未知标签报错停止而不自动建标签；未传 `--label` 且未传 `--no-default-label` 时，若仓库已存在对应默认标签（`bug`/`enhancement`/`dev`）则自动应用并标注 `default_label_applied: true`，不存在则跳过。
- **查重与幂等写入**：`plan` 只读查询 `potential_duplicates`（含 `open` 与 `closed`，可用 `--search-query` 覆盖默认查询）；`apply` 校验登录态与 `--expected-plan-sha256` 后，仅当恰有 1 条精确同标题开放 Issue 且 `title`/`labels`/`body`（含通过 `--screenshot-file` 上传的同组附件）与计划完全一致时才幂等复用（`reused`），多条或不匹配时停止。
- **写后验证**：创建或复用后脚本读回校验 `OPEN`、标题、完整标签与正文；仅 `issue_verification.status == "passed"` 时可报告提交成功。脚本向 stdout 输出 JSON（主要字段：`status`、`plan_sha256`、`potential_duplicates`、`issue_action`、`issue_number`、`issue_url`、`issue_verification`、`non_screenshot_sha256`、`needs_screenshots` 及附件上传字段）。
