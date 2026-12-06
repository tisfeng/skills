# 改进 review-pr 审查流程并支持 Co-authored-by

- 状态：completed
- 创建日期：2026-12-07
- 负责人：Antigravity
- 关联 Issue/PR：none

## 执行上下文

- **Agent Name:** `Antigravity`
- **Model:** `Gemini 4 Neon (High)`
- **Environment:** `macOS 27.2.1 / Xcode 27.2 (27B52)`

## 背景

当前 `review-pr` 已经能够收集 PR 与关联 Issue、审查语义正确性与替代实现、检查 CI 与线程并完成最终刷新，但在以下维护决策环节仍偏隐式：缺少对 Issue/PR 关键主张的逐条核查、问题价值与范围门禁、非琐碎 PR 的先独立构思参考方案再对照、结构化处置路径建议（直接采纳、采纳并补 follow-up、修复后再合并、不采纳另行实现、建议关闭、待确认），以及修前/修后同条件对照与基线既有红 CI 归因。同时，当采用“另行实现并署名原作者”路径并使用 `git-commit` 提交时，`validate-commit-message.py` 会将 `Co-authored-by:` 拒绝为不支持的 footer。

## 目标与范围

- 目标结果：
  1. 在 `skills/review-pr/` 的 6 份文档中补齐主张核查与价值门禁、独立参考方案对照、结构化处置建议与合并条件口径、修前/修后对照验证及基线既有红 CI 归因。
  2. 在 `skills/git-commit/` 中支持整条提交消息末尾全局 `Co-authored-by` Git trailer 契约与确定性校验。
- 允许修改路径：
  - `skills/review-pr/SKILL.md`
  - `skills/review-pr/references/problem-review.md`
  - `skills/review-pr/references/evidence-workflow.md`
  - `skills/review-pr/references/reporting.md`
  - `skills/review-pr/references/report-example.md`
  - `skills/review-pr/references/report-example-simple.md`
  - `skills/git-commit/references/commit-message.md`
  - `skills/git-commit/scripts/validate-commit-message.py`
  - `docs/exec-plans/active/2026-12-07-improve-review-pr-and-co-author.md`（已归档至 `docs/exec-plans/completed/2026-12/2026-12-07-improve-review-pr-and-co-author.md`）
  - `docs/histories/2026-12/2026-12-07-improve-review-pr-and-co-author.md`
- 同任务 history：`docs/histories/2026-12/2026-12-07-improve-review-pr-and-co-author.md`
- 用户限制：不新增或修改测试代码；不执行 `git push` 或外部写入；保持 `review-pr` 既定授权边界不扩大。
- 非目标：不修改 `review-pr` helper 脚本，不新增自动 merge/close/follow-up 编排脚本，不将 `review-pr` 扩展为无 PR 的纯 Issue 分诊工具，不修改测试文件。
- 验收标准：
  - `review-pr` 6 份文档契约完整、口径一致、无重复条款且符合 `AGENTS.md` 单一职责与相对链接规则。
  - `git-commit` 契约与 `validate-commit-message.py` 正确接受并校验末尾 `Co-authored-by` 块，拒绝错位、格式错误和重复邮箱，且所有既有单测不变通过。
  - 仓库校验、现有单测、临时 CLI 验证、本地只读审查均通过。

## 工作计划

1. 更新 `skills/review-pr/` 下 6 份 Skill 文档。
2. 更新 `skills/git-commit/references/commit-message.md` 与 `skills/git-commit/scripts/validate-commit-message.py`。
3. 运行静态检查、Skill 校验器、既有单测（含可移植性测试）及临时 CLI 验证（含 `git interpret-trailers` 校验）。
4. 使用 `review` 契约对全部变更执行本地只读审查并修复有效 finding。
5. 归档本计划、写入同任务 history，并按 `git-commit` 流程创建本地提交。

## 风险与决策

- 仅扩展 `validate-commit-message.py` 支持整条消息末尾连续的 `Co-authored-by:` trailer（不放在语言区块内重复），在 `validate_message()` 分支前剥离并校验，以复用全部现有中/英区块与 `References:` 校验。
- `review-pr` 中的处置建议（含 A/B/C 与关闭）严格界定为审查建议，不扩大 merge、改码、关闭 PR、创建替代 PR 或 push 的授权；“方案认可”与“合并条件满足”严格拆分，避免跳过必需验证。
- 经只读审查（Codex 复核与主控核验）修正了 F1–F7：区分前序正文续行、末段末尾连续第 0 列 trailer 候选与独立 `Co-authored-by` 段落；为姓名与邮箱补充控制字符和 RFC 5321/1035 长度校验；拒绝仅含空白的额外分隔空行；明确 CI 归因的“已确认由 PR 引入”“基线既有失败”“目标 base 也存在同类失败（PR 是否引入未确认）”与“归因未确认”口径；修复示例及交付检查的合并条件表述。
- 用户未明确授权新增测试代码，严格遵守 `docs/agents/build-and-test.md` 不改动测试文件，以临时 CLI 实测覆盖 `Co-authored-by` 边界并在交付时向用户说明可按需补测。

## 进度

- [x] 创建 active plan。
- [x] 更新 `skills/review-pr/` 的 6 份文档。
- [x] 更新 `skills/git-commit/` 文档与校验脚本。
- [x] 完成验证（`git diff --check`、`validate-skills.py`、`compileall`、既有单测、临时 CLI 验证、交付检查走查）。
- [x] 完成本地只读审查并修复所有有效 finding。
- [x] 归档计划、记录 history 并准备本地提交。

## 验证

- `git diff --check`：通过。
- `python3.12 scripts/validate-skills.py`：通过（`Validated 6 skills and repository discovery entries`）。
- `python3.12 -m compileall -q scripts skills`：通过。
- `python3.12 -B -m unittest discover -s skills/review-pr/tests -p 'test_*.py'`：79 项通过（在 `skills/review-pr/` 最终快照运行）。
- `python3.12 -B -m unittest discover -s skills/git-commit/tests -p 'test_*.py'`：27 项通过。
- `python3.12 -B -m unittest discover -s tests -p 'test_skill_portability.py'`：3 项通过。
- 临时 CLI 验证（含 `git interpret-trailers --parse` 与 `commit-message.md` 文档示例）：9 个合法样本（含单/双语、单字及 Unicode 姓名、前序/末段正文续行含 `Co-authored-by:`、RFC 上限 64/63/254 邮箱、CRLF）与 25 个非法样本（含错置、间距异常、空白空行、姓名尖括号/控制字符、非法或超长邮箱、大小写重复邮箱等）全部符合预期。

## 完成条件

- 允许范围内修改全部完成，未修改测试文件。
- 所有计划内静态检查、既有单测与临时 CLI 验证全部通过。
- 本地只读审查无未解决阻塞项，plan 已归档且 history 已记录。
