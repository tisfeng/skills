<h1 align="center">Skills</h1>

<p align="center">
  <a href="./README.md">简体中文</a> ·
  <strong>English</strong>
</p>

A general-purpose collection of Agent Skills for software projects. It covers code and documentation maintenance, code review, Git commits, PR delivery, and worktree integration. Skills are installed with the [`skills`](https://github.com/vercel-labs/skills) CLI.

This repository is part of the agent development workflow for [Easydict](https://github.com/tisfeng/Easydict). Easydict uses the Skills published here for day-to-day development, code review, and Git delivery.

## Skill Catalog

| Skill | Purpose | Companion Skill |
| --- | --- | --- |
| [`code-maintenance`](skills/code-maintenance/SKILL.md) | Simplify code, improve naming, investigate performance hotspots, retire unused assets, and tidy up docs across formats while checking for outdated guidance | None |
| [`git-commit`](skills/git-commit/SKILL.md) | Draft, create (with multi-commit splitting for large changes), or report validated Angular-style local commits | None |
| [`review`](skills/review/SKILL.md) | Read-only review of local changes, commits, ranges, or modules for evidence-backed defects | None |
| [`review-pr`](skills/review-pr/SKILL.md) | Review exact GitHub PR diffs, linked issues, CI, and review threads (explicit runs prepare locally and reply/resolve fixed threads by default) | [`review`](skills/review/SKILL.md), [`git-commit`](skills/git-commit/SKILL.md) |
| [`submit-pr`](skills/submit-pr/SKILL.md) | Submit or update a GitHub PR, check related issues and open review threads after pushing updates, and follow up when authorized | [`git-commit`](skills/git-commit/SKILL.md) |
| [`worktree-rebase-merge`](skills/worktree-rebase-merge/SKILL.md) | Commit worktree changes, rebase onto the target branch, and merge locally | [`git-commit`](skills/git-commit/SKILL.md) |

> [!NOTE]
> The former `code-simplifier` skill is now part of `code-maintenance`. When upgrading, replace the old name in installation commands and project rules with `code-maintenance`.

- **Precedence and authorization**: A project's own `AGENTS.md`, build and validation configuration, and explicit user instructions take precedence over this repository's defaults; remote operations such as pushing, merging, publishing, or commenting run only with explicit user authorization.
- **Companion dependencies**: Missing companion Skills are reported for the affected step without rewriting host rules.

## Installation

Installing Skills requires Git. These commands can be repeated and always fetch the latest content from the repository's default branch.

### Project installation (default)

Install every published Skill in the current project:

```bash
npx skills add tisfeng/skills --skill '*' --agent codex --yes
```

`--skill '*'` matches only the published Skills under `skills/`. Skills are written to `.agents/skills/` and recorded in `skills-lock.json`.

### Global installation

Install every published Skill globally:

```bash
npx skills add tisfeng/skills --skill '*' --agent codex --yes --global
```

Skills are written to `~/.agents/skills/`, and the lock file is stored at `~/.agents/.skill-lock.json`.

Replace `--agent` for another supported agent, or replace `--skill '*'` with a specific skill name to install individually.

## Additional Notes

- **Routine maintenance**: `code-maintenance` defaults to a read-only check of up to 50 commits from the past 7 days. For daily checks, supply the last successfully inspected commit or let the skill fall back to the past 24 hours. You can also target files, modules, or the whole repository. Edits require an explicit request.
- Branch names follow the [shared naming policy](skills/git-commit/references/branch-naming.md) and require a complete `git-commit` installation beside the consuming Skill; `submit-pr` also reuses its commit workflow when needed and supports `--head-branch` to keep a project's branch name.
- The Python interpreter used by bundled helper scripts can be selected independently of the target project's runtime.

## License

[MIT](LICENSE)
