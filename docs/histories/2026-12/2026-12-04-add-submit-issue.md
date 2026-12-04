# 新增 submit-issue 技能

- 日期：2026-12-04
- 状态：completed
- 关联计划：[执行计划](../../exec-plans/completed/2026-12/2026-12-04-add-submit-issue.md)

## 执行上下文

- **Agent Name:** `Antigravity`
- **Model:** `Gemini 4 Neon (High)`
- **Environment:** `macOS 27.2.1 / Xcode 27.2 (27B52)`

## 目标

参考 `submit-pr` 技能架构与 Easydict `.github/ISSUE_TEMPLATE/` 模板结构，在 `skills` 仓库新增跨项目通用的 `submit-issue` 公开技能，并同步维护发现入口与双语 README 目录。

## 实际变更

- **固定双语模板（`skills/submit-issue/assets/`）**：新增 `bug_report_template.md`、`feature_request_template.md` 与 `dev_issue_template.md`，覆盖 `bug`、`feature`、`dev` 三类 Issue，均以 `## 截图 / Screenshots` 结尾且不硬编码特定仓库文案。
- **Helper 模块（`skills/submit-issue/scripts/`）**：新增 `issue_content.py`（内容校验、模板渲染、HTTPS/引用/标签校验与图片/视频附件解析）与 `submit_issue.py`（`preflight`、`plan`、`apply` CLI、仓库可用性检查、标签存在性校验、查重、同标题开放 Issue 幂等复用、写后读回验证及基于回执的补传校验）。
- **技能文档与发现入口**：新增 `skills/submit-issue/SKILL.md`、`references/workflow.md` 与 `references/attachments.md`；创建 `.agents/skills/submit-issue -> ../../skills/submit-issue` 相对符号链接，并在 `README.md` 与 `README.en.md` 中补充技能说明与目录条目。

## 验证

- `git diff --check`、`python3.12 scripts/validate-skills.py`（Validated 7 skills and repository discovery entries）与 `python3.12 -m compileall -q scripts skills` 全部通过。
- `tests/test_validate_skills.py`（2/2）与 `tests/test_skill_portability.py`（3/3）全部通过。
- `submit_issue.py` `--help` 子命令检查与 `issue_content.py` / `verify_issue` 只读冒烟检查全部通过。

## 交付

改动、归档计划与本任务记录随本地提交交付，未执行 `git push`。
