# AGENTS.md

`skills` 发布可复用的 Agent Skills。`AGENTS.md` 是 Agent 的唯一任务入口，专题规则只在对应文档维护。

## 任务模式

### 计划模式

用户要求方案、分析、解释、研究或评估时，只读取和检查现状并给出答复，不修改文件、Git 或外部服务。

### 执行模式

用户要求修改、修复、更新、实现或执行时，按以下顺序完成任务。

1. **执行前** 只读任务路由中适用的专题规则。涉及重大决策、复杂排障、跨模块大改动、需分步追踪或用户要求留档时，按[任务历史](docs/histories/README.md)判断是否需要记录及何时建档。
2. **实现与验证** 完成范围内修改，按[本仓库验证](docs/agents/build-and-test.md#本仓库验证)执行必跑检查和适用的附加验证。失败时修复并复验。
3. **Review** 脚本、校验器、CI、Skill 核心安全边界及其他复杂、跨模块或高风险变更，验证通过后使用 [`review`](.agents/skills/review/SKILL.md) 审查。纯文案、排版和简单低风险改动除外。修复已核实的问题后重新验证和审查。
4. **交付** 按需完成并归档任务记录。必要验证和适用的 Review 通过后，使用 [`git-commit`](.agents/skills/git-commit/SKILL.md) 自动创建本地提交，用户明确要求不提交或无差异时除外。

### 通用规则

- 发现用户指令有明显错误或决策冲突时说明原因。无法确认修改授权时保持只读。
- 用户的禁止、范围和顺序要求优先。`push`、创建 Pull Request、发布及其他外部写入仅在用户明确要求时执行。
- 回复使用用户当前请求的语言。已有文档保持原语言，新建治理文档默认简体中文。代码标识、API 名称、命令、路径、品牌名称和固定输出契约保留原文。
- 文档使用仓库相对路径，跨主题引用规则时使用链接，不复制条款或提交本机绝对路径。
- 历史记录与设计文档仅在被当前任务明确采用时构成约束。

## 任务路由

- 验证、测试与交付检查：[构建与测试](docs/agents/build-and-test.md)
- 代码质量、依赖、CLI 与文档规范：[编码规范](docs/agents/coding-guidelines.md)
- 公开 Skill 源码、发现与消费方边界：[Skill 源码与发现](docs/agents/skills.md)
- 重要任务记录与归档：[任务历史](docs/histories/README.md)
- 长期设计决策：[设计文档](docs/design-docs/README.md)
- Git 分支命名：[统一分支命名](.agents/skills/git-commit/references/branch-naming.md)
- 版本预检、发布与恢复：[发布流程](release/README.md)
