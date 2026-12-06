# 修复 submit-pr 审查发现的媒体附件与 PR 复用缺陷

- 日期：2026-12-06
- 状态：completed
- 关联计划：none

## 执行上下文

- **Agent Name:** `Antigravity`
- **Model:** `Unknown`
- **Environment:** `macOS 27.2.1 / Xcode 27.2 (27B52)`

## 目标

根据对 `submit-pr` 技能及其媒体附件改进（`9aec4c5`）的联合审查结论，在不引入多余复杂度的前提下修复核心缺陷并补充必要回归测试；显式 `--repo <fork>` 拓扑判断缺陷延后单独处理。

## 实际变更

- 更新 `skills/submit-pr/scripts/submit_pr.py`：
  - 在 `verify_pr`、`normalize_cli_media_body`、`read_creation_attachments`、`apply_command` 及 `plan_from_apply_receipt` 正文比对与解析路径统一将 `\r\n` 规范为 `\n`，保留原始 `body_sha256`、`non_media_sha256` 与旧提示移位约束。
  - 将跨 fork 开放 PR 查询从 `gh pr list --head owner:branch` 改为只读 GitHub REST `GET repos/<repo>/pulls`（按 `state=open`、`base`、`head` 与 `head.repo.full_name` 筛选），命中后调用 `view_pr` 并绑定编号做完整校验。
  - 新建 PR 上传本地文件前在 `push` 之前检查 0 字节文件与 `github_repository_info` 带出的 `viewerPermission`（空/缺失视为未知交由服务端判定，明确不足时拦截）。
  - 在 `apply_command` 无文件复用已有 PR 时对齐等价 CLI 图片语法（`![label](url)` 与 `![label](<url>)`，不放开提示移位）；复用已有 PR 且按位置匹配到视频 URL 时输出非阻断 `reused_video_notice`。
  - `create_pr` 将暂存附件放进独立随机临时目录，与 `body.md` 目录隔离。
- 更新 `skills/submit-pr/references/workflow.md`：明确 `--video-file` 描述作用域、`--ui-change` 与 `--media-incomplete` 标题差异、CLI `--attach` 的写权限与大小限制（含 GitHub App 回退）、`reused_video_notice` 语义及 `plan --apply-receipt` 中 `needs_media` 含义。
- 更新 `skills/submit-pr/tests/test_submit_pr.py`：使假 `gh` 真实拒绝 `pr list --head owner:branch` 并支持 REST `pulls` 查询；补充 CRLF 网页补传复验、旧回执补视频、跨 fork PR 复用、截图文件转 URL 快进复用、`reused_video_notice` 及无写权限/空文件在 `push` 前拦截回归用例。

## 验证

- `git diff --check` 通过。
- `python3.12 scripts/validate-skills.py` 通过（Validated 6 skills and repository discovery entries）。
- `python3.12 -m compileall -q scripts skills` 通过。
- `python3.12 -m unittest discover -s skills/submit-pr/tests -p 'test_*.py'` 通过（40 tests OK）。
- `python3.12 -m unittest discover -s tests -p 'test_skill_portability.py'` 通过（3 tests OK）。
- 联合只读审查（含独立 Codex 复核）通过；真实 GitHub 在线上传、网页保存与浏览器实播未执行。

## 交付

本地提交 `skills/submit-pr/scripts/submit_pr.py`、`skills/submit-pr/references/workflow.md`、`skills/submit-pr/tests/test_submit_pr.py` 与本变更记录，未执行 `git push` 或版本发布。
