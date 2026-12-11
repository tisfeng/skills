"""Consumer-installation regression tests for published Skills."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PUBLIC_SKILL_NAMES = sorted(entry.parent.name for entry in (REPOSITORY_ROOT / "skills").glob("*/SKILL.md"))

# POSIX sh fake gh avoids spawning CPython on every gh subprocess call.
FAKE_GH_SH = r'''#!/bin/sh
case "$1 $2" in
  "api graphql")
    head="${FAKE_GH_HEAD:-head-1}"
    printf '{"data":{"repository":{"pullRequest":{"id":"PR_1","number":42,"url":"https://github.com/owner/repo/pull/42","title":"Portable snapshot","body":"","state":"OPEN","isDraft":false,"mergeable":"MERGEABLE","mergeStateStatus":"CLEAN","updatedAt":"2026-12-07T00:00:00Z","author":{"login":"owner"},"baseRefName":"main","baseRefOid":"base-1","headRefName":"portable","headRefOid":"%s","isCrossRepository":false,"headRepository":{"name":"repo","nameWithOwner":"owner/repo"},"headRepositoryOwner":{"login":"owner"},"files":{"nodes":[],"pageInfo":{"hasNextPage":false,"endCursor":null}},"commits":{"nodes":[]},"closingIssuesReferences":{"nodes":[],"pageInfo":{"hasNextPage":false,"endCursor":null}},"comments":{"nodes":[],"pageInfo":{"hasNextPage":false,"endCursor":null}},"reviews":{"nodes":[],"pageInfo":{"hasNextPage":false,"endCursor":null}},"reviewThreads":{"nodes":[],"pageInfo":{"hasNextPage":false,"endCursor":null}},"headRollup":{"nodes":[{"commit":{"oid":"%s","statusCheckRollup":{"contexts":{"nodes":[]}}}}]}}}}}' "$head" "$head"
    ;;
  "repo view")
    printf '%s\n' '{"nameWithOwner":"acme/project","defaultBranchRef":{"name":"main"},"isFork":false,"parent":null,"viewerPermission":"WRITE"}'
    ;;
  "pr list")
    if [ "${FAKE_GH_OPEN_PR:-0}" = "1" ]; then
      printf '[{"number":9,"url":"https://github.com/acme/project/pull/9","title":"feat(cli): run copied helpers","body":"STALE_LIST_PLACEHOLDER","baseRefName":"main","headRefName":"feat/portable-helper","headRefOid":"old-head","headRepository":{"name":"project"},"headRepositoryOwner":{"login":"acme"},"isCrossRepository":false,"isDraft":false,"state":"OPEN","closingIssuesReferences":[]}]\n'
    else
      printf '[]\n'
    fi
    ;;
  "pr view")
    json_fields=""
    prev=""
    for arg in "$@"; do
      if [ "$prev" = "--json" ]; then
        json_fields="$arg"
        break
      fi
      prev="$arg"
    done
    for req in number title url body updatedAt baseRefName baseRefOid headRefName headRefOid headRepository headRepositoryOwner isCrossRepository isDraft state closingIssuesReferences commits files; do
      case ",$json_fields," in
        *",$req,"*) ;;
        *) echo "missing $req in gh pr view --json: $json_fields" >&2; exit 2 ;;
      esac
    done
    printf '{"number":9,"url":"https://github.com/acme/project/pull/9","title":"feat(cli): run copied helpers","body":"## 背景 / Context\\n\\nCtx.\\n\\n## 变更内容 / Changes\\n\\nOld from pr view.\\n\\n## 验证 / Verification\\n\\n- Passed.\\n\\n## 截图 / Screenshots\\n\\nN/A\\n","updatedAt":"2026-12-11T00:00:00Z","baseRefName":"main","baseRefOid":"base-1","headRefName":"feat/portable-helper","headRefOid":"old-head","headRepository":{"name":"project"},"headRepositoryOwner":{"login":"acme"},"isCrossRepository":false,"isDraft":false,"state":"OPEN","closingIssuesReferences":[],"commits":[],"files":[]}\n'
    ;;
  *)
    echo "unexpected fake gh: $*" >&2
    exit 2
    ;;
esac
'''


class SkillPortabilityTests(unittest.TestCase):
    temp_dir: tempfile.TemporaryDirectory[str]
    root: Path
    skills: Path
    fake_bin: Path
    project: Path
    env: dict[str, str]

    @classmethod
    def setUpClass(cls) -> None:
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp_dir.name)
        cls.skills = cls.root / "installed-skills"
        ignored = shutil.ignore_patterns("__pycache__")
        for name in PUBLIC_SKILL_NAMES:
            shutil.copytree(REPOSITORY_ROOT / "skills" / name, cls.skills / name, ignore=ignored)

        cls.fake_bin = cls.root / "fake-bin"
        cls.fake_bin.mkdir()
        fake_gh = cls.fake_bin / "gh"
        fake_gh.write_text(FAKE_GH_SH, encoding="utf-8")
        fake_gh.chmod(0o755)

        cls.env = dict(
            os.environ,
            PATH=f"{cls.fake_bin}{os.pathsep}{os.environ['PATH']}",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_TERMINAL_PROMPT="0",
            GIT_ASKPASS=os.devnull,
            GIT_ALLOW_PROTOCOL="file",
        )
        cls.env.pop("PYTHONDONTWRITEBYTECODE", None)
        cls.env.pop("PYTHONPYCACHEPREFIX", None)

        cls.project = cls.root / "project"
        cls.project.mkdir()
        cls._git(cls.project, "init", "-b", "main")
        cls._git(cls.project, "config", "user.name", "Portable Skill Test")
        cls._git(cls.project, "config", "user.email", "portable@example.invalid")
        (cls.project / "README.md").write_text("# Portable\n", encoding="utf-8")
        (cls.project / "app.py").write_text("print('base')\n", encoding="utf-8")
        cls._git(cls.project, "add", "README.md", "app.py")
        cls._git(cls.project, "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", "commit", "-m", "chore: seed")
        base = cls._git(cls.project, "rev-parse", "HEAD").stdout.strip()
        cls._git(cls.project, "remote", "add", "origin", "https://github.com/acme/project.git")
        cls._git(cls.project, "update-ref", "refs/remotes/origin/main", base)
        cls._git(cls.project, "checkout", "-b", "feat/portable-helper")
        (cls.project / "app.py").write_text("print('portable')\n", encoding="utf-8")
        cls._git(cls.project, "add", "app.py")
        cls._git(cls.project, "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", "commit", "-m", "feat(cli): run copied helpers")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temp_dir.cleanup()

    @classmethod
    def _git(cls, project: Path, *args: str) -> subprocess.CompletedProcess[str]:
        res = subprocess.run(["git", *args], cwd=project, env=cls.env, text=True, capture_output=True, check=False)
        assert res.returncode == 0, res.stderr
        return res

    def execute(self, *args: str, env: dict[str, str] | None = None, cwd: Path | None = None, stdin_text: str | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, *args], cwd=cwd or self.root, env=env or self.env,
            input=stdin_text, text=True, capture_output=True, check=False,
        )

    def test_copied_closure_has_no_host_paths_or_escaping_links(self) -> None:
        closure = self.skills.resolve()
        source_root = str(REPOSITORY_ROOT.resolve())
        for path in self.skills.rglob("*"):
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            self.assertNotIn(source_root, text)
            if path.suffix == ".md":
                for m in re.finditer(r"(?<!!)\[[^]]*\]\(([^)]+)\)", text):
                    ref = m.group(1).split(maxsplit=1)[0].strip("<>").split("#", 1)[0]
                    if not ref or "://" in ref or ref.startswith("mailto:"):
                        continue
                    dest = (path.parent / ref).resolve()
                    self.assertTrue(dest.is_relative_to(closure), f"{path}: {ref} escapes closure")
                    self.assertTrue(dest.exists(), f"{path}: missing target {ref}")

    def test_missing_naming_dependency_fails_without_mutating_consumer(self) -> None:
        standalone = self.root / "standalone-submit-pr" / "submit-pr"
        shutil.copytree(REPOSITORY_ROOT / "skills" / "submit-pr", standalone, ignore=shutil.ignore_patterns("__pycache__"))
        refs_before = self._git(self.project, "show-ref").stdout
        index_before = (self.project / ".git/index").read_bytes()
        res = self.execute(
            str(standalone / "scripts" / "submit_pr.py"), "plan", "--repo-root", str(self.project),
            "--title", "feat(cli): validate deps", "--context", "c", "--changes", "x", "--verification", "v",
            cwd=self.project,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("Missing git-commit naming dependency", res.stderr)
        self.assertEqual(self._git(self.project, "show-ref").stdout, refs_before)
        self.assertEqual((self.project / ".git/index").read_bytes(), index_before)

    def test_copied_review_api_collect_and_refresh_without_host_rules(self) -> None:
        api = str(self.skills / "review-pr" / "scripts" / "pr_review_api.py")
        c = self.execute(api, "collect", "--repo", "owner/repo", "--pr", "42")
        self.assertEqual(c.returncode, 0, c.stderr)
        snap = json.loads(c.stdout)
        self.assertEqual(snap["mode"], "collect")

        drifted = self.execute(
            api, "refresh", "--repo", "owner/repo", "--pr", "42", "--expected-head", snap["headRefOid"],
            env={**self.env, "FAKE_GH_HEAD": "head-2"},
        )
        self.assertEqual(drifted.returncode, 0, drifted.stderr)
        self.assertIn("head", json.loads(drifted.stdout)["changed_fields"])

    def test_copied_git_helpers_are_readonly_and_write_no_pycache(self) -> None:
        git_commit_before = {p.relative_to(self.skills / "git-commit"): p.read_bytes() for p in (self.skills / "git-commit").rglob("*") if p.is_file()}
        refs_before = self._git(self.project, "show-ref").stdout
        index_before = (self.project / ".git/index").read_bytes()
        status_before = self._git(self.project, "status", "--porcelain=v1").stdout

        msg = "feat(cli): validate copied helper\n\ncontext: Context.\n\nchange: Change.\n\nimpact: Impact.\n"
        val = self.execute(str(self.skills / "git-commit" / "scripts" / "validate-commit-message.py"), "--file", "-", "--mode", "english", stdin_text=msg)
        self.assertEqual(val.returncode, 0, val.stderr)

        facts = self.execute(str(self.skills / "worktree-rebase-merge" / "scripts" / "collect-integration-facts.py"), "--source", str(self.project), "--target", "main", cwd=self.project)
        self.assertEqual(facts.returncode, 0, facts.stderr)
        self.assertEqual(json.loads(facts.stdout)["target"]["name"], "main")

        plan = self.execute(
            str(self.skills / "submit-pr" / "scripts" / "submit_pr.py"), "plan",
            "--repo-root", str(self.project), "--title", "feat(cli): run copied helpers",
            "--context", "Context.", "--changes", "Changes.", "--verification", "- Passed.", cwd=self.project,
        )
        self.assertEqual(plan.returncode, 0, plan.stderr)
        self.assertEqual(json.loads(plan.stdout)["mode"], "plan")

        open_env = {**self.env, "FAKE_GH_OPEN_PR": "1"}
        insp = self.execute(
            str(self.skills / "submit-pr" / "scripts" / "submit_pr.py"), "inspect",
            "--repo-root", str(self.project), env=open_env, cwd=self.project,
        )
        self.assertEqual(insp.returncode, 0, insp.stderr)
        insp_data = json.loads(insp.stdout)
        self.assertTrue(insp_data["has_open_pr"])
        self.assertEqual(insp_data["remote_pr"]["updatedAt"], "2026-12-11T00:00:00Z")
        self.assertIn("Old from pr view.", insp_data["remote_pr"]["body"])

        updated_body = insp_data["remote_pr"]["body"].replace("Old from pr view.", "Updated.")
        uplan = self.execute(
            str(self.skills / "submit-pr" / "scripts" / "submit_pr.py"), "plan",
            "--update-existing", "--repo-root", str(self.project), "--body-file", "-",
            env=open_env, cwd=self.project, stdin_text=updated_body,
        )
        self.assertEqual(uplan.returncode, 0, uplan.stderr)
        uplan_data = json.loads(uplan.stdout)
        self.assertTrue(uplan_data["has_body_drift"])
        self.assertIn("-Old from pr view.", uplan_data["body_diff"])
        self.assertEqual(uplan_data["expected_pr_updated_at"], "2026-12-11T00:00:00Z")

        self.assertEqual(self._git(self.project, "show-ref").stdout, refs_before)
        self.assertEqual((self.project / ".git/index").read_bytes(), index_before)
        self.assertEqual(self._git(self.project, "status", "--porcelain=v1").stdout, status_before)
        git_commit_after = {p.relative_to(self.skills / "git-commit"): p.read_bytes() for p in (self.skills / "git-commit").rglob("*") if p.is_file()}
        self.assertEqual(git_commit_after, git_commit_before, "Helpers must not write __pycache__ into sibling git-commit")


if __name__ == "__main__":
    unittest.main()
