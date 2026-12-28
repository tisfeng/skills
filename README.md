<h1 align="center">Skills</h1>

<p align="center">
  <strong>简体中文</strong> ·
  <a href="./README.en.md">English</a>
</p>

Skills 是 [Easydict](https://github.com/tisfeng/Easydict) 项目的一部分。这组 Agent Skills 也可用于其他项目，帮助你维护代码和文档、审查改动、提交和合并代码。

## 技能目录

| Skill | 用途 | 配套 Skill |
| --- | --- | --- |
| [`code-maintenance`](skills/code-maintenance/SKILL.md) | 巡检或维护代码与文档，识别过度设计、重复实现、含糊命名、废弃资产和过期文档。默认只提建议，明确要求后才修改。 | 无 |
| [`git-commit`](skills/git-commit/SKILL.md) | 起草提交信息并在本地提交改动，支持将较大的改动拆分为多个提交。 | 无 |
| [`review`](skills/review/SKILL.md) | 只读审查本地改动、提交或指定模块，查找缺陷和回归。 | 无 |
| [`review-pr`](skills/review-pr/SKILL.md) | 审查 GitHub PR，核对关联的 Issue、CI 结果和未解决的讨论。 | [`review`](skills/review/SKILL.md)、[`git-commit`](skills/git-commit/SKILL.md) |
| [`submit-pr`](skills/submit-pr/SKILL.md) | 按需推送分支，创建或更新 GitHub PR。 | [`git-commit`](skills/git-commit/SKILL.md) |
| [`worktree-rebase-merge`](skills/worktree-rebase-merge/SKILL.md) | 提交工作树中的改动，将当前分支变基到目标分支后在本地合并。 | [`git-commit`](skills/git-commit/SKILL.md) |

明确要求 `review-pr` 审查 PR 时，它可能会切换分支。对于确认已修复或不再适用的问题，它默认会回复并将相关讨论标记为已解决。如果只想查看报告，请注明“只读审查”。

## 安装

以下示例使用 [`skills`](https://github.com/vercel-labs/skills) CLI 为 Codex 安装技能。请先确认本机可以运行 Git 和 `npx`。

### 项目安装（默认）

在项目根目录运行以下命令，将全部技能安装到 `.agents/skills/`。

```bash
npx skills add tisfeng/skills --skill '*' --agent codex --yes
```

### 全局安装

如需在多个项目中使用，可将技能安装到 `~/.agents/skills/`。

```bash
npx skills add tisfeng/skills --skill '*' --agent codex --yes --global
```

例如，只安装 `review` 时，将命令中的 `--skill '*'` 换成 `--skill review`。如果表中列出了配套技能，请一并安装。

## 许可证

[MIT](LICENSE)
