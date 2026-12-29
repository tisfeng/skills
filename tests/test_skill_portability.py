"""Isolated consumer-installation regression tests for published Skills."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS = sorted(p.parent.name for p in (REPO_ROOT / "skills").glob("*/SKILL.md"))

TINY_GH = r'''#!/bin/sh
case "$1 $2" in
  "repo view") echo '{"nameWithOwner":"acme/project","defaultBranchRef":{"name":"main"},"isFork":false,"parent":null,"viewerPermission":"WRITE"}' ;;
  "pr list") echo '[]' ;;
  *) echo "unexpected gh: $*" >&2; exit 2 ;;
esac
'''


class SkillPortabilityTests(unittest.TestCase):
    def test_copied_skills_run_isolated_readonly_and_leave_no_pycache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skills_dir = root / "installed"
            for name in SKILLS:
                shutil.copytree(REPO_ROOT / "skills" / name, skills_dir / name, ignore=shutil.ignore_patterns("__pycache__"))

            # No host absolute path leaks into published skill files.
            host_root = str(REPO_ROOT.resolve())
            for p in skills_dir.rglob("*"):
                if p.is_file():
                    self.assertNotIn(host_root, p.read_text(encoding="utf-8"), str(p))

            fake_bin = root / "bin"
            fake_bin.mkdir()
            (fake_bin / "gh").write_text(TINY_GH, encoding="utf-8")
            (fake_bin / "gh").chmod(0o755)
            env = {k: v for k, v in os.environ.items() if k not in ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")}
            env.update(PATH=f"{fake_bin}{os.pathsep}{env['PATH']}", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")

            proj = root / "project"
            proj.mkdir()
            git = lambda *a: subprocess.run(["git", "-c", "commit.gpgsign=false", *a], cwd=proj, env=env, check=True, capture_output=True, text=True).stdout
            git("init", "-b", "main")
            git("config", "user.name", "Test")
            git("config", "user.email", "t@example.invalid")
            (proj / "a.py").write_text("base\n", encoding="utf-8")
            git("add", "a.py")
            git("commit", "-m", "chore: seed")
            base = git("rev-parse", "HEAD").strip()
            git("remote", "add", "origin", "https://github.com/acme/project.git")
            git("update-ref", "refs/remotes/origin/main", base)
            git("checkout", "-b", "feat/demo")
            (proj / "a.py").write_text("next\n", encoding="utf-8")
            git("add", "a.py")
            git("commit", "-m", "feat(cli): change")

            refs_before = git("show-ref")
            index_before = (proj / ".git/index").read_bytes()
            gc_before = {p.relative_to(skills_dir / "git-commit"): p.read_bytes() for p in (skills_dir / "git-commit").rglob("*") if p.is_file()}

            run_py = lambda *a, stdin=None: subprocess.run([sys.executable, *a], cwd=proj, env=env, input=stdin, text=True, capture_output=True, check=False)

            # Missing sibling git-commit fails cleanly without mutating consumer repo.
            solo = root / "solo" / "submit-pr"
            shutil.copytree(REPO_ROOT / "skills" / "submit-pr", solo, ignore=shutil.ignore_patterns("__pycache__"))
            miss = run_py(str(solo / "scripts/submit_pr.py"), "plan", "--repo-root", str(proj), "--title", "feat(cli): x", "--context", "c", "--changes", "x", "--verification", "v")
            self.assertNotEqual(miss.returncode, 0)
            self.assertIn("Missing git-commit naming dependency", miss.stderr)

            # Representative copied helpers execute cleanly via CLI.
            val = run_py(str(skills_dir / "git-commit/scripts/validate-commit-message.py"), "--file", "-", "--mode", "english", stdin="feat(cli): ok\n\nContext: C.\n\nChanges: X.\n\nImpact: I.\n")
            self.assertEqual(val.returncode, 0, val.stderr)
            facts_res = run_py(str(skills_dir / "worktree-rebase-merge/scripts/collect-integration-facts.py"), "--source", str(proj), "--target", "main")
            self.assertEqual(facts_res.returncode, 0, facts_res.stderr)
            plan_res = run_py(str(skills_dir / "submit-pr/scripts/submit_pr.py"), "plan", "--repo-root", str(proj), "--title", "feat(cli): ok", "--context", "C.", "--changes", "X.", "--verification", "V.")
            self.assertEqual(plan_res.returncode, 0, plan_res.stderr)
            self.assertEqual(json.loads(plan_res.stdout)["mode"], "plan")

            # Consumer repo and sibling git-commit remain untouched (zero __pycache__).
            self.assertEqual(git("show-ref"), refs_before)
            self.assertEqual((proj / ".git/index").read_bytes(), index_before)
            self.assertEqual(git("status", "--porcelain=v1"), "")
            gc_after = {p.relative_to(skills_dir / "git-commit"): p.read_bytes() for p in (skills_dir / "git-commit").rglob("*") if p.is_file()}
            self.assertEqual(gc_after, gc_before)


if __name__ == "__main__":
    unittest.main()
