# 补充 submit-issue 单元测试与移植性回归用例

- 日期：2026-12-04
- 状态：completed
- 关联计划：none

## 执行上下文

- **Agent Name:** `Antigravity`
- **Model:** `Gemini 4 Neon (High)`
- **Environment:** `macOS 27.2.1 / Xcode 27.2 (27B52)`

## 目标

根据授权为 `submit-issue` 补充覆盖模板渲染、输入校验、工作流安全门禁、附件上传恢复与隔离消费方移植性的自动化测试。

## 实际变更

- **单测与集成测试（`skills/submit-issue/tests/test_submit_issue.py`）**：新增 `RenderAndValidationTests`（3 类固定模板渲染、跨类型/缺失/格式校验、部分截图转义与提示、媒体与归档文件识别）与 `WorkflowIntegrationTests`（基于隔离仓库与 fake `gh` 验证 `preflight` fork 根发现与仓库/标签门禁、`plan` 查重与 Git 只读保护、`apply` 计划漂移拒绝、同标题幂等复用与冲突停止、图片/视频/部分与零附件上传恢复，以及 `--apply-receipt` + `--verify-issue` 补传与 CRLF 复验）。
- **移植性回归测试（`tests/test_skill_portability.py`）**：扩展 `FAKE_GH` 支持 `hasIssuesEnabled`/`isArchived`、`label list` 与 `issue list`，并新增 `test_copied_submit_issue_runs_standalone_in_git_and_non_git_consumers`，验证独立复制 `submit-issue` 在无 `git-commit`、无 `AGENTS.md`、存在冲突仓库 Issue 模板及非 Git 目录下均可正常运行且不修改 Git 状态。

## 验证

- `git diff --check`、`python3.12 scripts/validate-skills.py`（Validated 7 skills and repository discovery entries）与 `python3.12 -m compileall -q scripts skills` 全部通过。
- `python3.12 -m unittest discover -v -s skills/submit-issue/tests -p 'test_*.py'`（9/9）通过。
- `python3.12 -m unittest discover -v -s tests -p 'test_validate_skills.py'`（2/2）与 `python3.12 -m unittest discover -v -s tests -p 'test_skill_portability.py'`（4/4）全部通过。

## 交付

测试代码与本任务记录随本地提交交付，未执行 `git push`。
