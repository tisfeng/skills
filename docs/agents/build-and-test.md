# 构建与测试

## 测试与验证原则

- 修改代码或脚本时同步更新受影响的既有测试，并在存在明确回归风险时补充最小范围的真实回归测试；禁止为凑覆盖率编写无意义 mock、空断言或仅为测试引入的生产 hook。
- 优先运行与改动直接相关的检查，再按风险扩大验证；最终审查与验证必须覆盖最终内容快照。
- 仅修改纯文档时默认只运行静态检查（用户明确要求跑测试时除外）。
- 存在未解决阻塞、失败验证或必要证据缺失时，不得声称完成或自动提交。

## 本仓库验证

- 每次变更运行：
  - `git diff --check`
  - `python3 -B scripts/validate-skills.py`（需 Python 3.10+；覆盖 frontmatter、`.agents/skills/` 链接、`README` 目录、Markdown 路径与 `#anchor`、plan/history 命名与归档目录、冲突标记、行尾空白、本机路径、AI 作者头、废弃路径引用及 Python/Shell/JSON 语法）
- 修改 Skill 脚本、依赖、资源或测试时，运行受影响的 `skills/*/tests` 与 `tests/` 单元测试（含 `tests/test_skill_portability.py` 隔离消费者回归）。

纯治理文档不进入 Skill 安装载荷；静态校验与可移植性单测不替代真实 Agent 对规则的端到端执行。
