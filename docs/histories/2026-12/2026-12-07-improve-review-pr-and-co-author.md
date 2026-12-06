# 改进 review-pr 审查流程并支持 Co-authored-by

- 日期：2026-12-07
- 状态：completed
- 关联计划：[改进 review-pr 审查流程并支持 Co-authored-by](../../exec-plans/completed/2026-12/2026-12-07-improve-review-pr-and-co-author.md)

## 执行上下文

- **Agent Name:** `Antigravity`
- **Model:** `Gemini 4 Neon (High)`
- **Environment:** `macOS 27.2.1 / Xcode 27.2 (27B52)`

## 目标

为 `review-pr` 补齐关键主张逐条核查、问题价值与范围门禁、非琐碎 PR 先独立构思参考方案再对照、结构化处置路径建议（直接采纳、采纳并补 follow-up、修复后再合并、不采纳另行实现、建议关闭、待确认）、修前/修后同条件对照及 CI 归因规则；同时扩展 `git-commit` 支持整条提交消息最末尾的全局 `Co-authored-by` Git trailer。

## 实际变更

- 更新 `skills/review-pr/` 下 6 份文档：
  - `skills/review-pr/SKILL.md`：在审查流程串联主张核查、价值判断与独立参考方案对照，重申处置建议不扩大 merge/改码/关闭 PR/创建替代 PR/push 授权，明确价值偏低时仍需履行完整 PR 审查与最终刷新。
  - `skills/review-pr/references/problem-review.md`：新增“主张核查与价值判断”章节（复杂 PR 逐条核对关键主张、四类价值/范围判断、与 `C/F/Q` 计数解耦），并在“交接与核对”要求非琐碎 PR 先基于冻结基线与核实目标构思最小参考方案再对照，以及在最终复验中同步更新相关判断。
  - `skills/review-pr/references/evidence-workflow.md`：补充修前/修后同条件对照端点选择（`frozen-merge-base` vs 远程 head；`frozen-base` vs 集成候选）、运行时对照安全边界（不静默切换 checkout、不留临时产物、不把 `git_objects` 本地领先测试归属给远程 PR）及失败 CI 四类归因口径（已确认由 PR 引入、基线既有失败、目标 base 也存在同类失败（PR 是否引入未确认）、归因未确认）。
  - `skills/review-pr/references/reporting.md`：在审查结论明确六类处置建议，将“方案认可”与“合并条件满足”及“剩余条件核实情况”严格拆分，要求另行实现时按 `git-commit` 契约保留 `References:` 并按条件附 `Co-authored-by`，同步更新验证区最低信息与交付检查表。
  - `skills/review-pr/references/report-example.md` 与 `skills/review-pr/references/report-example-simple.md`：对齐最新报告与验证区契约。
- 更新 `skills/git-commit/` 下 2 个文件：
  - `skills/git-commit/references/commit-message.md`：新增“共同作者（Co-authored-by）”章节与双语完整示例，规定其位于整条消息最末尾（不在双语区块内重复）、块前恰好空一行、按邮箱忽略大小写去重及公开邮箱隐私边界。
  - `skills/git-commit/scripts/validate-commit-message.py`：新增 `find_co_author_start`、`validate_email_lengths` 与 `strip_and_validate_co_authors`，在 `validate_message()` 分支前剥离并校验末尾连续 `Co-authored-by:` 块（支持单/双语及 CRLF、校验 `Name <email>` 与 RFC 5321/1035 长度上限、排除控制字符与空白空行绕过、不误判前序/末段正文续行）。

## 验证

- `git diff --check` 通过。
- `python3.12 scripts/validate-skills.py` 通过（`Validated 6 skills and repository discovery entries`）。
- `python3.12 -m compileall -q scripts skills` 通过。
- `python3.12 -B -m unittest discover -s skills/review-pr/tests -p 'test_*.py'`：79 项通过（在 `skills/review-pr/` 最终快照运行）。
- `python3.12 -B -m unittest discover -s skills/git-commit/tests -p 'test_*.py'`：27 项通过。
- `python3.12 -B -m unittest discover -s tests -p 'test_skill_portability.py'`：3 项通过。
- 临时 CLI 验证（含 `git interpret-trailers --parse` 与文档示例验证）：9 个合法样本与 25 个非法样本全部符合预期。因用户未明确要求新增测试，按 `docs/agents/build-and-test.md` 未修改任何测试文件。

## 交付

创建本地双语提交，未执行 `git push` 或版本发布。
