# submit-pr 工作流契约

执行前阅读。运行 [`submit_pr.py`](../scripts/submit_pr.py)（参数详情见 `--help`）须选用可用 Python 3.10+ 解释器且同一任务 `plan` 与 `apply` 复用同一解释器（不要改写目标项目 Python 配置，缺少解释器时直接报告缺口）。

## Repository 拓扑与分支规则

- **拓扑解析**：只接受指向 `github.com` 的 SSH/HTTPS remote（不支持多个 push URL）。未明确时脚本按 remote fork 网络与分支 push/upstream 配置解析 `base repository`、`base remote`、`base branch` 与 `head remote`；有歧义时停止并要求显式 `--repo`、`--base-remote`、`--base` 或 `--head-remote`（显式参数不绕过 fork 网络与 GitHub 返回身份校验，不跨调用缓存）。
- **保护分支与分支决策**：分支名统一使用 [`git-commit` 命名工具](../../git-commit/references/branch-naming.md)。base branch、GitHub default branch 及 `--protected-branch` 均为保护分支。
  - `preflight` 为只读分支预检（`plan` 与 `apply` 内部仍复验）：当前分支与 base 或 default 同名时一律拒绝，即使传入不同 `--head-branch` 也须先切换任务分支；显式 `--head-branch`（含冲突后缀）也不得与保护分支同名。
  - 当前分支已是默认 Conventional 非保护任务分支或与显式非保护 `--head-branch` 同名时直接复用；处于其他保护分支、非 Conventional 分支或 detached HEAD 时须传 `--head-branch`（detached 下 `apply` 从冻结 HEAD 创建/更新/复用分支 ref 而不切换 checkout）。
- **工作树与范围**：`preflight`/`plan` 在 `GIT_OPTIONAL_LOCKS=0` 下只读执行；`apply` 要求工作树完全干净（不调用 `git add`/`git commit`，不自动 rebase/merge），精确 fetch base 后校验 `<base-remote>/<base>` 为 `HEAD` 祖先且提交范围非空；调用 Agent 仍须做语义范围审查。

## 固定 PR 正文与语言

- PR 标题须为英文 Angular `type(scope): subject`。正文只使用 [固定模板](../assets/pull_request_template.md)，禁止读取目标仓库模板（仓库显式规则冲突时停止）：
  1. `背景 / Context`：动机、目标与约束。
  2. `变更内容 / Changes`：实际行为或实现变更，不重复验证结果。
  3. `关联 Issue / Linked Issues`：有证据的关联 Issue 与 PR 及其关系。
  4. `验证 / Verification`：仅列实际检查与结果，未执行说明原因。
  5. `验证附件 / Verification Media`（仅截图调用保留 `截图 / Screenshots`）：展示录屏、截图或补传提示，非 UI 修改无附件且无缺口时为 `N/A`。
- **语言**：按顺序取首个可用来源作为 `{USR_PREFERRED_LANGUAGE}`：1) 当前请求明确偏好；2) 当前对话主要语言；3) 系统首选语言（`AppleLanguages`/`LC_ALL`/`LC_MESSAGES`/`LANG`/`locale`/PowerShell culture）；4) 英语。仓库硬约束冲突时停止询问；正文与报告默认使用该单一语言（模板标题、PR 标题、命令、路径、SHA 与检查名保留原文），预览中标注语言及来源。
- **关联证据与 `--issue-policy`**：预览前用 `git log` 与只读 `gh` 查询关联 Issue/PR 并剔除误匹配（无证据留空），以 `--issue 'REF 关系说明'` 与 `--related-pr URL '关系说明'` 传入。`--issue-policy` 默认 `neutral`（Agent 不主动写 `Fixes`/`Closes`/`Resolves`）；`allow` 显式允许；`forbid` 同时扫描正文与 `base..HEAD` 提交信息并要求创建后 `closingIssuesReferences == []`。

## 验证附件交付

### 选择材料与预览新建

