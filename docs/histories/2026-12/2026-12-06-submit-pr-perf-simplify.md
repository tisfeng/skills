# 重构 submit-pr 执行边界与测试架构（方案 B）

- 日期：2026-12-06
- 状态：completed
- 关联计划：[重构 submit-pr 执行边界与测试架构（方案 B）](../../exec-plans/completed/2026-12/2026-12-06-submit-pr-perf-simplify.md)

## 执行上下文

- **Agent Name:** `Antigravity`
- **Model:** `Unknown`
- **Environment:** `macOS 27.2.1 / Xcode 27.2 (27B52)`

## 目标

在不破坏任何公开 CLI 参数、JSON 字段、安全防漂移校验和旧截图兼容契约的前提下，对 `skills/submit-pr/` 实施方案 B 重构：消除同一次调用内的重复 Git 读取、压缩 `workflow.md` 冗余文本、重构 `test_submit_pr.py` 测试夹具与分层结构。

## 实际变更

- 更新 `skills/submit-pr/scripts/submit_pr.py`（1,822 → 1,485 行）：
  - 提取公共辅助（`optional_git_locks`、`is_ancestor`、`inspect_remotes`、`PR_JSON_FIELDS`、`_load_branch_policy` 进程内缓存），精简重复参数定义与校验分支。
  - 新增精确 POSIX ERE `read_branch_config`（`git config --null --get-regexp`），以单次字节流读取替代 4 次 `git config --get`，按键覆盖后再按 `locale.getpreferredencoding(False)` 解码，兼容无等号置空覆盖及无关/被覆盖键的非 UTF-8 字节。
  - 在 `apply_command` 内传递已准备内容、工作树状态与已校验分支集合，消除同调用内冗余的 `git branch`、`git status` 与分支名称校验，同时保留 `preflight_branch_safety`、`fetch_base` 后复检、写入前 `unique_push_url` 检查及串行 `github_repository_info`。
- 更新 `skills/submit-pr/references/workflow.md`（297 → 123 行）：合并重复陈述并完整保留 `#github-写入`、`#幂等验证`、`#验证附件交付` 等所有锚点与硬契约。
- 更新 `skills/submit-pr/tests/test_submit_pr.py`（1,524 → 970 行）：
  - 用 `SeededRepoMixin`（`setUpClass` 单次构建种子仓、`shutil.copytree` 隔离单测工作区）和 POSIX `/bin/sh` `FAKE_SSH_SH` 替代每用例重复建仓与 Python `fake-ssh`。
  - 拆分为 `RenderTests`（6 项）、`InProcessWorkflowTests`（8 项，进程内覆盖分支/拓扑/漂移/媒体/CRLF/配置边界）与 `SubprocessE2ETests`（5 项，真实子进程端到端验证）。
- `skills/submit-pr/` 合计由 3,734 行降至 2,669 行（净减 1,065 行，-28.5%）。

## 验证

- `git diff --check` 通过。
- `python3.12 scripts/validate-skills.py` 通过（Validated 6 skills and repository discovery entries）。
- `python3.12 -m compileall -q scripts skills` 通过。
- `python3.12 -m unittest discover -s skills/submit-pr/tests -p 'test_*.py' -v` 通过（19 tests OK，24.182s；原 40 项串行耗时 68.19s）。
- `python3.12 -m unittest discover -s tests -p 'test_skill_portability.py'` 通过（3 tests OK，4.266s）。
- Codex 独立只读审查提出的 6 项发现及随后 `read_branch_config` 非 UTF-8 locale 边界均已修复并通过最终验证。

## 交付

归档执行计划并本地提交 `skills/submit-pr/` 源码、文档、测试、归档计划与本变更记录；未执行 `git push` 或版本发布。
