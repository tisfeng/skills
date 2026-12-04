# submit-issue 工作流契约

本文件说明 `submit_issue.py` 与调用 Agent 的职责，以及各阶段的检查与执行规则。执行 `plan` 或
默认模式时都要完整阅读。

首次运行 helper 前选择一个可用的 Python 3.10+ 解释器；同一任务的 `plan` 和 `apply` 使用同一
解释器。这是 helper 的运行时要求，不是产品依赖；不要为此修改目标项目的 Python 配置。
找不到兼容解释器时报告缺口，不声称 helper 已运行。

## 目标仓库发现

helper 只接受指向 `github.com` 的仓库，并按以下顺序解析：

1. 显式 `--repo owner/repo` 或环境变量 `GH_REPO`：直接以该仓库为目标，允许在非 Git 目录下执行。
2. 未显式指定时：使用 `GIT_OPTIONAL_LOCKS=0` 定位当前 Git checkout 根目录，读取所有指向
   `github.com` 的 SSH/HTTPS remote，通过 `gh repo view` 解析所属 fork 网络的唯一根仓库
   （`parent` 优先，否则自身）；存在多个根仓库或无 GitHub remote 时停止并提示显式传入
   `--repo`。

`preflight`、`plan` 和 `apply` 均会通过 `gh repo view` 核对仓库元数据，若 `isArchived == true` 或
`hasIssuesEnabled == false` 则拒绝继续。每次调用都重新查询，不跨调用缓存状态。

## Issue 分类与固定模板

正文只使用 Skill 自带的 3 套固定双语模板，不发现、读取或合并目标仓库 `.github/ISSUE_TEMPLATE/`；
目标仓库明确规则仍可约束正文语言与脱敏要求，规则与固定结构冲突时停止并说明冲突。

| 类型 (`--kind`) | 固定模板 | 必填字段 | 选填字段（留空填 `N/A`） |
| --- | --- | --- | --- |
| `bug` | [bug_report_template.md](../assets/bug_report_template.md) | `--description`、`--reproducible`、`--steps`、`--expected`、`--environment` | `--solution`、`--logs`、`--reference`、截图参数 |
| `feature` | [feature_request_template.md](../assets/feature_request_template.md) | `--description`、`--use-case` | `--solution`、`--reference`、截图参数 |
| `dev` | [dev_issue_template.md](../assets/dev_issue_template.md) | `--context`、`--scope` | `--acceptance`、`--reference`、截图参数 |

三套模板均以 `## 截图 / Screenshots` 结尾，以便统一计算 `non_screenshot_sha256` 摘要并支持附件
上传与补传复验。`--reference` 支持 `#123`、`owner/repo#123`、GitHub Issue/PR URL 或有效 HTTPS
链接，可附单行关系说明，并支持重复传入。不允许跨类型混传字段（例如为 `feature` 传入 `--steps`）。

## 标题、正文语言与脱敏

### 正文与报告语言

调用 Agent 在起草前按顺序从第一个可用来源解析 `{USR_PREFERRED_LANGUAGE}`：

1. 当前请求或对话中明确的语言偏好。
2. 当前对话的主要交流语言。
3. 可读取的用户系统首选语言，例如 macOS `AppleLanguages`、POSIX `LC_ALL`、
   `LC_MESSAGES`、`LANG`、`locale` 或 Windows PowerShell culture 输出。
4. 以上均无法确定时使用英语。

目标仓库明确要求特定 Issue 语言时，将其作为独立硬约束并在预览中说明；若与用户明确偏好冲突，
停止并请求用户决定。Issue 正文默认使用该单一首选语言；模板中的 `中文 / English` 标题与 `N/A`
属于固定结构，不参与语言推断。

### 标题规范

Issue 标题默认使用与正文一致的自然语言，必须为非空单行且不超过 256 字符。推荐按类型使用简洁
前缀，便于跨项目通用与分类：

- `bug`：`🐞 <标题>`（单行概括异常行为或场景）
- `feature`：`🚀 <标题>`（单行概括新增能力）
- `dev`：`dev: <标题>`（单行概括内部研发、重构或技术债任务）

