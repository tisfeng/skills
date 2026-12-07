from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "submit_issue.py"
SPEC = importlib.util.spec_from_file_location("submit_issue", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
submit_issue = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = submit_issue
SPEC.loader.exec_module(submit_issue)


def make_args(**overrides: object) -> argparse.Namespace:
    base = {
        "command": "plan", "repo": "acme/project", "repo_root": None, "label": [], "no_default_label": False,
        "kind": "bug", "title": "🐞 App crashes on paste",
        "description": "Crashes when pasting.", "reproducible": "Reproducible",
        "steps": "1. Paste text", "expected": "Should not crash", "environment": "macOS 15",
        "logs": "", "solution": "", "use_case": "", "context": "", "scope": "", "acceptance": "",
        "reference": [], "has_screenshots": False, "screenshot": [], "screenshots_incomplete": False,
        "search_query": None, "screenshot_file": [],
    }
    base.update(overrides)
    return argparse.Namespace(**base)


class SubmitIssueTests(unittest.TestCase):
    def test_bundled_templates_have_expected_placeholders(self) -> None:
        for kind, (filename, _, req, opt) in submit_issue.KIND_SPECS.items():
            text = (submit_issue.ASSETS_DIR / filename).read_text(encoding="utf-8")
            for field in (*req, *opt, "references", "screenshots"):
                self.assertIn(f"{{{{{field}}}}}", text, f"{kind}:{field}")

    def test_render_all_kinds_and_cross_kind_rejection(self) -> None:
        bug_body, _ = submit_issue.render_issue_body(make_args(reference=["#12 Related"]))
        self.assertIn("## 问题描述 / Problem Description", bug_body)
        self.assertIn("- #12 — Related", bug_body)

        feat_body, _ = submit_issue.render_issue_body(make_args(
            kind="feature", title="🚀 Add dark mode", description="Support dark theme", use_case="Night usage",
            reproducible="", steps="", expected="", environment="",
        ))
        self.assertIn("## 使用场景 / Use Case", feat_body)

        dev_body, _ = submit_issue.render_issue_body(make_args(
            kind="dev", title="dev: Refactor cache", context="Cache is slow", scope="Rewrite cache layer",
            description="", reproducible="", steps="", expected="", environment="",
        ))
        self.assertIn("## 任务内容 / Scope", dev_body)

        with self.assertRaises(submit_issue.SubmitIssueError):
            submit_issue.render_issue_body(make_args(use_case="disallowed for bug"))

    def test_attachment_validation_rejects_empty_and_archives(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "a.png"
            empty.write_bytes(b"")
            with self.assertRaises(submit_issue.SubmitIssueError):
                submit_issue.attachment_files(make_args(screenshot_file=[("shot", str(empty))]))

            log = Path(tmp) / "run.log"
            log.write_text("err", encoding="utf-8")
            with self.assertRaises(submit_issue.SubmitIssueError) as ctx:
                submit_issue.attachment_files(make_args(screenshot_file=[("log", str(log))]))
            self.assertIn("summarize logs in --logs", str(ctx.exception).lower())

    def test_resolve_repository_rejects_archived_and_disabled(self) -> None:
        with patch.object(submit_issue, "run_json", return_value={"data": {"repository": {
            "nameWithOwner": "acme/project", "isFork": False, "isArchived": True, "hasIssuesEnabled": True,
            "labels": {"nodes": [], "pageInfo": {"hasNextPage": False}}, "parent": None,
        }}}):
            with self.assertRaises(submit_issue.SubmitIssueError):
                submit_issue.resolve_repository(make_args(), Path.cwd())

        with patch.object(submit_issue, "run_json", return_value={"data": {"repository": {
            "nameWithOwner": "acme/project", "isFork": False, "isArchived": False, "hasIssuesEnabled": False,
            "labels": {"nodes": [], "pageInfo": {"hasNextPage": False}}, "parent": None,
        }}}):
            with self.assertRaises(submit_issue.SubmitIssueError):
                submit_issue.resolve_repository(make_args(), Path.cwd())

    def test_plan_and_apply_create_and_idempotent_reuse(self) -> None:
        repo_graphql_payload = {"data": {"repository": {
            "nameWithOwner": "acme/project", "isFork": False, "isArchived": False, "hasIssuesEnabled": True,
            "labels": {"nodes": [{"name": "bug"}, {"name": "enhancement"}], "pageInfo": {"hasNextPage": False}},
            "parent": None,
        }}}
        created_issues: list[dict] = []

        def fake_run_json(cmd: list[str], *, cwd: Path) -> object:
            if cmd[:3] == ["gh", "api", "graphql"]:
                return repo_graphql_payload
            if cmd[:3] == ["gh", "issue", "list"]:
                return list(created_issues)
            if cmd[:3] == ["gh", "issue", "view"]:
                return created_issues[0]
            raise AssertionError(f"unexpected run_json: {cmd}")

        def fake_run_cmd(cmd: list[str], *, cwd: Path, check: bool = True):
            if cmd[:3] == ["gh", "issue", "create"]:
                body = Path(cmd[cmd.index("--body-file") + 1]).read_text(encoding="utf-8")
                created_issues.append({
                    "number": 99, "url": "https://github.com/acme/project/issues/99",
                    "title": "🐞 App crashes on paste", "body": body, "state": "OPEN",
                    "labels": [{"name": "bug"}],
                })
                return submit_issue.subprocess.CompletedProcess(cmd, 0, "https://github.com/acme/project/issues/99\n", "")
            raise AssertionError(f"unexpected run_command: {cmd}")

        with (
            patch.object(submit_issue, "run_json", side_effect=fake_run_json),
            patch.object(submit_issue, "run_command", side_effect=fake_run_cmd),
        ):
            plan = submit_issue.plan_command(make_args(), Path.cwd())
            self.assertEqual(plan["mode"], "plan")
            self.assertEqual(plan["labels"], ["bug"])
            self.assertTrue(plan["default_label_applied"])

            res1 = submit_issue.apply_command(make_args(command="apply"), Path.cwd())
            self.assertEqual(res1["issue_action"], "created")
            self.assertEqual(res1["issue_verification"]["status"], "passed")

            res2 = submit_issue.apply_command(make_args(command="apply"), Path.cwd())
            self.assertEqual(res2["issue_action"], "reused")

            # Mismatch stops without overwriting.
            created_issues[0]["body"] = "edited by maintainer"
            with self.assertRaises(submit_issue.SubmitIssueError):
                submit_issue.apply_command(make_args(command="apply"), Path.cwd())


if __name__ == "__main__":
    unittest.main()
