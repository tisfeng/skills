# 精简并加速全部 Skills 与测试套件

- 日期：2026-12-07
- 状态：completed
- 关联计划：[精简并加速 Skills 仓库](../../exec-plans/completed/2026-12/2026-12-07-slim-and-accelerate-skills.md)

## 执行上下文

- **Agent Name:** `Antigravity`
- **Model:** `Unknown`
- **Environment:** `macOS 27.2.1 / Python 3.12.16`

## 目标

全面梳理并重构 `tisfeng/skills` 仓库中的 7 个公开 Skill、仓库校验器与测试套件，消除过度防御的官僚代码（微秒级 TOCTOU 二次重读、SHA-256 自校验回执、冗余阶段、Bash 套壳与大量子进程测试夹具），在完整保留所有安全边界与独立可移植性的前提下，将代码库缩减一半以上并大幅提速。

## 实际变更

- **活跃代码体量削减 61.9%**（`15,124 -> 5,766` 行，文件数 `64 -> 47`）：
  - `skills/review/`（`728 -> 69` 行，`-90.5%`）：删除 `collect_review_snapshot.py` 及其单测，改由 `references/commit-range-snapshot.md` 直接使用 5 条只读原生 `git` 命令。
  - `skills/review-pr/`（`5,255 -> 1,881` 行，`-64.2%`）：删除 `prepare-pr-branch.sh`、`prepare_helper_fingerprint.py`、`snapshot_transport.py`、`prepare_pr_metadata.py`、`pr_identity.py`、`snapshot-protocol.md` 及 3 个旧采集脚本，合并为单次原子 GraphQL + 批量 alias mutation 的 `scripts/pr_review_api.py` 与纯 Python `scripts/prepare_pr.py`；保留完整本地/worktree 隔离、`git_objects`、冲突退出码 2 及基于远程代码的线程回复/resolve 守卫。
  - `skills/submit-pr/`（`2,659 -> 1,075` 行，`-59.6%`）与 `skills/submit-issue/`（`2,217 -> 758` 行，`-65.8%`）：合并 `pr_content.py` / `issue_content.py` 入主脚本；移除 `--apply-receipt`、`--verify-pr`/`--verify-issue`、`plan_sha256`、`timings_ms`、法医式附件后缀解析与 `submit-issue preflight`；改用单次 `git remote -v`、并发 `gh repo view` 及单次 GraphQL 查询（仓库+父仓+标签）。
  - `skills/git-commit/`（`1,996 -> 651` 行，`-67.4%`）：删除 `commit-change-stats.py` 及其单测与重复示例文档 `post-commit-report-example.md`，改用原生 `git --shortstat`；`validate-commit-message.py` 瘦身并支持 stdin（`--file -`）；`branch_name.py` 为常规分支增加纯 Python fast-path 并保留全部 CLI/API 契约。
  - `skills/worktree-rebase-merge/`（`935 -> 429` 行，`-54.1%`）：`collect-integration-facts.py` 移除 `content_fingerprint` 与二次稳定性重读，合并 `rev-parse` 与单次 `git log` 解析，保留实时 `ls-remote --symref` 目标解析与脏目标暂停守卫。
  - 仓库基础设施：[`scripts/validate-skills.py`](../../../scripts/validate-skills.py)（`611 -> 395` 行）合并全仓遍历为单遍扫描；[`tests/test_skill_portability.py`](../../../tests/test_skill_portability.py) 改用 POSIX `#!/bin/sh` mock `gh` 与 `setUpClass` 复用；[`.github/workflows/validate.yml`](../../../.github/workflows/validate.yml) 移除已删除的 `review` 测试与 Bash 语法步骤。

## 验证

- `git diff --check`、`python3.12 -m compileall -q scripts skills`（已清理 `__pycache__`）与 `python3.12 -B scripts/validate-skills.py`（`Validated 7 skills and repository discovery entries`）：全部通过。
- 全量测试与校验对比（`python3.12 -B`）：`113.40s -> 5.97s`（**19.0x 提速**），其中 `validate-skills` `0.24s -> 0.12s`、`tests` `6.53s -> 2.08s`、`git-commit` `4.47s -> 0.15s`、`review-pr` `67.55s -> 1.53s`、`submit-issue` `5.90s -> 0.07s`、`submit-pr` `17.32s -> 1.15s`、`worktree-rebase-merge` `5.73s -> 0.88s`。
- `python3 -B`（Python 3.15.2）全量 7 项检查与测试全部通过（`7.66s`）。
- 只读 `review` 发现并修复了 3 项 defect（`range_facts` merge commit 去重、本地脏工作树检查提前到 `ensure_remote`/`fetch` 之前、附件目录与 `body.md` 隔离）。

## 交付

按 `git-commit` 流程创建经过校验的本地双语提交，未执行 `git push`，未创建或推送发布 tag。
