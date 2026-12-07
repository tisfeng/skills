# 审计并精简 Agent 文档与 Skills 并下沉机械检查

- 状态：completed
- 创建日期：2026-12-07
- 负责人：Antigravity
- 关联 Issue/PR：none

## 执行上下文

- **Agent Name:** `Antigravity`
- **Model:** `Unknown`
- **Environment:** `macOS 27.2.1 / Python 3.12.16`

## 背景

依据 Lauren Tan (@poteto) 的“审计并削减面向智能体的非结构化文本，能用代码/校验器/测试强制执行的就下沉，用实证确保留存文本真正有价值”方法论，需要系统盘点并精简 `tisfeng/skills` 仓库层文档（`AGENTS.md`、`docs/agents/`、`docs/exec-plans/`、`docs/histories/`、`docs/design-docs/`）和全部 7 个 Skill（`review-pr`、`submit-pr`、`git-commit`、`submit-issue`、`review`、`worktree-rebase-merge`、`code-maintenance`），同时将静态与格式约束下沉到校验器、脚本、单元测试和 CI，并对齐 Easydict 收窄 `histories/` 强制触发门槛。

## 目标与范围

- 目标结果：
  1. 收窄 `AGENTS.md` 与 `docs/histories/README.md` 中的 `histories/` 强制触发门槛，并精简 `AGENTS.md`、`docs/agents/`、`docs/exec-plans/`、`docs/histories/` 与 `docs/design-docs/` 中的重复和过时内容。
  2. 将静态检查与结构校验下沉到 `scripts/validate-skills.py`、`skills/git-commit/scripts/validate-commit-message.py`、`skills/submit-issue/scripts/submit_issue.py`、对应单元测试及 `.github/workflows/`（补齐 `submit-issue` CI 测试并复用 `validate-skills.py`）。
  3. 精简全部 7 个 Skill 的 `SKILL.md` 及 `references/*.md`，删除与脚本/`--help`/其他文档重复的内容及内部实现叙述，保留全部安全边界、外部写入批准门禁、脚本接口与固定输出契约。
  4. 归档执行计划、记录同任务 history，经全量测试与 `review` 审查通过后创建本地提交。
- 允许修改路径：
  - `AGENTS.md`
  - `docs/agents/`
  - `docs/exec-plans/`
  - `docs/histories/`
  - `docs/design-docs/`
  - `.github/workflows/`
  - `scripts/validate-skills.py`
  - `tests/`
  - `skills/`
- 同任务 history：`docs/histories/2026-12/2026-12-07-audit-slim-agent-docs-and-skills.md`
- 用户限制：仅创建本地提交，不执行 `git push`，不创建或推送发布 tag；严禁削弱任何安全边界、外部写入批准门禁、脚本接口或固定输出契约。
- 非目标：不重写 Skill 的正常 CLI 接口与 JSON 输出结构；不篡改已归档的历史 `completed/` 与 `histories/2026-*` 记录。
- 验收标准：
  - `python3.12 -B scripts/validate-skills.py`、`python3.12 -m compileall -q scripts skills`、`bash -n skills/review-pr/scripts/prepare-pr-branch.sh`、`git diff --check` 及仓库全部 7 个单元测试集全部通过。
  - 各文档与 Skill 字节数明显下降，且保留全部核心安全边界、外部写入门禁与固定输出契约。
  - 使用 `review` 技能完成全量审查并修复有效 finding，归档 plan/history 并创建经过校验的本地提交。

## 工作计划

1. 创建执行计划并记录改前各文档/Skill 字节数基线。
2. 下沉机械检查至 `scripts/validate-skills.py`、`skills/git-commit/scripts/validate-commit-message.py`、`skills/submit-issue/scripts/submit_issue.py`、单元测试与 `.github/workflows/`。
3. 更新并精简 `AGENTS.md`、`docs/agents/`、`docs/exec-plans/` 与 `docs/histories/`，对齐 `histories/` 触发口径。
4. 精简 `skills/` 下 7 个 Skill 的 `SKILL.md` 与 `references/*.md`，保持安全边界、依赖关系、脚本接口、固定输出契约与有效锚点不变。
5. 运行全量静态检查与全量单元测试，执行独立只读 `review` 审查并修复有效 finding 后复验复审。
6. 归档本计划、创建 history 并按 `git-commit` 流程创建本地双语提交。

## 风险与决策

- 向 `scripts/validate-skills.py` 下沉全仓库校验时，通过 `SKIP_DIR_NAMES` 相对路径过滤、`iter_lines_outside_fences` 跟踪围栏字符与长度（避免 4 反引号外框内嵌 3 反引号块提前闭合）、跳过历史归档目录（`completed/`、`histories/20*`）的现行链接与本机路径检查，并使用内存 `compile()` 避免向隔离 Skill 写入 `__pycache__`。
- 向 `validate-commit-message.py` 下沉 subject 句末标点检查前，已核实仓库近期历史提交与全部单测均无句末句号/标点；向 `submit_issue.py` 下沉零字节附件拦截对齐了 `submit_pr.py` 既有行为。
- 独立只读 `review` 子代理初审提出 4 项 finding（2 个 P2：`validate-skills.py` 嵌套代码围栏提前闭合、Windows 本地路径正则多转义；2 个 P3：`SKIP_DIR_NAMES` 误匹配上级目录、`submit-pr/SKILL.md` 第 3 步把 `--protected-branch` 混同为与 `base`/`default` 相同的无条件拒绝）。已全部修复并补充单测，经 `review` 复审及 Python 3.12 全量校验（157 项单测）复验通过。

## 进度

- [x] 创建 active plan。
- [x] 下沉机械检查并更新 CI / 单测。
- [x] 更新并精简仓库层文档。
- [x] 精简 7 个 Skill 的文档。
- [x] 全量验证与 `review` 审查（含 4 项 finding 修复与复审通过）。
- [x] 归档 plan、记录 history 并创建本地提交。

## 验证

- `git diff --check`：通过。
- `python3.12 -B scripts/validate-skills.py`（及 `python3.11 -B`）：通过（`Validated 7 skills and repository discovery entries`）。
- `python3.12 -m compileall -q scripts skills`：通过。
- `bash -n skills/review-pr/scripts/prepare-pr-branch.sh`：通过。
- 全量 7 个单元测试集（`python3.12 -B -m unittest discover`）：157/157 通过（`tests` 8 + `git-commit` 28 + `worktree-rebase-merge` 6 + `review-pr` 79 + `review` 7 + `submit-pr` 19 + `submit-issue` 10）。
- `review` 技能只读审查与复审：4 项 finding 全部修复并验证，最终快照 0 残留 finding。
- 未直接本地运行的项：GitHub Actions `.github/workflows/validate.yml` 与 `.github/workflows/docs.yml` 实际云端运行（已通过本地等效脚本与测试验证）；`python3.10` 二进制本地未安装（已通过源码语法检查与 Python 3.11/3.12 实测确认兼容）。

## 完成条件

- 上述机械检查、全量单测与 `review` 复审全部通过。
- plan 归档至 `docs/exec-plans/completed/2026-12/2026-12-07-audit-slim-agent-docs-and-skills.md`，history 写入 `docs/histories/2026-12/2026-12-07-audit-slim-agent-docs-and-skills.md`，并完成经过校验的本地双语提交。
