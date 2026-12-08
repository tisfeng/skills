# 全面审计并重构 Agent 治理文档与 Skills

- 状态：completed
- 创建日期：2026-12-08
- 负责人：Antigravity
- 关联 Issue/PR：none

## 执行上下文

- **Environment:** `macOS 27.2.1 / Python 3.12.16`

## 背景

此前 Agent 治理文档与 7 个公开 Skill 文档主要由早期辅助起草，叠加了大量重复防御性禁令、跨文件复读、过时流程描述及高密度压缩长句，同时存在测试修改禁令与 Skill 同步测试规则冲突等问题。按用户确认的三项方案落地三阶段重构，在完整保留核心安全边界、授权门禁与 CLI 契约的前提下降低噪音、消除冲突并提升可读性。

## 目标与范围

- 目标结果：
  1. **Phase 1（消除冲突与过时）**：统一 `build-and-test.md` 与 `skills.md` 测试修改口径（选项 A）；修正 `AGENTS.md` 语言规则与 Plan/History/Review 触发口径；移除 `thread-resolution.md` 错位单测规范；更新 `release/README.md` 与现行 CI 的漂移并修正命令硬编码；精简模板冗余上下文。
  2. **Phase 2 & 3（去防御噪音 + 职责分离 + 拆解长句）**：按用户确认将 `review-pr` 报告契约与两份示例合并精简为单一紧凑 `reporting.md`（并删除两份独立示例）；全面清理各 Skill `SKILL.md` 与 `references/` 重复、“不是指令/不构成授权”口头禅及脚本/workflow 内部实现泄漏；拆解超长单行段为易扫描短条目。
  3. 仅聚焦 `tisfeng/skills` 仓库，不动 `Easydict`。
- 允许修改路径：
  - `AGENTS.md`
  - `docs/agents/`
  - `docs/exec-plans/`
  - `docs/histories/`
  - `release/`
  - `skills/`
- 同任务 history：`docs/histories/2026-12/2026-12-08-debloat-agent-docs-and-skills.md`
- 用户限制：仅创建本地提交，不执行 `git push`，不创建或推送发布 tag；严禁削弱核心安全红线、外部写入批准门禁、CLI 接口、固定模板隔离或幂等验证语义。
- 非目标：不修改 Python/Shell 脚本逻辑与单元测试代码；不改动 `Easydict` 仓库；不修改 `completed/` 与 `histories/2026-*` 已归档历史记录。
- 验收标准：
  - `git diff --check`、`python3.12 -B scripts/validate-skills.py`、根目录与全部单元测试通过。
  - 独立只读 `review` 确认无未清理冲突、断链、遗漏引用或安全边界削弱。
  - 归档 plan、创建 history 并创建经过校验的本地双语提交。

## 工作计划

1. 记录 36 份目标文档字节数基线并创建执行计划。
2. 完成 Phase 1：重构 `AGENTS.md`、`docs/agents/`、`docs/exec-plans/`、`docs/histories/` 与 `release/`。
3. 完成 Phase 2 & 3：重构 `skills/` 下全部 7 个 Skill 文档并删除 `review-pr/references/report-example*.md`。
4. 运行全量静态校验与单元测试。
5. 执行独立只读 `review` 审查并修复有效 finding。
6. 归档 plan、创建 history 并完成本地双语提交。

## 风险与决策

- 合并删除 `skills/review-pr/references/report-example.md` 与 `report-example-simple.md` 后，将零问题完整示例与问题卡片片段保留于单一 `skills/review-pr/references/reporting.md`，并保持外部引用锚点完好。
- 独立只读 `review` 初审发现 1 项 P2（`reporting.md` 单示例内部计数与卡片矛盾及措辞混用）与 2 项 P3（`reporting.md` 卡片/模块 `---` 分隔线规则遗漏、`git-commit/SKILL.md` 提交后检查缺少 `git show --name-only --format= HEAD` 文件清单）；已全部修复并经复审确认 0 残留 finding。

## 进度

- [x] 创建 active plan 与基线字节数统计。
- [x] Phase 1：治理与发布文档重构。
- [x] Phase 2 & 3：7 个 Skill 文档重构。
- [x] 全量校验与单测验证。
- [x] 独立只读 `review` 审查及 finding 修复复审。
- [x] 归档 plan、记录 history 并创建本地双语提交。

## 验证

- `git diff --check`：通过。
- `python3.12 -B scripts/validate-skills.py`：通过（`Validated 7 skills and repository discovery entries`）。
- 全部 6 个现有测试集（`tests/` 9、`git-commit` 8、`review-pr` 9、`submit-issue` 5、`submit-pr` 5、`worktree-rebase-merge` 4）：40/40 通过。
- 独立只读 `review` 审查与复审：1 P2、2 P3 已修复并通过复审，最终无残留 finding。

## 完成条件

- 上述验证与独立 `review` 全部通过。
- 本计划归档至 `docs/exec-plans/completed/2026-12/2026-12-08-debloat-agent-docs-and-skills.md`，history 写入 `docs/histories/2026-12/2026-12-08-debloat-agent-docs-and-skills.md`，并完成本地双语提交。
