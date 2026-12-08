---
name: submit-issue
description: 规划、查重、创建或复用 GitHub Issue（支持 bug、feature、dev 固定模板）。创建或复用 PR 使用 submit-pr；仅本地提交使用 git-commit。
---

# 提交 GitHub Issue

规划、查重并创建或幂等复用 GitHub Issue。`<submit-issue-skill-dir>` 指实际加载的本 Skill 目录。正文只使用自带固定双语模板（[Bug](assets/bug_report_template.md)、[Feature](assets/feature_request_template.md)、[Dev](assets/dev_issue_template.md)），不读取或合并目标仓库 `.github/ISSUE_TEMPLATE/`。

## 模式与独立性

- **`plan`**：只读解析目标仓库与标签、搜索潜在重复 Issue 并生成预览。
- **默认**：先完成 `plan` 预览与查重，获准后执行 `apply` 并读回验证。

用户未指定时使用默认模式；只读、确认、暂缓与范围限制优先。本 Skill 不要求工作树干净，不依赖 `git-commit`；非 Git 目录显式传入 `--repo owner/repo` 即可运行。

## 主流程

1. 读取[工作流契约](references/workflow.md)确定仓库、类型（`bug`/`feature`/`dev`）、字段、语言、标签与脱敏要求；涉及截图、录屏或日志压缩包时读取[附件交付与补传恢复](references/attachments.md)。
2. 确认单 Issue 单主题，仅使用对话、源码或复现中的真实信息（禁止编造步骤、环境或日志，缺必填项先补问用户）。
3. 运行 `plan` 生成预览与重复候选（`potential_duplicates`），向用户展示标题、标签、语言来源、完整正文与疑似重复项；发现高度相似 Issue 时先提示确认，用户要求确认或暂缓时停止。
4. 运行 `apply`（如有本地媒体则加 `--screenshot-file`），执行创建或同标题幂等复用并读回验证。
5. 若需建后补传附件，按[附件交付与补传恢复](references/attachments.md)更新正文。最终报告 Issue URL、编号、仓库、类型、标签、`issue_action` 与附件结果。

## 安全红线

- 只支持 `github.com` 仓库；拓扑歧义、仓库归档或 Issues 关闭时停止，不向目标仓库写入临时文件。
- 传入未知标签时停止（不自动建标签）；未获要求时不设 `assignee`、`milestone`、`project`、`parent` 或 `blocked-by`。
- 遇多条同标题开放 Issue、同标题但内容/标签不一致或写后验证失败时停止，不覆盖现有 Issue 或重复新建。
- 仅在 `apply` 成功且 `issue_verification.status == "passed"` 后可报告 Issue 已验证。
