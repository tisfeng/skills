# 落地全量技能审查共识改进

- 日期：2026-12-01
- 状态：completed
- 关联计划：[执行计划](../../exec-plans/completed/2026-12/2026-12-01-skills-audit-fixes.md)

## 执行上下文

- **Agent Name:** `Antigravity`
- **Model:** `Gemini 4 Neon (Medium)`
- **Environment:** `macOS 27.2.1 / Xcode 27.2 (27B52)`

## 目标

落地主 Agent 与 Codex 交叉审查达成一致的高/中/低优先级修复与文档精简，收紧远程推送、分支改写与快照校验边界，并降低普通任务的文档必读负担。

## 实际变更

- **`submit-pr`**：
  - `plan` 输出 `plan_sha256`，`apply` 支持 `--expected-head-sha` 与 `--expected-plan-sha256` 绑定预览计划（H1）；
  - `git push` 显式传入 `--no-follow-tags` 避免顺带发布标签（H2）；
  - `list_open_prs` 改用 `--head <head_branch> --limit 1000` 并在 Python 按 `headRepository` / `isCrossRepository` 精确过滤，修复 fork PR 查询（H5）；
  - `git_status_output` 显式传入 `--untracked-files=all`（M2）；修正 `branch.<name>.pushRemote` 优先于 `remote.pushDefault` 的解析顺序（M4）；`branch_policy()` 增加 `lru_cache`（A3）；
  - 将低频截图交付与补传恢复拆入 `skills/submit-pr/references/screenshots.md` 按需加载（A1）。
- **`worktree-rebase-merge`**：
  - 集成协议改为 `git -c rebase.updateRefs=false rebase <frozen-target-oid>`（H3），并补充线性 `range-diff` 与非空 `merge_commits` 内容保全核对（H4）；
  - `collect-integration-facts.py` 的 `range_facts` 新增 `merge_commits` 字段（H4），`branch_policy()` 增加 `lru_cache`（A3）。
- **`review-pr` 与双语 README**：
  - `prepare-pr-branch.sh` 统一 `git status --porcelain=v1 --untracked-files=all` 与退出码检查、`find_branch_worktree` 改用 `worktree list --porcelain -z`（M2），合并两处 merge 失败处理并按未合并索引项区分真实冲突与非冲突失败（M6）；
  - `review_snapshot.py` 补充 `pr`/`threads` 的 `state` 一致性校验（M3）；
  - `problem-review.md` 去重“实现方式评估”长段并链接至 `review/SKILL.md`（A1）；
  - `README.md` 与 `README.en.md` 极短补充显式调用 `review-pr` 的默认行为提示（L1）。

## 验证

- `git diff --check`、`python3.12 scripts/validate-skills.py`、`python3.12 -m compileall -q scripts skills`、`bash -n skills/review-pr/scripts/prepare-pr-branch.sh` 全部通过。
- `skills/worktree-rebase-merge/tests`（6/6）、`skills/submit-pr/tests`（34/34）、`skills/review-pr/tests`（79/79 及最终快照复跑 `test_prepare_pr_branch.py`）、`tests/`（5/5）全部通过。
- 未新增或修改任何测试代码；建议后续在获得测试授权后为 H1–H5、M2–M4 补充针对性回归用例。

## 交付

改动、归档计划与本任务记录随本地提交交付，未执行 push。
