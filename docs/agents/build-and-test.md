# 构建与测试

## 测试与验证原则

- 只有用户在当前任务中明确要求添加或扩写测试代码（含测试文件、用例、断言、fixture、mock 或仅服务于测试的生产 hook）时，才允许修改测试；修复缺陷、新增功能或判断存在回归风险不自动构成授权。未获授权时可运行分析现有测试并提出建议；获授权后优先最小范围扩展既有用例，不为简单实现增加生产抽象、mock 或 hook。
- 先运行与改动直接相关的检查，仅在新变更、失败或未解决风险出现时扩大验证；最终审查和验证必须覆盖最终内容快照。相同快照、命令与环境的有效结果可复用，纯治理 Markdown 或文档重组默认只运行静态检查（用户明确要求测试时除外）。
- 存在未解决阻塞、失败验证或必要证据缺失时，不得声称完成或自动提交。

## 本仓库验证

[`scripts/validate-skills.py`](../../scripts/validate-skills.py) 统一执行机械预检：Skill frontmatter、`.agents/skills/` 发现链接、`README` 技能目录、现行 Markdown 相对路径与 `#anchor`、plan/history 命名与归档月份目录、冲突标记、行尾空白、本机绝对路径、AI 作者文件头、废弃路径引用及 Python/Shell/JSON 语法。

- 每次变更运行 `git diff --check` 与 `python3.12 scripts/validate-skills.py`。
- 修改 Skill、脚本、依赖、资源或测试时，运行受影响的 `skills/*/tests` 与 `tests/test_validate_skills.py`、`tests/test_skill_portability.py`（隔离消费者回归）。

静态检查和可移植性单测只能证明仓库快照与隔离 helper 一致，不能替代实际 Agent 对项目规则的理解与运行时加载验证；纯治理 Markdown 不进入运行时或 Skill 安装载荷。
