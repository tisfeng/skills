# AGENTS.md

`skills` 发布可复用的 Agent Skills。`AGENTS.md` 是唯一任务入口；专题规则只在对应文档维护。

## 任务模式

### 计划模式

用户要求方案、分析、解释、研究或评估时，只读取并报告，不修改文件、Git 或外部服务。

### 执行模式

用户要求修改、修复、更新、实现或执行时，按以下顺序推进：

1. **执行前**：按任务路由只读当前任务所需规则；涉及需分步追踪的跨会话/跨模块任务、重大架构或契约决策、复杂排障，或用户明确要求留档时，按 [`docs/histories/README.md`](docs/histories/README.md) 维护记录（进行中任务写入 `docs/histories/active/`）。
2. **实现与验证**：完成范围内修改并运行风险匹配的验证；失败时修复后重新验证。
3. **Review**：修改脚本、校验器、CI 或 Skill 核心安全边界后，使用 [`review`](.agents/skills/review/SKILL.md) 审查并在修复有效 finding 后复验复审；纯文案、排版或简单低风险改动除外。
4. **交付**：满足 [`docs/histories/README.md`](docs/histories/README.md) 条件时完成并归档至 `docs/histories/YYYY-MM/`；常规改动由结构化 Git commit message 承载。必要验证和适用 Review 通过后自动创建本地提交（用户明确要求不提交或无差异时除外）。

### 通用规则

- 发现用户指令有明显错误或决策冲突时明确指出原因；无法确认修改授权时保持只读。push、创建 PR、发布及其他外部写入仅在用户明确要求时执行。
- 用户的禁止、范围与顺序要求优先。
- 回复使用用户当前请求的语言；已有文档保持原语言，新建治理文档默认简体中文（[`README.en.md`](README.en.md) 保持英文）；代码标识、API 名称、命令、路径、品牌名称与固定输出契约保留原文。
- 现行文档保持单一职责，跨职责使用相对链接而不复制条款；历史记录与设计文档仅在被当前任务明确采用时构成约束。

## 任务路由

- 验证与测试：[`build-and-test.md`](docs/agents/build-and-test.md)
- 历史记录：[`histories/README.md`](docs/histories/README.md)
- Skill 源码资产与边界：[`skills.md`](docs/agents/skills.md)
- 代码质量、依赖、CLI 与文档规范：[`coding-guidelines.md`](docs/agents/coding-guidelines.md)
- 版本发布流程：[`release/README.md`](release/README.md)
