# 落地全量技能审查共识改进

- 状态：completed
- 创建日期：2026-12-01
- 负责人：isfeng
- 关联 Issue/PR：none

## 执行上下文

- **Agent Name:** `Antigravity`
- **Model:** `Gemini 4 Neon (Medium)`
- **Environment:** `macOS 27.2.1 / Xcode 27.2 (27B52)`

## 背景

由主 Agent 与 Codex（`gpt-6.2-astra`）对 `skills/` 下全部 6 个公开技能独立审查并交叉核验后，达成一致改进清单，涵盖远程写入安全边界（H1–H5）、工作树/快照/配置一致性（M2–M4、M6）、文档渐进式披露精简（A1）以及少量体验与代码卫生优化（L1、A3）。

## 目标与范围

- 目标结果：在保持全部现有测试通过、不新增或修改测试代码的前提下，落地 H1–H5、M2–M4、M6（合并错误分类）、A1（文档拆分与去重）、L1、A3。
- 允许修改路径：`skills/submit-pr/`、`skills/worktree-rebase-merge/`、`skills/review-pr/`、`README.md`、`README.en.md` 及本任务计划与 history。
- 同任务 history：`docs/histories/2026-12/2026-12-01-skills-audit-fixes.md`
- 用户限制：未获测试代码修改授权，不修改或新增测试；不 push。
- 非目标：`submit_pr.py` 大规模模块拆分、`prepare-pr-branch.sh` 迁为 Python、`collect_review_snapshot.py` 分页协议改动，以及需同步修改测试替身的 6 字段身份检查。
- 验收标准：仓库结构校验、`compileall`、`bash -n`、全部相关测试套件及 `git diff --check` 通过，并通过 `review` 审查无未解有效 finding。

## 工作计划

1. 落地 `submit-pr` 的 H1（plan 凭据绑定）、H2（`--no-follow-tags`）、H5（fork PR 精确查询过滤）、M2（`--untracked-files=all`）、M4（`pushRemote` 优先级）与 A3（`branch_policy` 缓存）。
2. 落地 `worktree-rebase-merge` 的 H3（`-c rebase.updateRefs=false`）、H4（`merge_commits` 枚举与非线性改写验收）与 A3（`branch_policy` 缓存）。
3. 落地 `review-pr` 的 M2（`status` 退出码、`--untracked-files=all`、`worktree list --porcelain -z`）、M3（`pr`/`threads` `state` 一致性）与 M6（统一合并失败错误分类）。
4. 落地 A1（拆分 `submit-pr/references/screenshots.md`、精简 `review-pr` 重复条款）与 L1（双语 README 极短补充 `review-pr` 默认行为）。
5. 运行全套验证，执行 `review` 审查，归档计划并本地提交。

## 风险与决策

- `H1` 使用可选参数 `--expected-head-sha` / `--expected-plan-sha256` 保持 CLI 向后兼容。
- `H5` 使用 `gh pr list --head <head_branch> --limit 1000` 并在 Python 按 `headRepository` 精确过滤，兼容现有测试替身。
- `M3` 在 `collect_snapshot` 比对 `pr["state"]` 与 `threads["state"]`，不改动 5 字段身份查询字符串以免破坏既有可移植性测试替身。

## 进度

- [x] 实施 `submit-pr` 修复与文档拆分
- [x] 实施 `worktree-rebase-merge` 修复
- [x] 实施 `review-pr` 修复与文档精简
- [x] 更新双语 README
- [x] 运行全套验证并完成 `review` 审查
- [x] 归档计划、记录 history 并创建本地提交

## 验证

- `git diff --check`、`python3.12 scripts/validate-skills.py`、`python3.12 -m compileall -q scripts skills`、`bash -n skills/review-pr/scripts/prepare-pr-branch.sh` 全部通过。
- `skills/worktree-rebase-merge/tests`（6/6）、`skills/submit-pr/tests`（34/34）、`skills/review-pr/tests`（79/79，补齐剩余 4 处 `status` 后复跑 `test_prepare_pr_branch.py` 通过）与 `tests/`（5/5）全部通过。
- 审查最终代码差异，确认全部 `git status --porcelain=v1` 检查已统一且无未解有效 finding。

## 完成条件

- 全部仓库校验、语法检查和现有单测通过。
- `review` 审查通过且无未解有效 finding。
- 计划归档至 `docs/exec-plans/completed/2026-12/`，同任务 history 完成并随本地提交交付。
