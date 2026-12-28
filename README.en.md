<h1 align="center">Skills</h1>

<p align="center">
  <a href="./README.md">简体中文</a> ·
  <strong>English</strong>
</p>

Skills is part of the [Easydict](https://github.com/tisfeng/Easydict) project. You can also use these Agent Skills in other projects to maintain code and documentation, review changes, and manage Git workflows.

## Skill Catalog

| Skill | Purpose | Companion Skill |
| --- | --- | --- |
| [`code-maintenance`](skills/code-maintenance/SKILL.md) | Inspect or maintain code and docs for over-engineering, redundant code, unclear names, unused assets, and outdated docs. Suggest changes by default and edit only on request. | None |
| [`git-commit`](skills/git-commit/SKILL.md) | Draft commit messages, create local commits, and split large changes into smaller commits. | None |
| [`review`](skills/review/SKILL.md) | Review local changes, commits, or modules for bugs and regressions without modifying files. | None |
| [`review-pr`](skills/review-pr/SKILL.md) | Review GitHub pull requests, related issues, CI results, and open discussions. | [`review`](skills/review/SKILL.md), [`git-commit`](skills/git-commit/SKILL.md) |
| [`submit-pr`](skills/submit-pr/SKILL.md) | Push the branch as needed and create or update a GitHub pull request. | [`git-commit`](skills/git-commit/SKILL.md) |
| [`worktree-rebase-merge`](skills/worktree-rebase-merge/SKILL.md) | Commit worktree changes, rebase onto the target branch, and merge locally. | [`git-commit`](skills/git-commit/SKILL.md) |

When you explicitly ask `review-pr` to review a pull request, it may switch branches. By default, it replies to a thread and marks it as resolved once it confirms the issue has been fixed or no longer applies. For a report only, ask for a **read-only review**.

## Installation

The examples below use the [`skills`](https://github.com/vercel-labs/skills) CLI with Codex. Make sure Git and `npx` are available.

### Project installation (default)

Run this command from the project root to install all skills in `.agents/skills/`.

```bash
npx skills add tisfeng/skills --skill '*' --agent codex --yes
```

### Global installation

To use the skills across projects, install them in `~/.agents/skills/`.

```bash
npx skills add tisfeng/skills --skill '*' --agent codex --yes --global
```

To install only `review`, replace `--skill '*'` with `--skill review`. Include any companion skills listed in the table.

## License

[MIT](LICENSE)
