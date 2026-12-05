# 支持 PR 验证截图与录屏

- 日期：2026-12-05
- 状态：completed
- 关联计划：[支持 PR 验证截图与录屏](../../exec-plans/completed/2026-12/2026-12-05-submit-pr-verification-media.md)

## 执行上下文

- **Agent Name:** `Codex`
- **Model:** `GPT-6`
- **Environment:** `macOS 27.2.1 / Xcode 27.2 (27B52)`

## 目标

让 `submit-pr` 依据验收场景选择截图、短录屏或两者，并支持上传、回读和补传。

## 实际变更

- 静态状态用截图，连续过程优先用短录屏。有必要时用关键帧补充数值或终态，优先复用本次验证
  已有且通过脱敏检查的材料。
- 增加 `--video`、`--video-file` 和 `--media-incomplete`，保留截图调用和旧回执。GitHub
  视频附件以单独段落触发播放器，其他 HTTPS 视频作为带说明的链接。
- 回执按类型列出已上传和缺失附件。补传继续核对同一个仓库、PR、head SHA、原有正文及 Issue 策略。

## 验证

- `submit-pr` 38 项测试、跨项目安装 3 项测试、Skill 校验、Python 编译和 diff 检查通过。
- 本地集成测试使用模拟 GitHub CLI，覆盖附件参数、播放器正文格式、补传回读与并发修改拒绝。
  线上上传和浏览器实播未执行。
- `review` 审查未发现待修复问题。

## 交付

本地提交技能源码、模板、工作流、相关测试和任务记录。Easydict PR #1434 仅用于核对验收场景。
