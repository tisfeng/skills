---
name: submit-issue
description: 规划、查重、创建或复用 GitHub Issue（支持 bug、feature、dev 固定模板）。创建或复用 PR 使用 submit-pr；仅本地提交使用 git-commit。
---

# 提交 GitHub Issue

根据真实问题描述、功能需求或开发任务，规划、查重并创建或幂等复用 GitHub Issue。
`<submit-issue-skill-dir>` 指实际加载的本 Skill 目录。
Issue 正文只使用 Skill 自带的固定双语模板（[Bug 模板](assets/bug_report_template.md)、
[Feature 模板](assets/feature_request_template.md)、[Dev 模板](assets/dev_issue_template.md)）；
不发现、读取或合并目标仓库的 `.github/ISSUE_TEMPLATE/`。

## 模式与授权

- `plan`：只读解析目标仓库与可用标签、搜索潜在重复 Issue、校验并渲染完整预览；
  不创建或修改任何本地或远程状态。
- 默认：在明确的 Issue 交付授权下，先查重并完成 `plan` 预览，再创建或幂等复用目标 Issue，
  并执行写后读回验证。

用户未指定时使用默认模式。用户的只读、确认、暂缓和范围限制持续有效。

本 Skill 不要求工作树干净，也不依赖 `git-commit`；在非 Git 目录中显式传入 `--repo owner/repo`
即可运行。

## 主流程

1. 读取 [工作流契约](references/workflow.md)，确定目标仓库、Issue 类型（`bug` / `feature` / `dev`）、
   标题风格、正文语言、标签策略、脱敏与查重规则。
2. 明确唯一的问题或任务范围（一个 Issue 只描述一个问题或需求）。从对话、代码库或复现过程整理
   真实信息，禁止编造重现步骤、环境信息或运行日志；缺少必填项时先向用户补问。
   涉及截图、录屏或日志压缩包时，读取 [附件交付与补传恢复](references/attachments.md)。
3. 运行 helper `preflight`，校验目标 GitHub 仓库已开启 Issues 且未归档，并检查可选或默认标签
   是否存在于目标仓库。
4. 运行 helper `plan` 生成预览并执行只读查重（`potential_duplicates`）。向用户展示标题、标签、
   语言来源、完整正文与潜在重复 Issue 列表；发现高度相似或重复 Issue 时先提示确认，
   用户要求确认或暂缓时停止在预览阶段。
5. 获准提交后，使用相同内容运行 helper `apply`，并传入预览回执中的 `--expected-plan-sha256`
   绑定待提交计划。helper 重新核验状态、检查同标题开放 Issue 幂等复用、执行创建并读回验证
   Issue 状态、标题、标签与正文。
6. 涉及创建后待补传的截图或录屏时，按 [附件交付与补传恢复](references/attachments.md) 完成补传与
   `plan --apply-receipt … --verify-issue …` 复验。最后报告 Issue URL、编号、仓库、类型、
   标签、`issue_action` 和附件结果。

## 安全、完成与停止

- 只支持 GitHub 仓库（`github.com`）；多仓库拓扑歧义、仓库已归档或未开启 Issues 时停止。
- 不读取、合并或覆盖目标仓库的 `.github/ISSUE_TEMPLATE/`，不向目标仓库写入临时文件。
- 正文与日志必须脱敏：移除密钥、Token、Cookie、密码及本机用户名绝对路径。
- 显式传入不存在的标签时停止，不自动创建仓库标签；默认不设置 `assignee`、`milestone`、
  `project`、`parent` 或 `blocked-by`，除非用户或宿主规则明确要求。
- 发现多个同标题开放 Issue、同标题但内容/标签与冻结计划不一致、或写后验证失败时，保留已完成
  动作并停止；不覆盖现有 Issue，也不创建第二个重复 Issue。
- `apply` 成功且 `issue_verification.status == "passed"` 后才能报告 Issue 已验证；补传附件后
  以 `plan --apply-receipt … --verify-issue …` 的最终读回结果为准。
