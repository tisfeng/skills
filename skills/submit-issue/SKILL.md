---
name: submit-issue
description: 规划、查重、创建或复用 GitHub Issue（支持 bug、feature、dev 固定模板）。创建或复用 PR 使用 submit-pr；仅本地提交使用 git-commit。
---

# 提交 GitHub Issue

规划、查重并创建或幂等复用 GitHub Issue。`<submit-issue-skill-dir>` 指实际加载的本 Skill 目录。正文只使用 Skill 自带固定双语模板（[Bug](assets/bug_report_template.md)、[Feature](assets/feature_request_template.md)、[Dev](assets/dev_issue_template.md)），不发现、读取或合并目标仓库 `.github/ISSUE_TEMPLATE/`。

## 模式与授权

- `plan`：只读解析目标仓库与标签、搜索潜在重复 Issue、校验并渲染预览，不改动任何本地或远程状态。
- 默认：在明确 Issue 交付授权下完成查重与 `plan` 预览，再执行 `apply` 创建或复用 Issue 并完成写后读回验证。

用户未指定时使用默认模式；只读、确认、暂缓和范围限制持续有效。本 Skill 不要求工作树干净，不依赖 `git-commit`；非 Git 目录显式传入 `--repo owner/repo` 即可运行。

## 主流程

1. 读取 [工作流契约](references/workflow.md)，确定目标仓库、类型（`bug`/`feature`/`dev`）、标题、正文语言、标签、脱敏与查重规则；涉及截图、录屏或日志压缩包时读取 [附件交付与补传恢复](references/attachments.md)。
2. 明确唯一问题/任务范围（单 Issue 单主题），仅整理对话、代码库或复现中的真实信息（禁止编造步骤、环境或日志；缺必填项先向用户补问）。
3. 运行 `preflight`，校验目标仓库未归档、已开启 Issues 及所选/默认标签存在。
4. 运行 `plan` 生成预览与只读查重（`potential_duplicates`），向用户展示标题、标签、语言来源、完整正文与重复候选；发现高度相似或重复 Issue 时先提示确认，用户要求确认或暂缓时停在预览阶段。
5. 获准后以相同参数和预览回执中的 `--expected-plan-sha256` 运行 `apply`，核验同标题开放 Issue 幂等复用、执行创建并读回验证。
6. 需创建后补传附件时按 [附件交付与补传恢复](references/attachments.md) 补传并用 `plan --apply-receipt … --verify-issue …` 复验。最终报告 Issue URL、编号、仓库、类型、标签、`issue_action` 与附件结果。

## 安全、完成与停止

- 只支持 `github.com` 仓库；拓扑歧义、仓库归档或 Issues 关闭时停止，不向目标仓库写入临时文件。
- 正文与日志须脱敏：移除密钥、Token、Cookie、Authorization 头、密码与含本机用户名的绝对路径（改写为 `~/...`）。
- 传入不存在标签时停止（不自动创建标签）；除非用户或宿主规则明确要求，不设置 `assignee`、`milestone`、`project`、`parent` 或 `blocked-by`。
- 遇多个同标题开放 Issue、同标题但内容/标签与冻结计划不一致或写后验证失败时，保留已完成动作并停止，不覆盖现有 Issue 或创建重复 Issue。
- 仅在 `apply` 成功且 `issue_verification.status == "passed"` 后（补传后以 `plan --apply-receipt … --verify-issue …` 为准）才可报告 Issue 已验证。
