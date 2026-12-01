# 推进技能架构拆分、分页优化与文档收尾

- 状态：completed
- 创建日期：2026-12-01
- 负责人：isfeng
- 关联 Issue/PR：none

## 执行上下文

- **Agent Name:** `Antigravity`
- **Model:** `Gemini 4 Neon (Medium)`
- **Environment:** `macOS 27.2.1 / Xcode 27.2 (27B52)`

## 背景

上一批已落地高优先级安全修复（H1–H5）及 M2–M4、M6 合并错误分类与主要文档精简。本批推进共识清单中的第二批结构优化：拆分 `submit_pr.py` 的 PR 正文与截图渲染职责（M6）、为 `collect_review_snapshot.py` 增加可选 `changes` 独立分页（M5）、为 `git-commit` 补充提交后 tree OID 漂移提示（原 M1），以及精简 `review-pr/references/reporting.md` 重复条款（A1 收尾）。

## 目标与范围

- 目标结果：从 `submit_pr.py` 抽离内聚的 `pr_content.py` 模块；为 `collect_review_snapshot.py` 增加向后兼容的 `--changes-offset` / `--changes-limit` 分页参数；更新 `commit-range-snapshot.md`、`git-commit/SKILL.md` 与 `review-pr/references/reporting.md`。
- 允许修改路径：`skills/submit-pr/scripts/`、`skills/review/`、`skills/git-commit/SKILL.md`、`skills/review-pr/references/reporting.md` 及本任务计划与 history。
- 同任务 history：`docs/histories/2026-12/2026-12-01-skills-audit-phase2.md`
- 用户限制：未获测试代码修改授权，不修改或新增测试；不 push。
- 非目标：改动既有 CLI 输出默认结构、修改测试文件、将 `prepare-pr-branch.sh` 整体重写为 Python。
- 验收标准：全部仓库校验、`compileall`、相关单测及 `git diff --check` 通过。

## 工作计划

1. 从 `skills/submit-pr/scripts/submit_pr.py` 抽离 `pr_content.py`（纯正文校验、模板渲染与截图解析），在 `submit_pr.py` 中重新导出以保持 100% 兼容。
2. 为 `skills/review/scripts/collect_review_snapshot.py` 增加可选 `--changes-offset` 与 `--changes-limit` 参数，并在 `commit-range-snapshot.md` 文档化续页用法。
3. 更新 `skills/git-commit/SKILL.md`（提交后 tree OID 漂移提示）与 `skills/review-pr/references/reporting.md`（消除重复分割线条款）。
4. 运行全套验证、审查差异、归档计划并本地提交。

## 风险与决策

- `submit_pr.py` 被单测通过 `importlib.util.spec_from_file_location` 加载，已确保 `sys.path` 包含脚本所在目录并重新导出所有抽离符号。
- `collect_review_snapshot.py` 默认不传 `--changes-limit` 时行为与输出结构与原先完全一致；传入时附加 `changes_page` 元数据。

## 进度

- [x] 抽离 `skills/submit-pr/scripts/pr_content.py`
- [x] 为 `collect_review_snapshot.py` 增加 `changes` 独立分页
- [x] 更新 `git-commit/SKILL.md` 与 `review-pr/references/reporting.md`
- [x] 运行全套验证并完成复核
- [x] 归档计划、记录 history 并本地提交

## 验证

- `git diff --check`、`python3.12 scripts/validate-skills.py`、`python3.12 -m compileall -q scripts skills` 通过。
- `skills/review/tests`（7/7）、`skills/submit-pr/tests`（34/34）、`tests/`（5/5）全部通过。
- CLI 冒烟验证 `--changes-limit 0` 返回空 `changes` 且附带准确 `changes_page` 元数据。

## 完成条件

- 仓库校验、`compileall`、全部受影响单测与 `git diff --check` 通过。
- 计划归档至 `docs/exec-plans/completed/2026-12/`，同任务 history 完成并随本地提交交付。
