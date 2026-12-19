# 调整 submit-pr 正文与验证分工

- 状态：`completed`
- 创建日期：2026-12-19
- 完成日期：2026-12-19
- 关联 Issue/PR：`none`

## 执行上下文

- **Environment:** macOS 27.2.1 / Python 3.12.3 / gh 2.108.0

## 目标与范围

使维护者能在一分钟内了解改动、风险和待验证场景。仅修改 `skills/submit-pr` 与本记录，不同步消费方。

## 计划与实际变更

新建正文分开呈现 Agent 结果与人工清单，演示在关联项之前。预览提示可能冗长或缺失的内容，保留完整输入供 Agent 判断。

## 风险与决策

旧标题映射到相同节区，更新沿用远程原文和现有保护。gh 默认在末尾追加附件，会混入关联项，因此创建时在演示区使用相对路径引用暂存附件。

## 验证

仓库校验、差异检查、5 项技能测试和 1 项隔离消费测试通过。仅离线核验正文与上传引用，未实测线上附件替换与播放。

## 交付

初次交付仅本地提交。后续按授权合入 main，发布 [v0.19.0](https://github.com/tisfeng/skills/releases/tag/v0.19.0)，包含验证缺口披露规则的修订。

- 发布提交 `d5cd0a48b444a4723d1db8e39a57c18d1cbc95fe`，远程 annotated tag 解引用一致。
- 本地 16 项测试、[技能 CI](https://github.com/tisfeng/skills/actions/runs/50505742868)、[文档 CI](https://github.com/tisfeng/skills/actions/runs/50505742910) 和 [Release](https://github.com/tisfeng/skills/actions/runs/50505816587) 通过。正式版标题与标签一致，正文与[更新日志](../../../release/changelog/0.19.0.md)一致。
- 固定标签隔离安装 6 个技能，核对入口、submit-pr 脚本、模板与工作流，安装锁指向发布提交。
