# 移除双语 README 配套技能列的括号补充

- 日期：2026-12-01
- 状态：completed
- 关联计划：none

## 执行上下文

- **Agent Name:** `Antigravity`
- **Model:** `Gemini 4 Neon (Medium)`
- **Environment:** `macOS 27.2.1 / Xcode 27.2 (27B52)`

## 目标

移除 `README.md` 与 `README.en.md` 技能目录配套列中的括号简写，使表格更简洁直观。

## 实际变更

- 移除 `README.md` 与 `README.en.md` 中 `review-pr` 与 `submit-pr` 配套技能列的括号补充，仅保留技能链接。

## 验证

- `git diff --check` 与 `python3.12 scripts/validate-skills.py` 通过。

## 交付

文档改动与本任务记录随本地提交交付，未执行 push。
