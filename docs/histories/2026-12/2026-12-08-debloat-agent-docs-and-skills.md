# 全面审计并重构 Agent 治理文档与 Skills

- 日期：2026-12-08
- 状态：completed
- 关联计划：[全面审计并重构 Agent 治理文档与 Skills](../../exec-plans/completed/2026-12/2026-12-08-debloat-agent-docs-and-skills.md)

## 执行上下文

- **Environment:** `macOS 27.2.1 / Python 3.12.16`

## 目标

清理 `tisfeng/skills` 仓库治理文档、发布文档与 7 个公开 Skill 中的规则冲突、过时描述、防御性噪音、跨文件复读及高密度压缩长句，保持全部核心安全边界、外部写入授权门禁与 CLI 契约完整（聚焦 `tisfeng/skills`，不改动 `Easydict`）。

## 实际变更

整体目标文档（含 `AGENTS.md`、`docs/`、`release/` 与 7 个 Skill 共 36 份文件）体积由 `101,718` 字节精简至 `79,662` 字节（`-22,056` 字节，`-21.7%`）：

- **Phase 1：消除规则冲突与过时漂移**（`repo-governance` `11,613 -> 9,626` B，`-17.1%`；`release` `6,640 -> 3,983` B，`-40.0%`）：
  - `docs/agents/build-and-test.md` 与 `docs/agents/skills.md` 统一测试规则：取消一刀切禁令，改为修改代码或脚本时同步更新受影响既有测试、必要时补充最小范围真实回归测试，禁止无意义 mock 或仅服务于测试的生产 hook；修正校验命令为 `python3 -B scripts/validate-skills.py`（说明需 Python 3.10+）。
  - `AGENTS.md`、`docs/exec-plans/README.md` 与 `docs/histories/README.md` 统一语言策略（已有文档保持原语言，新建治理文档默认简体中文）及 Plan/History/Review 触发口径；精简 `templates.md` 与 `template.md` 中冗长的 `Agent Name`/`Model` 填表仪式。
  - `release/README.md` 与 `release/changelog/README.md` 删除防御性套话及与 `.github/workflows/` 重复且已漂移的内部实现描述。
  - 移除 `skills/review-pr/references/thread-resolution.md` 末尾错位混入的仓库内部单测规范。
- **Phase 2 & 3：Skill 职责分离、去防御噪音与拆解压缩长句**（7 个 Skill 合计 `83,465 -> 66,053` B，`-20.9%`）：
  - `review-pr`（`33,935 -> 23,202` B，`-31.6%`）：取消 `reporting.md` 强制重读、排版微管理与隐形自检表，合并精简并删除 `report-example.md` 与 `report-example-simple.md`，在 `reporting.md` 保留核心结构、计数规则、分隔线规则及独立拆分的零问题示例与卡片片段。
  - `submit-pr`（`-17.1%`）、`submit-issue`（`-16.2%`）、`git-commit`（`-13.3%`）、`review`（`-12.5%`）、`worktree-rebase-merge`（`-10.5%`）、`code-maintenance`（`-9.5%`）：`SKILL.md` 聚焦定位/红线/流程，`references/` 去掉 `GIT_OPTIONAL_LOCKS=0`、stdout JSON 字段清单、OS 语言环境变量枚举及“不是指令/不构成授权”重复套话，将超长压缩段拆为清晰短条目；`git-commit/SKILL.md` 将日常 `write-tree` 仪式精简为 `git show --name-only --format= HEAD` 与消息/状态核对。

## 验证

- `git diff --check`：通过。
- `python3.12 -B scripts/validate-skills.py`：通过（`Validated 7 skills and repository discovery entries`）。
- 全部 6 个单元测试集（`tests/` 9、`git-commit` 8、`review-pr` 9、`submit-issue` 5、`submit-pr` 5、`worktree-rebase-merge` 4）：**40/40 通过**。
- 独立只读 `review` 审查与复审：修复 1 项 P2（示例内部计数与措辞一致性）与 2 项 P3（分隔线规则与 `git show --name-only`），复审无残留 finding。

## 交付

按 `git-commit` 流程创建经过校验的本地双语提交，未执行 `git push`，未创建或推送发布 tag。
