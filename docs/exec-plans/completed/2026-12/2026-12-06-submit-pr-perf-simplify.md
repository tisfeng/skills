# 重构 submit-pr 执行边界与测试架构（方案 B）

- 状态：completed
- 创建日期：2026-12-06
- 负责人：Antigravity
- 关联 Issue/PR：none

## 执行上下文

- **Agent Name:** `Antigravity`
- **Model:** `Unknown`
- **Environment:** `macOS 27.2.1 / Xcode 27.2 (27B52)`

## 背景

`submit-pr` 现有实现共 3,734 行（`submit_pr.py` 1,822 行、`test_submit_pr.py` 1,524 行、`workflow.md` 297 行）。单次 `apply` 在本地假 `gh` 环境下仍启动 31 次子进程（含多次重复的 `git branch`、`git config`、`git remote get-url`、`git status` 与 `git ls-remote`），40 项测试串行耗时约 68–70 秒。需要按方案 B 在不破坏任何契约、安全校验或旧截图兼容性的前提下大幅压缩测试耗时、减少本地重复子进程并精简代码与文档。

## 目标与范围

- 目标结果：优化 `submit_pr.py` 单次调用内的 Git/GitHub 读取与代码结构、精简 `workflow.md` 重复表述、重构 `test_submit_pr.py` 为“种子仓拷贝 + 进程内高频测试 + 精锐真实子进程 E2E”。
- 允许修改路径：`skills/submit-pr/scripts/submit_pr.py`、`skills/submit-pr/references/workflow.md`、`skills/submit-pr/tests/test_submit_pr.py`，以及本任务的 plan 与 history。
- 同任务 history：`docs/histories/2026-12/2026-12-06-submit-pr-perf-simplify.md`
- 用户限制：零破坏性（保留全部 CLI 参数、JSON 字段、旧截图兼容、安全防漂移边界与 `git remote get-url` 解析）；测试仅保留有实际意义的回归验证，禁止垃圾测试膨胀；不执行 `git push`。
- 非目标：修改 `resolve_repository_context` 的显式 `--repo <fork>` 拓扑检查、改动其他 Skill 或推送远程。
- 验收标准：重构前后公开行为、退出码与 JSON 输出等价；`submit-pr` 测试大幅提速且全数通过；`validate-skills.py`、`compileall`、`test_skill_portability.py` 与 `git diff --check` 全部通过。

## 工作计划

1. 创建本执行计划并记录基线指标（3,734 LOC；40 项测试 ~68–70s；`preflight/plan/apply` 子进程 11/18/31）。
2. 重构 `skills/submit-pr/scripts/submit_pr.py`：批量配置读取、单次 remote 枚举、消除同调用内冗余 Git 读取、提取公共辅助并精简样板代码。
3. 精简 `skills/submit-pr/references/workflow.md` 重复陈述，保留全部契约、锚点与字段说明。
4. 重构 `skills/submit-pr/tests/test_submit_pr.py`：共享 `setUpClass` 种子仓 + POSIX `/bin/sh` `fake-ssh` + 进程内逻辑/工作流测试 + 精锐真实子进程端到端用例。
5. 运行验证与前后对比基准测试，执行只读 `review`，归档计划并同 history 一并本地提交。

## 风险与决策

- 保留 `git remote get-url` 解析（`insteadOf`/`pushInsteadOf`）与写前 `unique_push_url` 复查，不改为裸读 `git config`。
- `read_branch_config` 使用精确 POSIX ERE 匹配当前分支键与 `remote.pushdefault`，按字节流分割 `\0` 并按键覆盖后再用 `locale.getpreferredencoding(False)` 解码最终值，避免无关非 UTF-8 分支、同键旧值非 UTF-8 覆盖或无等号置空行为差异。
- 保留 `preflight_branch_safety` 与 `build_plan` 的拓扑后及 `fetch_base` 后 `current_branch` 防漂移复检；保留串行 `github_repository_info` 以确保首个失败立即返回。
- 保留 `branch.<name>.pushRemote` 与 `remote.pushDefault` 同在时的原行为以及显式 `--repo <fork>` 既有限制不动。

## 进度

- [x] 创建活动计划并冻结基线。
- [x] 重构 `submit_pr.py`。
- [x] 精简 `workflow.md`。
- [x] 重构 `test_submit_pr.py`。
- [x] 验证、基准对比、只读审查、归档并本地提交。

## 验证

- 体积对比：`skills/submit-pr/` 总行数由 **3,734 → 2,669 行（净减 1,065 行，-28.5%）**；其中 `submit_pr.py` 1,822 → 1,485 行，`workflow.md` 297 → 123 行，`test_submit_pr.py` 1,524 → 970 行。
- 速度对比：
  - `submit-pr` 测试套件由 **68.19s（40 项串行集成）→ 24.182s（19 项合并覆盖测试，~2.8×）**；其中单次 `setUp` 由 **460.4 ms → 23.8 ms（~19×）**，8 项进程内逻辑/工作流测试与 6 项渲染测试合计 ~11.6s（渲染测试 <0.01s）。
  - `submit_pr.py` 单次子进程数：`preflight` 11 → **7 次**、`plan` 18 → **13 次**、`apply` 31 → **25 次**；`apply` CLI 端到端本地耗时由 1,069 ms 降至 721 ms（注：`preflight`/`plan` 本次亦受单次校验与 Python 启动下界制约）。
- 最终修改后通过：
  - `git diff --check`
  - `python3.12 scripts/validate-skills.py`（Validated 6 skills and repository discovery entries）
  - `python3.12 -m compileall -q scripts skills`
  - `python3.12 -m unittest discover -s skills/submit-pr/tests -p 'test_*.py' -v`（19/19 通过，24.182s）
  - `python3.12 -m unittest discover -s tests -p 'test_skill_portability.py'`（3/3 通过，4.266s）
- Codex 独立只读复核中发现的 6 项早期回归及后续 `read_branch_config` 字节/locale 解码问题已全部修复并通过最终验证。

## 完成条件

- 所有验证与只读 `review` 通过，归档计划并同 history 一并创建本地提交（不 push）。