- 静态布局/文案/主题/终态用截图；动画、流式输出、手势或多步交互优先用短录屏（必要时补关键帧）。预览前优先检查对话中本次验证已产出的图/视频/链接，确认已脱敏后复用；仅聊天可见而拿不到文件或 URL 时说明缺口。
- UI 修改传 `--ui-change`；已有 HTTPS URL 传 `--screenshot '描述' URL` / `--video '描述' URL`（GitHub 视频附件 URL 独占段落以触发内嵌播放器而不显示描述，说明可写进 Verification；其他 HTTPS 视频渲染为链接且须确认可播放）；本地文件传 `--screenshot-file '描述' PATH` / `--video-file '描述' PATH`（同类描述互异，视频优先 H.264 MP4）。缺口或后续混合补传传 `--media-incomplete`（旧纯截图兼容 `--screenshots-incomplete`；无附件 UI 修改自动带提示，无需因此改 Draft）。
- 本地文件通过 `apply` 借助 `gh pr create --attach` 上传要求文件非空、对 base repository 具写权限且符合 GitHub 大小限制（图片 10 MB，视频免费 10 MB/付费 100 MB）；无写权限（如跨 fork 贡献）时应在 GitHub 网页上传后传 HTTPS URL。

### 补传与复验

1. 将成功 `apply` JSON 回执与已验证正文参数保存到仓库外临时文件；先读回同一 PR 核对身份、head 与正文，再到 GitHub 网页编辑器上传缺失文件并记下 URL（暂不保存；上传与保存须分离，因 `gh pr edit --attach` 会写回旧正文）。
2. 用 `plan --apply-receipt <file>` 加新 URL 生成预期正文（保留原标题/Draft/Issue 策略与非媒体正文）。保存前立即用上次已验证参数跑 `plan --apply-receipt <file> --verify-pr <number>` 确认无并发编辑后再保存或运行 `gh pr edit <number> --repo <repo> --body-file <file>`。
3. 以最终参数再运行 `plan --apply-receipt <file> --verify-pr <number>` 核对正文与身份，并打开 GitHub 渲染页确认图片加载、视频播放或外链可访问（无法确认时如实说明）。

重试前先读回同一 PR：已达目标直接复验，仍为旧版则复用已有 URL 补传缺失项，状态不明时停止不覆盖。CLI 部分上传失败时脚本会核对已上传项并返回 `uploaded_media` 与 `missing_media`，可按原 URL + `uploaded_media` 并保留创建当时的 `--media-incomplete`/`--screenshots-incomplete` 标记恢复旧正文复验，生成新正文时再按剩余缺口调整标记（`plan --apply-receipt` 返回的 `needs_media` 只反映本次调用参数而非原始 `missing_media`）；PR 未编辑时原样重试 `apply` 可复用（视频按位置匹配并返回 `reused_video_notice`），向已有 PR 新增/替换视频须走本补传流程。

## 远程写入、幂等与输出

- `apply` 始终用冻结 SHA 与唯一验证 push URL 执行 `--no-follow-tags` 精确推送（不 force push），显式传 `--repo`/`--base`/`--head`/`--title`/`--body-file` 创建 PR；若已存在恰好 1 个字段一致的开放 PR 则幂等复用（远程 head 为其祖先时快进，领先/分叉/多 PR/字段不匹配均停止）。
- 创建或复用后脚本复验 `OPEN`、base/head 分支与 SHA、仓库身份与 `isCrossRepository`、title/body/`isDraft` 及 `forbid` 下 `closingIssuesReferences == []`；仅 `pr_verification.status == "passed"` 时可报告 PR 正文已验证（默认不等待 CI）。
- 脚本向 stdout 输出 JSON：`plan` 返回 `plan_sha256`、`head_sha`、`current_branch`、`planned_branch_action`、`pending_media` 等；`apply` 返回 `pr_url`、`pr_number`、`head_sha`、`branch_action`、`push_action`、`pr_action`、`pr_verification`、`non_media_sha256`、`uploaded_media`/`missing_media`、`needs_media` 与 `reused_video_notice`（含 `non_screenshot_sha256`/`needs_screenshots` 兼容字段）。
