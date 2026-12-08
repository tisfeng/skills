# 变更历史

本目录保存重要任务的变更记录：

- `YYYY-MM/`：按完成月份归档的历史记录。
- `template.md`：记录模板。

## 触发条件与归档

- 满足以下任一条件且最终产生仓库差异时，在 `YYYY-MM/` 基于 [`template.md`](template.md) 记录结果（保留必填字段与章节顺序）：
  - 创建了执行计划（`docs/exec-plans/`）；
  - 涉及跨模块架构或工程配置决策；
  - 复杂排障或用户明确要求记录 history。
- 常规改动（单模块局部修复、文案/格式微调等）无需创建 history，直接由结构化 Git commit message 承载；显式提交既有 staged 内容不反向要求补写 history。

## 命名与 slug

- 记录与计划共用 `YYYY-MM-DD-<slug>.md` 文件名（小写 kebab-case；完整标准标识可保留点号如 `release-0.1.1`、`upgrade-skills-v0.3.8`），同一任务共享 slug 并跨轮复用。
- 文件名合法性与归档月份目录由 [`scripts/validate-skills.py`](../../scripts/validate-skills.py) 强制校验。

## 内容与交付

- history 记录已落地结果与关键决策，不复制完整对话；存在 plan 时链接归档后的 plan。
- 计划触发条件与归档规范见 [`../exec-plans/README.md`](../exec-plans/README.md)。