### 证据真实性与脱敏

- **单 Issue 单主题**：同时存在多个互不相关的缺陷或需求时，拆分为多个 Issue。
- **不编造信息**：`--reproducible`、`--steps`、`--environment`、`--logs` 等字段必须来自真实
  观察、对话上下文或用户补充；未知必填项在 `plan` 前向用户确认。
- **敏感信息脱敏**：提交前检查正文与日志片段，移除 API Key、Token、Cookie、Authorization 头、
  密码以及包含本机用户名的绝对路径（例如将 `/Users/<name>/...` 替换为 `~/...`）。

## 标签与元数据策略

- 默认不添加 `assignee`、`milestone`、`project`、`parent` 或 `blocked-by`，仅当用户或宿主规则
  明确要求时在流程外或明确指令下处理。
- helper 通过 `gh label list --repo <repo> --limit 1000 --json name` 查询目标仓库已有标签：
  - 显式传入 `--label` 时：逐一与仓库现有标签做大小写不敏感匹配并规范化为仓库原大小写；存在任意
    未知标签时报错停止，不自动创建新标签。
  - 未传 `--label` 且未传 `--no-default-label` 时：若目标仓库已存在类型对应的默认标签（`bug`
    → `bug`、`feature` → `enhancement`、`dev` → `dev`），自动应用该标签并在 `plan` 中明示
    `default_label_applied: true`；不存在则跳过标签而不报错。
  - 传入 `--no-default-label` 时不应用任何默认标签。

## 查重、幂等写入与验证

1. **只读查重（`plan`）**：`plan` 调用 `gh issue list --repo <repo> --state all --limit 10 --search <query>`
   （可通过 `--search-query` 覆盖默认去前缀标题查询），在输出中返回 `potential_duplicates`（含
   `open` 与 `closed`）。存在相关已有 Issue 时应在预览中提示用户确认是否继续新建。
2. **创建前幂等检查（`apply`）**：校验 `gh auth status --hostname github.com` 与
   `--expected-plan-sha256` 后，查询同仓库同精确标题的开放 Issue：
   - 0 条匹配：写入系统临时正文文件并调用 `gh issue create --repo <repo> --title <title> --body-file <file>`
     （按需附带 `--label` 与 `--attach`），返回后清理临时文件。
   - 恰好 1 条匹配且 `state == OPEN`、`title`、`labels` 与 `body`（含通过 `--screenshot-file` 上传
     的同组附件）均与冻结计划一致：允许幂等复用（`issue_action: "reused"`）。
   - 多于 1 条匹配，或同名开放 Issue 的正文/标签与计划不一致：停止并报告差异，不覆盖现有 Issue，
     也不创建第二个重复 Issue。
3. **写后读回验证**：创建或复用后调用 `gh issue view <ref> --repo <repo> --json number,title,url,body,state,labels`，
   校验 `state == "OPEN"`、标题、完整标签集合、正文及附件链接。仅当 `issue_verification.status == "passed"`
   时才允许报告提交成功。

## 输出契约

helper 向 stdout 输出 JSON：

- `preflight`：`repository`、`has_issues_enabled`、`is_archived`、`available_label_count`、
  `resolved_labels`、`default_label_applied`、`status`。
- `plan`（常规）：`repository`、`kind`、`labels`、`default_label_applied`、`title`、`body`、
  `non_screenshot_sha256`、`plan_sha256`、`potential_duplicates`、`needs_screenshots`。
- `plan --apply-receipt <file>`：验证原回执并渲染更新后的 `body`；追加 `--verify-issue <number>` 时
  只读核对远程 Issue 并返回 `issue_verification`。两种用法均无需重新发现 Git 仓库。
- `apply`：`repository`、`kind`、`labels`、`default_label_applied`、`issue_action`（`created` 或
  `reused`）、`issue_number`、`issue_url`、`issue_verification`、`non_screenshot_sha256`、`timings_ms`、
  `needs_screenshots`；使用 `--screenshot-file` 时额外返回 `uploaded_attachments`、`missing_attachments`
  与可选 `attachment_warning`。
