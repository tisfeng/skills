# 审计并精简 Agent 文档与 Skills 并下沉机械检查

- 日期：2026-12-07
- 状态：completed
- 关联计划：[审计并精简 Agent 文档与 Skills 并下沉机械检查](../../exec-plans/completed/2026-12/2026-12-07-audit-slim-agent-docs-and-skills.md)

## 执行上下文

- **Agent Name:** `Antigravity`
- **Model:** `Unknown`
- **Environment:** `macOS 27.2.1 / Python 3.12.16`

## 目标

参照 Lauren Tan (@poteto) 的非结构化文本审计方法论，盘点并精简 `tisfeng/skills` 仓库层文档（`AGENTS.md`、`docs/agents/`、`docs/exec-plans/`、`docs/histories/`、`docs/design-docs/`）与全部 7 个 Skill 文档（`SKILL.md` 与 `references/*.md`），收窄 `histories/` 强制触发门槛以对齐 Easydict 口径，并将可机械校验规则下沉到校验器、脚本、单元测试与 CI 中。

## 实际变更

- **收窄 `histories/` 触发口径并精简仓库层文档**（9 份治理文档合计 `14,701 -> 11,613` 字节，`-21.0%`）：
  - `AGENTS.md`（`2,466 -> 2,574` B）与 `docs/histories/README.md`（`1,349 -> 1,374` B）：明确仅在创建了执行计划、涉及跨模块/架构/工程配置决策/复杂排障或用户明确要求时创建 `histories/`，常规小改动由结构化 Git commit message 承载；删除重复的正则描述，改以 `scripts/validate-skills.py` 为唯一校验入口。
  - 精简 `docs/agents/build-and-test.md`（`2,375 -> 1,814` B）、`docs/agents/coding-guidelines.md`（`2,268 -> 1,464` B，移除仓库不存在的 `async/await` 规则及已下沉校验 prose）、`docs/agents/skills.md`（`1,281 -> 1,140` B）、`docs/exec-plans/README.md`（`823 -> 794` B）、`docs/exec-plans/templates.md`（`2,230 -> 1,293` B）与 `docs/histories/template.md`（`1,477 -> 728` B，将不适用的 Xcode 环境说明调整为 Python）；保留 `docs/design-docs/README.md`（432 B）及全部测试授权与外部动作门禁。
- **下沉机械检查与更新 CI / 单元测试**：
  - `scripts/validate-skills.py`：下沉现行 Markdown 相对路径与 `#anchor` 检查（支持 CommonMark 嵌套围栏与 HTML 锚点，并禁止 `skills/` 链接越界）、plan/history 文件名及 `YYYY-MM` 归档目录匹配检查、行尾空白、本机 Unix/Windows 绝对路径、AI 作者文件头、废弃 `docs/release` 引用，以及 Python 内存编译 / `bash -n` / JSON 语法检查；`tests/test_validate_skills.py` 扩展至 4 项测试覆盖全部新守卫。
  - `skills/git-commit/scripts/validate-commit-message.py`：下沉 subject 句末标点校验；`skills/git-commit/tests/test_validate_commit_message.py` 补充句末标点与 `Co-authored-by:` 校验用例。
  - `skills/submit-issue/scripts/submit_issue.py`：在 `validate_creation_attachments` 下沉零字节空附件文件校验（对齐 `submit_pr.py`）；`skills/submit-issue/tests/test_submit_issue.py` 补充对应单测。
  - `.github/workflows/validate.yml` 补齐 `skills/submit-issue/tests` CI 步骤；`.github/workflows/docs.yml` 复用 `python3 scripts/validate-skills.py` 替换重复的内联文件名脚本。
- **精简全部 7 个公开 Skill 文档**（27 份 Skill Markdown 合计 `152,526 -> 93,495` 字节，`-38.7%`；含仓库文档总计 `167,227 -> 105,108` 字节，`-37.1%`）：
  - `review-pr`（`67,288 -> 37,776` B，`-43.9%`）、`submit-pr`（`20,349 -> 11,189` B，`-45.0%`）、`git-commit`（`21,661 -> 14,638` B，`-32.4%`）、`submit-issue`（`14,817 -> 9,364` B，`-36.8%`）、`review`（`10,059 -> 6,954` B，`-30.9%`）、`worktree-rebase-merge`（`9,811 -> 7,384` B，`-24.7%`）、`code-maintenance`（`8,541 -> 6,190` B，`-27.5%`）。
  - 统一删除与 `--help`/源码重复的参数清单、内部实现逐行叙述与重复示例，完整保留安全边界、外部写入授权门禁、CLI 接口、回滚恢复流与固定输出契约。

## 验证

- `git diff --check`：通过。
- `python3.12 -B scripts/validate-skills.py`（及 `python3.11 -B`）：通过（`Validated 7 skills and repository discovery entries`）。
- `python3.12 -m compileall -q scripts skills` 与 `bash -n skills/review-pr/scripts/prepare-pr-branch.sh`：通过。
- 全量 7 个测试集（`python3.12 -B -m unittest discover`）：157/157 全部通过（`tests` 8、`git-commit` 28、`worktree-rebase-merge` 6、`review-pr` 79、`review` 7、`submit-pr` 19、`submit-issue` 10）。
- 独立只读 `review` 审查与复审：初审识别的 4 项 finding（2 P2、2 P3）已全部修复、补测并经复审确认无剩余 finding。

## 交付

按 `git-commit` 流程创建经过校验的本地双语提交，未执行 `git push`，未创建或推送发布 tag。
