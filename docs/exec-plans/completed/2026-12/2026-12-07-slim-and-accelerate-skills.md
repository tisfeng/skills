# 精简并加速 Skills 仓库

<!-- 文件名：YYYY-MM-DD-<slug>.md；仅用于多步骤、跨模块或高风险任务。 -->

- 状态：completed
- 创建日期：2026-12-07
- 负责人：Antigravity
- 关联 Issue/PR：none

## 执行上下文

- **Agent Name:** `Antigravity`
- **Model:** `Unknown`
- **Environment:** `macOS 27.2.1 / Python 3.12.16`

## 背景

当前 `tisfeng/skills` 仓库包含 7 个公开 Skill（64 个活跃文件、15,124 行，全量校验与测试耗时 113.40s）。由于早期编写过程中引入了大量微秒级 TOCTOU 二次重读、SHA-256 自校验回执、`1,060` 行 Bash 包装及全部走子进程/独立建仓的测试夹具，造成代码库膨胀且执行缓慢。本次按 4 个阶段全面瘦身并提速，同时完整保留所有安全边界与可移植性契约。

## 目标与范围

- 目标结果：活跃代码库行数 <= 6,500 行（削减 > 57%）；大幅降低测试耗时、本地进程数与 GitHub API RTT，所有安全守卫完整保留。
- 允许修改路径：`skills/`、`scripts/`、`tests/`、`.github/workflows/validate.yml`、`docs/exec-plans/`、`docs/histories/`
- 同任务 history：`docs/histories/2026-12/2026-12-07-slim-and-accelerate-skills.md`
- 用户限制：仅优化当前 `tisfeng/skills` 项目，不修改 `Easydict`；不执行 `git push` 或创建发布 tag；`commit-change-stats.py` 删除改用原生 `git --shortstat`；`prepare-pr-branch.sh` 直接替换为 `prepare_pr.py`。
- 非目标：不新增外部依赖；不破坏独立安装可移植性与零 `__pycache__` 写入约束；不修改历史归档记录。
- 验收标准：
  - `git diff --check`、`python3.12 -B scripts/validate-skills.py` 与 `python3.12 -m compileall -q scripts skills` 通过；
  - 全部单元测试与可移植性测试在 `python3.12 -B` 与 `python3 -B` 下 100% 通过；
  - 活跃代码总行数 <= 6,500 行；
  - 完成只读 `review` 修复 3 项 finding、归档计划并记录 history 后创建本地双语提交。

## 工作计划

1. Phase 1：精简 `skills/review/`（删除包装脚本改用原生 `git`）并重构 `skills/review-pr/`（合并为 `pr_review_api.py` 与 `prepare_pr.py`，移除指纹/分页传输/Bash 包装，改为批量 GraphQL 与高速测试）。
2. Phase 2：重构 `skills/submit-pr/` 与 `skills/submit-issue/`（合并内容模块、移除 `preflight`/`--apply-receipt`/`plan_sha256`/法医附件解析、并发与单次 GraphQL 查询，保留核心安全守卫）。
3. Phase 3：精简 `skills/git-commit/`（删除 `commit-change-stats.py` 与重复示例、`validate-commit-message.py` 瘦身并支持 stdin、`branch_name.py` 纯 Python fast-path）与 `skills/worktree-rebase-merge/`（`collect-integration-facts.py` 去掉二次重读与 `content_fingerprint`，合并 `git` 调用）。
4. Phase 4：优化 `scripts/validate-skills.py`（单遍扫描）、加速 `tests/test_skill_portability.py`（POSIX `sh` mock + `setUpClass` 复用）、更新 `.github/workflows/validate.yml`、全仓排查死链接、执行验证与只读 `review` 修复、归档计划并本地提交。

## 风险与决策

- 保持 `branch_name.py` 全部 CLI 子命令与 Python API 签名兼容，并确保跨 Skill 加载不向 `git-commit` 写入 `__pycache__`。
- `submit-issue` 保持零兄弟 Skill 依赖与非 Git 目录可运行。
- 保留所有核心安全守卫：脏工作树拦截、保护分支阻止、`--expected-head-sha`、精确 SHA `--no-follow-tags` 推送、单条精确幂等复用、`--issue-policy forbid`、实时 `ls-remote --symref` 目标解析、`git_objects` 本地领先分支审查与 `--worktree` 隔离。
- 在实测全量运行时间从 `113.40s` 降至 `5.97s`（Python 3.12，19.0x 提速）后，经重审确认保留 4 个 Git 技能的真实 `git` 集成测试，不进一步 mock 真实 Git 端到端链路。

## 进度

- [x] 创建活跃执行计划
- [x] Phase 1：重构 `review` 与 `review-pr`
- [x] Phase 2：重构 `submit-pr` 与 `submit-issue`
- [x] Phase 3：精简 `git-commit` 与 `worktree-rebase-merge`
- [x] Phase 4：优化校验器、可移植性测试、CI、只读 review 修复、归档与交付

## 验证

- 基线：`15,124` 活跃行（64 文件）；全量校验与测试 `113.40s`（157 用例）。
- 终态：`5,766` 活跃行（47 文件，**-61.9%**）；`python3.12 -B` 全量校验与测试 `5.97s`（**19.0x** 提速，40 个核心用例全通过），`python3 -B`（3.15.2）全量 `7.66s` 全通过。
- 只读 `review` 发现并修复 3 项 finding：`collect-integration-facts.py` merge commit 去重与 `lstrip("\n")`、`prepare_pr.py` 本地脏工作树检查提前到 `ensure_remote`/`fetch` 之前、`submit_pr.py`/`submit_issue.py` 附件目录与 `body.md` 隔离。

## 完成条件

- 上述验收标准全部满足，且无未解决阻塞或遗留引用。
