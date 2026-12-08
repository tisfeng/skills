# submit-issue 工作流契约

执行前阅读；[`submit_issue.py`](../scripts/submit_issue.py) 需 Python 3.10+ 解释器（参数详情见 `--help`）。

## 仓库解析与固定模板

- **目标仓库**：显式 `--repo owner/repo` 或 `GH_REPO` 可在非 Git 目录运行；未指定时按当前 checkout 全部 GitHub remote 解析 fork 网络唯一根仓库（无 remote 或多根仓库时停止并提示传 `--repo`）。`plan`/`apply` 实时核对 `isArchived == false` 与 `hasIssuesEnabled == true`。
- **模板与参数**：若仓库硬性规则与固定模板冲突则停止说明。脚本按 `--kind` 校验并拒绝跨类型混传参数：

| 类型 (`--kind`) | 模板 | 必填参数 | 选填参数（留空渲染 `N/A`） |
| --- | --- | --- | --- |
| `bug` | [bug_report_template.md](../assets/bug_report_template.md) | `--description`、`--reproducible`、`--steps`、`--expected`、`--environment` | `--solution`、`--logs`、`--reference`、截图参数 |
| `feature` | [feature_request_template.md](../assets/feature_request_template.md) | `--description`、`--use-case` | `--solution`、`--reference`、截图参数 |
| `dev` | [dev_issue_template.md](../assets/dev_issue_template.md) | `--context`、`--scope` | `--acceptance`、`--reference`、截图参数 |

`--reference` 支持 `#123`、`owner/repo#123`、GitHub Issue/PR URL 或 HTTPS 链接（可附单行关系说明，可重复）。

## 语言、标题与脱敏

- **语言**：1) 当前请求明确偏好；2) 当前对话主要交流语言；3) 英语。仓库明确要求特定语言时作为硬约束并在预览说明，与用户明确偏好冲突时停止询问；模板固定双语标题与 `N/A` 不参与语言切换。
- **标题规范**：非空单行（`<= 256` 字符），与正文自然语言一致；推荐前缀：`bug` 用 `🐞 <标题>`、`feature` 用 `🚀 <标题>`、`dev` 用 `dev: <标题>`。
- **脱敏要求**：提交前移除 API Key、Token、Cookie、Authorization 头、密码及含本机用户名的绝对路径（改写为 `~/...`）。

## 标签、查重与幂等验证

- **标签与元数据**：显式 `--label` 按仓库标签大小写不敏感匹配并规范化；未传 `--label` 且未传 `--no-default-label` 时，仓库若存在默认标签（`bug`/`enhancement`/`dev`）则自动应用并标为 `default_label_applied: true`。
- **查重与幂等**：`plan` 只读查询 `potential_duplicates`（含 `open` 与 `closed`，可用 `--search-query` 覆盖查询词）；`apply` 仅在恰有 1 条精确同标题开放 Issue 且 `title`/`labels`/`body` 与计划一致时幂等复用（`reused`），多条或不匹配时停止。
- **写后验证**：创建后读回校验 `OPEN`、标题、完整标签与正文，仅 `issue_verification.status == "passed"` 时可报告提交成功。
