# 为 submit-pr 增加已有 PR 无损更新与描述漂移检查

- 状态：`completed`
- 创建日期：2026-12-11
- 完成日期：2026-12-11
- 关联 Issue/PR：`none`

## 执行上下文

- **Environment:** `macOS / Python 3.11 & Python 3.12`

## 目标与范围

- 目标结果：为 `submit-pr` 增加面向已有开放 PR 的无损更新与推送前/后描述漂移检查流程，在保持既有新建与同 SHA 幂等复用契约的同时，保护维护者手工编辑（尤其是 `截图 / Screenshots`、`验证附件 / Verification Media` 与备注）并防并发覆盖。
- 修改路径：`skills/submit-pr/SKILL.md`、`skills/submit-pr/references/workflow.md`、`skills/submit-pr/scripts/submit_pr.py`、`skills/submit-pr/tests/test_submit_pr.py`、`tests/test_skill_portability.py`、`docs/histories/2026-12/2026-12-11-submit-pr-update-existing.md`
- 约束与非目标：在独立 worktree 与任务分支（`feat/submit-pr-update-existing`）完成并创建本地提交，不执行 `git push`。

## 计划与实际变更

1. **脚本扩展（`skills/submit-pr/scripts/submit_pr.py`）**：
   - 新增 `inspect` 子命令：通过 `gh pr view` 读取远程 PR 快照（17 项字段含 `title`、`body`、`updatedAt`、`baseRefOid`、`headRefOid`、`commits` 与 `files`），计算原始正文 SHA-256 指纹、拆分模板节区，并基于 `base...HEAD` 与 `remote_head_oid..HEAD` 生成提交、文件增删与已删路径/标识符残留候选等机械漂移信号。
   - 扩展 `plan --update-existing` 与 `apply --update-existing`：正文更新收敛为单一入口 `--body-file <path|->`（支持 stdin `-`，原样保留 CRLF 与未改动节区/维护者备注；省略时不动正文）；无实质漂移时仅推送代码，跳过 `gh pr edit`。
   - 保护媒体与手工编辑：默认严格保护远程 `截图 / Screenshots`、`验证附件 / Verification Media`（含标题原文、已有链接、手工备注及已删除状态，不自动回填 UI 提示）与全正文图片/视频/GitHub 附件链接；显式传 `--allow-media-change` 时才允许增改媒体并走 `body_diff` 预览。
   - 并发锁、冻结 SHA 与多 PR 防护：`ensure_commit_range` 与 `analyze_pr_drift` 全程使用冻结的 `base_sha`/`head_sha`；`apply --update-existing` 校验 `--expected-head-sha`、`--expected-base-sha`、`--expected-pr-updated-at`、`--expected-pr-body-sha256`、`--expected-pr-title` 及 `expected_new_body_sha256`（`--body-file`）；推送前阻断同分支未漂移检查的兄弟 PR 或同 base 重复 PR（超过 100 条时自动回退分页 REST 查询）；编辑前核对远程快照未发生并发改写，并通过 `gh pr edit --body-file` 仅更新变更字段。
   - 保持既有 `apply` 在分支已关联旧 head 开放 PR 时默认拒绝直接推送，要求先经 `inspect` 与 `--update-existing` 完成漂移核查。
2. **契约文档同步（`skills/submit-pr/SKILL.md`、`skills/submit-pr/references/workflow.md`）**：补充 `update` 模式、`inspect` / `plan --update-existing` / `apply --update-existing`、`--body-file <path|->`、`--allow-media-change`、推送前/后 Description Drift Check、媒体保护规则与并发校验边界。
3. **测试与可移植性（`skills/submit-pr/tests/test_submit_pr.py`、`tests/test_skill_portability.py`）**：抽离公共 `FakeGHHarness` 夹具，保持 13 项 `submit-pr` 单元与子进程 E2E 测试（覆盖顶层节区解析、媒体保护、`--body-file -`、冻结 SHA、`inspect`/`plan`/`apply` 无损更新、时间戳与正文并发阻断、兄弟 PR 分页阻断与分离 `HEAD`），并补充复制安装版 `submit-pr` 对 `gh pr view` 字段与 stdin `--body-file -` 的校验。

## 风险与决策

- **方案 C 单入口收敛与极简保守媒体守卫**：将更新期正文修改统一为基于远程原文的 `--body-file <path|->`（移除手写 CommonMark/GFM 状态机、`--replace-in`、`--clear-issues` 与 `--media-policy` 拼装 DSL），以顶层围栏/注释跳过 + 媒体节原文比对 + 常见图片/视频/附件引用比对替代复杂语法状态机，显著降低脚本与测试复杂度。
- **无状态并发锁**：延续仓库精简契约，采用 CLI 标量锁标志代替磁盘临时 JSON 回执文件；识别到 `git push` 会更新远程 PR `updatedAt`，因此在推送前及 `push_action == "reused"` 时校验 `updatedAt` 不变，推送完成后改以 `wait_for_pr_head`、`headRefOid`、`baseRefOid`、raw `body_sha256`、`title` 与 `isDraft` 校验防覆盖，并在文档明确说明 `gh pr edit --body-file` 不具备服务端 CAS 原子写。
- **外部 `git diff` 兼容**：所有机器解析的 `git diff` 均显式传 `--no-ext-diff`，避免本地 `diff.external`（如 `difft`）干扰差异与已删标识识别。

## 验证

- `git diff --check` 通过。
- `python3.12 -B scripts/validate-skills.py` 通过（`Validated 6 skills and repository discovery entries`）。
- `python3.12 -B -m compileall -q skills scripts` 通过。
- Python 3.12 全部单元测试通过：`skills/submit-pr/tests`（13 项）、`tests`（8 项）、`skills/git-commit/tests`（8 项）、`skills/worktree-rebase-merge/tests`（4 项）、`skills/review-pr/tests`（9 项）。
- Python 3.11 兼容回归通过：`skills/submit-pr/tests`（13 项）与 `tests`（8 项）。

## 交付

- 已归档至 `docs/histories/2026-12/2026-12-11-submit-pr-update-existing.md`，清理 `docs/histories/active/` 并在分支 `feat/submit-pr-update-existing` 创建本地提交（未执行 `git push`）。
