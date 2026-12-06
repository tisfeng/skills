# 完善 review 与 review-pr 批判性吸收与分诊规则

- 日期：2026-12-06
- 状态：completed
- 关联计划：none

## 执行上下文

- **Agent Name:** `Antigravity`
- **Model:** `Gemini 4 Neon (High)`
- **Environment:** `macOS 27.2.1 / Xcode 27.2 (27B52)`

## 目标

完善 `review` 与 `review-pr` 技能中关于审查意见批判性吸收、约束基线遵守、修复复杂度权衡以及错误前提评论口径的规范，避免主 Agent 盲从审查建议并保持 PR 线程关闭守卫不变。

## 实际变更

- 更新 `skills/review/SKILL.md`：
  - 在交接处明确主 Agent 在已有修复授权内，应先批判性核实每条 finding 的前提、当前快照证据与实际影响，再独立选择修法与处理时机；修法代价高可换更小方案或延后，但不抹掉已证实缺陷的严重度。
  - 在“确定审查快照”明确调用方或文档已确立的约束基线（硬约束、非目标与显式假设）作为审查前提遵守，除非代码或依赖契约提供直接反证。
  - 在 `Suggested Fix` 要求覆盖已证实场景的最小具体修复；若显著增加复杂度、扩大范围或改变既有契约，需说明所降低的实际风险、是否存在更小替代方案或延后空间。
- 更新 `skills/review-pr/references/reporting.md`（保持 `skills/review-pr/references/thread-resolution.md` 的线程关闭守卫不变）：
  - 在“旧评论与线程处理记录”与评论自然语言判断中补充“不成立”，用于当前证据足以直接否定评论前提或推论的情况，不计入代码问题数，线程仍按线程维护协议保持开放。
  - 在 Finding 契约的最小具体修复条目补充：若修法代价显著或建议延后，说明推荐动作、主要取舍与剩余风险。

## 验证

- `git diff --check` 通过。
- `python3.12 scripts/validate-skills.py` 通过（Validated 6 skills and repository discovery entries）。
- `python3.12 -m unittest discover -s skills/review/tests` 通过（7 tests OK）。
- `python3.12 -m unittest discover -s skills/review-pr/tests` 通过（79 tests OK）。

## 交付

本地提交 `skills/review/SKILL.md`、`skills/review-pr/references/reporting.md` 与本变更记录，未执行 `git push` 或版本发布。
