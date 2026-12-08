# 执行计划

本目录保存在执行模式下需要结构化拆解与追踪的计划：

- `active/`：进行中的计划。
- `completed/YYYY-MM/`：按计划文件名月份归档的已完成计划。
- `templates.md`：计划模板。

## 触发条件与归档

- 涉及多步骤协调、跨模块改动或高风险任务时，在 `active/` 基于 [`templates.md`](templates.md) 创建计划（保留必填字段与章节顺序），完成后按文件名月份移入 `completed/YYYY-MM/`。
- 仅方案分析、解释或评估时只在回复中输出，不创建 active plan。

## 内容与命名

- 计划记录目标、范围、步骤、风险与决策、进度与验证；命名与共享 slug 规则见 [`../histories/README.md`](../histories/README.md#命名与-slug)。
