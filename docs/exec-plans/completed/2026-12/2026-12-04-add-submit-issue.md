# 新增 submit-issue 技能

- 状态：completed
- 创建日期：2026-12-04
- 负责人：Antigravity
- 关联 Issue/PR：none

## 执行上下文

- **Agent Name:** `Antigravity`
- **Model:** `Gemini 4 Neon (High)`
- **Environment:** `macOS 27.2.1 / Xcode 27.2 (27B52)`

## 背景

`skills` 仓库已提供 `submit-pr` 技能用于规范化提交 GitHub PR，但尚缺少用于规划、查重、创建或复用 GitHub Issue 的同类公开技能。参考 `submit-pr` 的结构与 Easydict `.github/ISSUE_TEMPLATE/` 的三类 Issue 模板（`bug`、`feature`、`dev`），需要新增一个跨项目通用的 `submit-issue` 技能，并同步维护仓库发现链接和双语 README 目录。

## 目标与范围

- 目标结果：在 `skills/submit-issue/` 新增完整的 `submit-issue` 公开技能（包含 `SKILL.md`、3 套固定双语模板、工作流与附件契约文档、`issue_content.py` 与 `submit_issue.py` helper 脚本），配置 `.agents/skills/submit-issue` 符号链接并更新 `README.md` / `README.en.md`。
- 允许修改路径：
  - `skills/submit-issue/`
  - `.agents/skills/submit-issue`
  - `README.md`、`README.en.md`
  - `docs/exec-plans/`、`docs/histories/`
- 同任务 history：`docs/histories/2026-12/2026-12-04-add-submit-issue.md`
- 用户限制：不修改 `/Users/isfeng/Code/GitHub/Easydict`；未明确授权新增测试代码，因此不新增或修改测试文件；不执行 `git push`。
- 非目标：不读取或合并目标仓库 `.github/ISSUE_TEMPLATE/`；不实现自动添加 assignee/milestone/project/parent；不添加测试文件。
- 验收标准：
  - `git diff --check`、`python3.12 scripts/validate-skills.py`、`python3.12 -m compileall -q scripts skills` 通过。
  - `tests/test_validate_skills.py` 与 `tests/test_skill_portability.py` 现有测试全部通过。
  - `submit_issue.py` 与 `issue_content.py` 只读 CLI/渲染冒烟检查通过，且审查无阻塞缺陷。
  - 归档计划、记录 history 并创建本地双语提交。

## 工作计划

1. 创建并维护 `docs/exec-plans/active/2026-12-04-add-submit-issue.md`。
2. 创建 `skills/submit-issue/assets/` 下的 `bug`、`feature`、`dev` 三套固定双语模板。
3. 实现 `skills/submit-issue/scripts/issue_content.py` 与 `submit_issue.py`（支持 `preflight`、`plan`、`apply`、标签校验、查重、幂等复用与附件解析）。
4. 编写 `skills/submit-issue/SKILL.md`、`references/workflow.md` 和 `references/attachments.md`。
5. 添加 `.agents/skills/submit-issue` 符号链接并更新 `README.md`、`README.en.md`。
6. 运行静态校验、已有单测和只读 CLI 冒烟检查。
7. 使用 `review` 技能审查全部变更并修复有效问题后复验。
8. 归档执行计划、编写 history，并按 `git-commit` 技能创建本地提交。

## 风险与决策

- 采用固定内置双语模板（`bug`、`feature`、`dev`）并统一以 `## 截图 / Screenshots` 结尾，以保证 `non_screenshot_sha256` 摘要和 `--attach` 校验一致，同时避免硬编码 Easydict 专属链接或路径。
- 标签默认策略：显式 `--label` 必须存在于目标仓库（不存在即停止）；未显式指定且未传 `--no-default-label` 时，仅当目标仓库存在对应默认标签（`bug` / `enhancement` / `dev`）才自动应用。
- `gh issue create --attach` 支持图片与视频但不支持 `.zip` 等日志文件；日志压缩包提示在网页端拖放上传或写入脱敏摘要。

## 进度

- [x] 创建活动执行计划并记录基线（`489d0758666389f3ff8fa7e8a2b5788b6910690a`）
- [x] 创建 3 套固定双语 Issue 模板
- [x] 实现 `issue_content.py` 与 `submit_issue.py`
- [x] 编写 `SKILL.md` 与 `references/` 文档
- [x] 创建发现链接并更新 `README.md` / `README.en.md`
- [x] 完成校验、已有单测与只读冒烟验证
- [x] 完成 `review` 审查及复验
- [x] 归档计划、写入 history 并本地提交

## 验证

- `git diff --check`、`python3.12 scripts/validate-skills.py`（Validated 7 skills and repository discovery entries）、`python3.12 -m compileall -q scripts skills` 全部通过。
- `python3.12 -m unittest discover -s tests -p 'test_validate_skills.py'`（2/2）与 `python3.12 -m unittest discover -s tests -p 'test_skill_portability.py'`（3/3）全部通过。
- `submit_issue.py` `--help` 子命令检查与 `issue_content.py` / `verify_issue` 只读冒烟检查全部通过（覆盖 3 类模板渲染、0-of-N 附件返回、CRLF 规范化及图片/视频附件解析）。
- 未新增测试文件（遵循 `docs/agents/build-and-test.md` 未获明确授权不添加测试的规则）。

## 完成条件

- 所有工作项完成且全部验证通过；无未解决 `review` finding；history 写入且本地提交完成前保持可审计状态。
