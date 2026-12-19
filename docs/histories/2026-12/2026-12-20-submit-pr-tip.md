# 区分 PR 元数据和目标分支实时提交

- 状态：`completed`
- 创建日期：2026-12-20
- 完成日期：2026-12-20
- 关联 Issue/PR：[Easydict #1466](https://github.com/tisfeng/Easydict/pull/1466)

## 执行上下文

- **Environment:** `macOS 27.2.1 / Python 3.12.3 / Git 2.54.0`

## 目标与范围

- 目标结果：修复 v0.19.1 在 apply 误判目标分支漂移。
- 允许修改路径：`skills/submit-pr/`、发布日志与本记录。
- 用户限制 / 非目标：不操作示例 PR，不自动合并或改写历史。

## 计划与实际变更

按精确远程分支引用核对实时提交，复验后发布补丁。

## 风险与决策

原案例中 PR 的 `baseRefOid` 为 `4513b04`，而 GraphQL 的 `baseRef.target.oid`、REST 分支接口和 Git 远端引用均为 `ddcf844`。前者只作元数据，不能用于锁定分支或推导共同祖先。

## 验证

在原案例只读执行更新计划的远程检查与核验函数，实时分支与缓存一致，未写入 Easydict。临时 bare 仓库完整执行快进、正文编辑、回读及真实漂移拒绝，GitHub 写入使用本地样本。独立审查发现轮询测试可能提前消耗旧响应，已修正并复审。

[首次 CI](https://github.com/tisfeng/skills/actions/runs/50524654079) 未复现预期的旧缓存，改为显式设置临时跟踪引用后，静态检查、编译、本地 16 项测试与[主分支 CI](https://github.com/tisfeng/skills/actions/runs/50524810148) 均通过。

## 交付

[发布流程](https://github.com/tisfeng/skills/actions/runs/50524864558) 通过。[v0.19.2](https://github.com/tisfeng/skills/releases/tag/v0.19.2) 标签对象 `3bf5fa4884f2d23e89ca1ed6ef270eeeabdf666f` 解引用至 `240145b185b52a3b8b5c1ff948aaef841fac0744`，旧标签未移动。标题、[发布正文](../../../release/changelog/0.19.2.md) 与固定标签隔离安装的 6 个技能均核验通过。
