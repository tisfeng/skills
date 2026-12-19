# 目标分支领先时更新开放 PR

- 状态：`completed`
- 创建日期：2026-12-20
- 完成日期：2026-12-20
- 关联 Issue/PR：[Easydict #1466](https://github.com/tisfeng/Easydict/pull/1466)

## 执行上下文

- **Environment:** `macOS 27.2.1 / Python 3.12.3 / Git 2.54.0`

## 目标与范围

- 目标结果：允许已有 PR 快进或仅改描述。
- 允许修改路径：`skills/submit-pr/`、发布日志与本记录。
- 用户限制 / 非目标：不操作示例 PR，不自动合并或改写历史。

## 计划与实际变更

分离新建与更新的范围校验。旧远程 head 用于增量与快进检查，合并冲突仅作为集成状态报告。

## 风险与决策

目标分支领先时，按唯一共同祖先计算文件差异，保留最新 base 作为并发锁。Agent 重新核对后才能重试。

## 验证

静态检查、编译、16 项测试和独立审查通过。临时仓库验证无共同祖先和多个最佳共同祖先均拒绝。离线回归覆盖冲突、预览和推送后 base 漂移、仅补正文、媒体保护与远程分叉。GitHub PR 响应使用本地样本，未在真实 PR 上写入。

## 交付

已发布 [v0.19.1](https://github.com/tisfeng/skills/releases/tag/v0.19.1)。[主分支 CI](https://github.com/tisfeng/skills/actions/runs/50523972696) 和 [发布流程](https://github.com/tisfeng/skills/actions/runs/50524040317) 通过。

- 远程 annotated tag `52e19f99542c61bfad26486418e8b19a0fb64764` 解引用至发布提交 `ab5faeefe344a2b91d342cca6e55c4d8ae71bf0c`。
- 正式版标题与标签一致，正文与[发布日志](../../../release/changelog/0.19.1.md)一致。
- 固定标签隔离安装 6 个技能，锁定提交及 Markdown、Python 文件与标签核对通过。安装器提示 submit-pr 和 review-pr 各有 Snyk 中风险警告，未核实归因。
