from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = SKILL_ROOT / "scripts" / "submit_issue.py"
SPEC = importlib.util.spec_from_file_location("submit_issue", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
submit_issue = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = submit_issue
SPEC.loader.exec_module(submit_issue)

EXPECTED_HEADINGS = {
    "bug": [
        "## 问题描述 / Problem Description",
        "## 重现性 / Reproducibility",
        "## 重现步骤 / Steps to Reproduce",
        "## 期望结果 / Expected Result",
        "## 解决方案（可选） / Proposed Solution (Optional)",
        "## 环境信息 / Environment",
        "## 运行日志 / Runtime Logs",
        "## 关联上下文 / References",
        "## 截图 / Screenshots",
    ],
    "feature": [
        "## 功能描述 / Feature Description",
        "## 使用场景 / Use Case",
        "## 实现方案（可选） / Proposed Solution (Optional)",
        "## 关联上下文 / References",
        "## 截图 / Screenshots",
    ],
    "dev": [
        "## 背景 / Context",
        "## 任务内容 / Scope",
        "## 验收标准 / Acceptance Criteria",
        "## 关联上下文 / References",
        "## 截图 / Screenshots",
    ],
}


def run(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        cwd=cwd,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise AssertionError(
            f"command failed: {command!r}\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result


class RenderAndValidationTests(unittest.TestCase):
    def bug_content(self, **overrides: object) -> submit_issue.IssueContent:
        values: dict[str, object] = {
            "kind": "bug",
            "title": "🐞 Window freezes after OCR capture",
            "description": "Main window stops responding after capture.",
            "reproducible": "Reproducible",
            "steps": "1. Open capture\n2. Select region",
            "expected": "Translation result appears.",
            "environment": "macOS 15.0, Apple M2",
        }
        values.update(overrides)
        return submit_issue.IssueContent(**values)

    def feature_content(self, **overrides: object) -> submit_issue.IssueContent:
        values: dict[str, object] = {
            "kind": "feature",
            "title": "🚀 Support custom prompt presets",
            "description": "Allow saving reusable translation prompt presets.",
            "use_case": "Switch quickly between technical and casual tones.",
        }
        values.update(overrides)
        return submit_issue.IssueContent(**values)

    def dev_content(self, **overrides: object) -> submit_issue.IssueContent:
        values: dict[str, object] = {
            "kind": "dev",
            "title": "dev: split issue content renderer",
            "context": "Content validation and CLI orchestration were coupled.",
            "scope": "Extract pure validation and rendering into issue_content.py.",
        }
        values.update(overrides)
        return submit_issue.IssueContent(**values)

    def test_bundled_templates_render_fixed_sections_for_all_kinds(self) -> None:
        cases = (
            ("bug", self.bug_content()),
            ("feature", self.feature_content()),
            ("dev", self.dev_content()),
        )
        for kind, content in cases:
            with self.subTest(kind=kind):
                body = submit_issue.render_issue_body(content)
                self.assertEqual(
                    [line for line in body.splitlines() if line.startswith("## ")],
                    EXPECTED_HEADINGS[kind],
                )
                self.assertTrue(body.endswith("## 截图 / Screenshots\n\nN/A\n"))
                self.assertIn("## 关联上下文 / References\n\nN/A", body)

        bug_body = submit_issue.render_issue_body(self.bug_content())
        self.assertIn("## 运行日志 / Runtime Logs\n\nN/A", bug_body)
        self.assertIn("## 解决方案（可选） / Proposed Solution (Optional)\n\nN/A", bug_body)

        dev_body = submit_issue.render_issue_body(self.dev_content())
        self.assertIn("## 验收标准 / Acceptance Criteria\n\nN/A", dev_body)

    def test_validation_rejects_missing_mismatched_and_malformed_inputs(self) -> None:
        cases = (
            self.bug_content(steps=""),
            self.bug_content(environment="  "),
            self.feature_content(use_case=""),
            self.dev_content(scope=""),
            self.bug_content(use_case="should fail for bug"),
            self.feature_content(steps="should fail for feature"),
            self.dev_content(description="should fail for dev"),
            self.dev_content(title=""),
            self.dev_content(title="line1\nline2"),
            self.dev_content(title="x" * 257),
            self.dev_content(references=("#12\n## Forged Heading",)),
            self.dev_content(references=("http://insecure.example.com/issue",)),
            self.dev_content(references=("#12 first", "#12 second")),
            self.dev_content(labels=("bug", "BUG")),
            self.dev_content(screenshots=(("Shot", "https://user:pass@example.com/a.png"),)),
            self.dev_content(screenshots=(("Shot", "/tmp/local.png"),)),
        )
        for content in cases:
            with self.subTest(content=content), self.assertRaises(submit_issue.SubmitIssueError):
                submit_issue.validate_content(content)

    def test_partial_screenshots_keep_escaped_label_and_notice(self) -> None:
        body = submit_issue.render_issue_body(
            self.bug_content(
                has_screenshots=True,
                screenshots=(("Light [Main]", "https://example.org/light.png"),),
                screenshots_incomplete=True,
            )
        )
        self.assertIn(r"![Light \[Main\]](<https://example.org/light.png>)", body)
        self.assertTrue(body.endswith(f"{submit_issue.SCREENSHOT_NOTICE}\n"))

    def test_attachment_files_distinguish_media_and_reject_archives(self) -> None:
        files = submit_issue.attachment_files(
            argparse.Namespace(screenshot_file=[("Shot", "shot.PNG"), ("Demo", "clip.mov")])
        )
        self.assertEqual(len(files), 2)
        self.assertFalse(files[0][2])
        self.assertTrue(files[1][2])

        with self.assertRaisesRegex(submit_issue.SubmitIssueError, "image labels must be distinct"):
            submit_issue.attachment_files(
                argparse.Namespace(screenshot_file=[("Same", "a.png"), ("Same", "b.jpg")])
            )

        for archive_name in ("logs.zip", "debug.log"):
            with self.subTest(archive_name=archive_name):
                with self.assertRaisesRegex(
                    submit_issue.SubmitIssueError,
                    "only supports images and videos",
                ):
                    submit_issue.attachment_files(
                        argparse.Namespace(screenshot_file=[("Logs", archive_name)])
                    )


class WorkflowIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repo = self.root / "checkout"
        self.non_git_dir = self.root / "non-git"
        self.non_git_dir.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.state_path = self.root / "gh-state.json"
        self.write_fake_gh()

        self.repo.mkdir()
        run(["git", "init", "-b", "main", str(self.repo)], cwd=self.repo)
        run(["git", "config", "user.name", "Submit Issue Test"], cwd=self.repo)
        run(["git", "config", "user.email", "submit-issue@example.com"], cwd=self.repo)
        (self.repo / "README.md").write_text("# Demo\n", encoding="utf-8")
        run(["git", "add", "README.md"], cwd=self.repo)
        run(
            [
                "git",
                "-c",
                "core.hooksPath=/dev/null",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-m",
                "chore: seed repository",
            ],
            cwd=self.repo,
        )
        run(["git", "remote", "add", "origin", "git@github.com:contrib/project.git"], cwd=self.repo)
        self.write_state()

    def write_state(self, **overrides: object) -> None:
        payload: dict[str, object] = {
            "repos": {
                "contrib/project": {
                    "nameWithOwner": "contrib/project",
                    "isFork": True,
                    "parent": {"nameWithOwner": "acme/project"},
                    "hasIssuesEnabled": True,
                    "isArchived": False,
                },
                "acme/project": {
                    "nameWithOwner": "acme/project",
                    "isFork": False,
                    "parent": None,
                    "hasIssuesEnabled": True,
                    "isArchived": False,
                },
                "acme/archived": {
                    "nameWithOwner": "acme/archived",
                    "isFork": False,
                    "parent": None,
                    "hasIssuesEnabled": True,
                    "isArchived": True,
                },
                "acme/no-issues": {
                    "nameWithOwner": "acme/no-issues",
                    "isFork": False,
                    "parent": None,
                    "hasIssuesEnabled": False,
                    "isArchived": False,
                },
            },
            "labels": {
                "acme/project": [
                    {"name": "bug"},
                    {"name": "Enhancement"},
                    {"name": "dev"},
                    {"name": "High Priority"},
                ],
                "acme/archived": [{"name": "bug"}],
                "acme/no-issues": [{"name": "bug"}],
            },
            "issues": [],
            "next_number": 101,
            "attach_mode": "normal",
            "gh_calls": [],
            "create_calls": [],
        }
        payload.update(overrides)
        self.state_path.write_text(json.dumps(payload), encoding="utf-8")

    def read_state(self) -> dict[str, object]:
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def write_fake_gh(self) -> None:
        fake = self.bin / "gh"
        fake.write_text(
            textwrap.dedent(
                """\
                #!/usr/bin/env python3
                import json
                import os
                from pathlib import Path
                import sys

                args = sys.argv[1:]
                state_path = Path(os.environ["FAKE_GH_STATE"])
                state = json.loads(state_path.read_text(encoding="utf-8"))
                state.setdefault("gh_calls", []).append(args)
                state_path.write_text(json.dumps(state), encoding="utf-8")

                def value(flag: str) -> str:
                    return args[args.index(flag) + 1]

                def values(flag: str) -> list[str]:
                    collected = []
                    for index, token in enumerate(args):
                        if token == flag and index + 1 < len(args):
                            collected.append(args[index + 1])
                    return collected

                if args[:2] == ["auth", "status"]:
                    if state.get("auth_fail"):
                        print("not logged in", file=sys.stderr)
                        raise SystemExit(1)
                    print("Logged in to github.com")
                elif args[:2] == ["repo", "view"]:
                    repo_name = args[2].casefold()
                    repos = {key.casefold(): val for key, val in state["repos"].items()}
                    if repo_name not in repos:
                        print(f"repo not found: {args[2]}", file=sys.stderr)
                        raise SystemExit(1)
                    print(json.dumps(repos[repo_name]))
                elif args[:2] == ["label", "list"]:
                    repo_name = value("--repo")
                    print(json.dumps(state["labels"].get(repo_name, [])))
                elif args[:2] == ["issue", "list"]:
                    issues = state.get("issues", [])
                    if "--state" in args and value("--state") == "open":
                        print(json.dumps([item for item in issues if item.get("state") == "OPEN"]))
                    else:
                        if "search_results" in state:
                            print(json.dumps(state["search_results"]))
                        else:
                            print(json.dumps(issues))
                elif args[:3] == ["issue", "create", "--help"]:
                    print("USAGE\\n  gh issue create [flags]\\n\\nFLAGS\\n  --attach file\\n")
                elif args[:2] == ["issue", "create"]:
                    repo_name = value("--repo")
                    title = value("--title")
                    body = Path(value("--body-file")).read_text(encoding="utf-8")
                    labels = [{"name": name} for name in values("--label")]
                    attaches = values("--attach")
                    number = state["next_number"]
                    state["next_number"] = number + 1
                    url = f"https://github.com/{repo_name}/issues/{number}"
                    attach_mode = state.get("attach_mode", "normal")
                    exit_code = 0
                    stderr_msg = ""

                    rendered_attaches = []
                    if attaches:
                        if attach_mode == "zero":
                            exit_code = 1
                            stderr_msg = "attachment upload failed"
                        else:
                            limit = 1 if attach_mode == "partial" else len(attaches)
                            if attach_mode == "partial" and len(attaches) > 1:
                                exit_code = 1
                                stderr_msg = "failed to upload attachment 2"
                            for idx, item in enumerate(attaches[:limit], start=1):
                                asset_url = (
                                    f"https://github.com/user-attachments/assets/"
                                    f"00000000-0000-0000-0000-{idx:012d}"
                                )
                                if "#" in item:
                                    _, label = item.split("#", 1)
                                    rendered_attaches.append(f"![{label}]({asset_url})")
                                else:
                                    rendered_attaches.append(asset_url)
                    stored_body = body.rstrip()
                    if rendered_attaches:
                        stored_body = stored_body + "\\n\\n" + "\\n\\n".join(rendered_attaches) + "\\n"
                    else:
                        stored_body = stored_body + "\\n"

                    issue = {
                        "number": number,
                        "title": title,
                        "url": url,
                        "body": stored_body,
                        "state": "OPEN",
                        "labels": labels,
                    }
                    state.setdefault("issues", []).append(issue)
                    state.setdefault("create_calls", []).append(
                        {
                            "repo": repo_name,
                            "title": title,
                            "labels": [entry["name"] for entry in labels],
                            "attaches": attaches,
                        }
                    )
                    state_path.write_text(json.dumps(state), encoding="utf-8")
                    print(url)
                    if stderr_msg:
                        print(stderr_msg, file=sys.stderr)
                    raise SystemExit(exit_code)
                elif args[:2] == ["issue", "view"]:
                    ref = args[2]
                    matched = None
                    for item in state.get("issues", []):
                        if str(item.get("number")) == ref or item.get("url") == ref:
                            matched = dict(item)
                            break
                    if matched is None:
                        print(f"issue not found: {ref}", file=sys.stderr)
                        raise SystemExit(1)
                    if state.get("view_crlf") and isinstance(matched.get("body"), str):
                        matched["body"] = matched["body"].replace("\\n", "\\r\\n")
                    print(json.dumps(matched))
                else:
                    print(f"unexpected fake gh call: {args!r}", file=sys.stderr)
                    raise SystemExit(2)
                """
            ),
            encoding="utf-8",
        )
        fake.chmod(0o755)

    def env(self) -> dict[str, str]:
        return {
            **os.environ,
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            "FAKE_GH_STATE": str(self.state_path),
            "PYTHONDONTWRITEBYTECODE": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
        }

    def run_cli(
        self,
        *args: str,
        cwd: Path | None = None,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), *args],
            cwd=cwd or self.repo,
            env=self.env(),
            check=False,
            capture_output=True,
            text=True,
        )

    def test_preflight_resolves_fork_root_and_enforces_repo_and_label_gates(self) -> None:
        res = self.run_cli("preflight", "--kind", "bug")
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["repository"], "acme/project")
        self.assertEqual(payload["resolved_labels"], ["bug"])
        self.assertTrue(payload["default_label_applied"])

        no_default = self.run_cli("preflight", "--kind", "bug", "--no-default-label")
        self.assertEqual(no_default.returncode, 0, no_default.stderr)
        self.assertEqual(json.loads(no_default.stdout)["resolved_labels"], [])

        explicit = self.run_cli(
            "preflight",
            "--repo",
            "acme/project",
            "--label",
            "enhancement",
            "--label",
            "high priority",
            cwd=self.non_git_dir,
        )
        self.assertEqual(explicit.returncode, 0, explicit.stderr)
        explicit_payload = json.loads(explicit.stdout)
        self.assertEqual(explicit_payload["resolved_labels"], ["Enhancement", "High Priority"])
        self.assertFalse(explicit_payload["default_label_applied"])

        unknown_label = self.run_cli("preflight", "--repo", "acme/project", "--label", "nonexistent")
        self.assertNotEqual(unknown_label.returncode, 0)
        self.assertIn("unknown repository label", unknown_label.stderr)

        archived = self.run_cli("preflight", "--repo", "acme/archived", cwd=self.non_git_dir)
        self.assertNotEqual(archived.returncode, 0)
        self.assertIn("archived", archived.stderr)

        disabled = self.run_cli("preflight", "--repo", "acme/no-issues", cwd=self.non_git_dir)
        self.assertNotEqual(disabled.returncode, 0)
        self.assertIn("issues are disabled", disabled.stderr)

    def test_plan_renders_preview_searches_duplicates_and_keeps_git_readonly(self) -> None:
        self.write_state(
            search_results=[
                {
                    "number": 12,
                    "title": "🐞 Prior OCR hang",
                    "url": "https://github.com/acme/project/issues/12",
                    "state": "CLOSED",
                    "labels": [{"name": "bug"}],
                }
            ]
        )
        refs_before = run(["git", "show-ref"], cwd=self.repo).stdout
        index_before = (self.repo / ".git" / "index").read_bytes()
        status_before = run(["git", "status", "--porcelain=v1"], cwd=self.repo).stdout

        res = self.run_cli(
            "plan",
            "--kind",
            "bug",
            "--title",
            "🐞 Window freezes on OCR",
            "--description",
            "App hangs after capture.",
            "--reproducible",
            "Reproducible",
            "--steps",
            "1. Capture",
            "--expected",
            "Shows result",
            "--environment",
            "macOS 15.0",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["mode"], "plan")
        self.assertEqual(payload["repository"], "acme/project")
        self.assertEqual(payload["labels"], ["bug"])
        self.assertEqual(len(payload["potential_duplicates"]), 1)
        self.assertEqual(payload["potential_duplicates"][0]["number"], 12)
        self.assertTrue(payload["plan_sha256"])
        self.assertTrue(payload["non_screenshot_sha256"])

        self.assertEqual(run(["git", "show-ref"], cwd=self.repo).stdout, refs_before)
        self.assertEqual((self.repo / ".git" / "index").read_bytes(), index_before)
        self.assertEqual(run(["git", "status", "--porcelain=v1"], cwd=self.repo).stdout, status_before)
        self.assertEqual(self.read_state()["create_calls"], [])

    def test_apply_creates_verifies_rejects_drift_and_reuses_idempotently(self) -> None:
        common_args = [
            "--kind",
            "feature",
            "--title",
            "🚀 Add keyboard shortcut for pasteboard lookup",
            "--description",
            "Translate pasteboard content with one hotkey.",
            "--use-case",
            "Avoid extra copy-paste steps when reading PDFs.",
        ]
        planned = self.run_cli("plan", *common_args)
        self.assertEqual(planned.returncode, 0, planned.stderr)
        plan_sha = json.loads(planned.stdout)["plan_sha256"]

        drifted = self.run_cli("apply", *common_args, "--expected-plan-sha256", "0" * 64)
        self.assertNotEqual(drifted.returncode, 0)
        self.assertIn("Issue plan changed after preview", drifted.stderr)
        self.assertEqual(self.read_state()["create_calls"], [])

        created = self.run_cli("apply", *common_args, "--expected-plan-sha256", plan_sha)
        self.assertEqual(created.returncode, 0, created.stderr)
        created_payload = json.loads(created.stdout)
        self.assertEqual(created_payload["issue_action"], "created")
        self.assertEqual(created_payload["labels"], ["Enhancement"])
        self.assertEqual(created_payload["issue_verification"]["status"], "passed")
        self.assertEqual(len(self.read_state()["create_calls"]), 1)

        reused = self.run_cli("apply", *common_args, "--expected-plan-sha256", plan_sha)
        self.assertEqual(reused.returncode, 0, reused.stderr)
        reused_payload = json.loads(reused.stdout)
        self.assertEqual(reused_payload["issue_action"], "reused")
        self.assertEqual(reused_payload["issue_number"], created_payload["issue_number"])
        self.assertEqual(len(self.read_state()["create_calls"]), 1)

        # Existing open issue with same title but modified body must stop without overwriting or creating a second issue.
        state = self.read_state()
        state["issues"][0]["body"] = "Maintainer edited body\n"
        self.write_state(**state)
        conflict = self.run_cli("apply", *common_args)
        self.assertNotEqual(conflict.returncode, 0)
        self.assertIn("failed verification", conflict.stderr)
        self.assertEqual(len(self.read_state()["create_calls"]), 1)

        # Multiple open issues with identical exact title must stop.
        state = self.read_state()
        state["issues"].append(dict(state["issues"][0], number=102))
        self.write_state(**state)
        multiple = self.run_cli("apply", *common_args)
        self.assertNotEqual(multiple.returncode, 0)
        self.assertIn("multiple open Issues", multiple.stderr)

    def test_apply_attachments_handles_image_video_partial_and_zero_uploads(self) -> None:
        img = self.root / "shot.png"
        vid = self.root / "demo.mov"
        img.write_bytes(b"png")
        vid.write_bytes(b"mov")

        res = self.run_cli(
            "apply",
            "--kind",
            "dev",
            "--title",
            "dev: attach media files",
            "--context",
            "Verify CLI media upload.",
            "--scope",
            "Upload one image and one video.",
            "--has-screenshots",
            "--screenshot-file",
            "UI Shot",
            str(img),
            "--screenshot-file",
            "Screen Recording",
            str(vid),
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["missing_attachments"], [])
        self.assertFalse(payload["needs_screenshots"])
        self.assertEqual(
            [item["kind"] for item in payload["uploaded_attachments"]],
            ["image", "video"],
        )
        create_call = self.read_state()["create_calls"][0]
        self.assertTrue(create_call["attaches"][0].endswith("#UI Shot"))
        self.assertNotIn("#", create_call["attaches"][1])

        # Partial failure (1 of 2 succeeds)
        img2 = self.root / "shot2.png"
        img2.write_bytes(b"png2")
        self.write_state(attach_mode="partial")
        partial = self.run_cli(
            "apply",
            "--kind",
            "dev",
            "--title",
            "dev: partial media upload",
            "--context",
            "Test partial attachment failure.",
            "--scope",
            "Upload two images.",
            "--has-screenshots",
            "--screenshot-file",
            "First",
            str(img),
            "--screenshot-file",
            "Second",
            str(img2),
        )
        self.assertEqual(partial.returncode, 0, partial.stderr)
        partial_payload = json.loads(partial.stdout)
        self.assertEqual(len(partial_payload["uploaded_attachments"]), 1)
        self.assertEqual(partial_payload["missing_attachments"], ["Second"])
        self.assertTrue(partial_payload["needs_screenshots"])
        self.assertIn("failed to upload attachment 2", partial_payload["attachment_warning"])

        # Zero-of-N attachment failure
        self.write_state(attach_mode="zero")
        zero = self.run_cli(
            "apply",
            "--kind",
            "dev",
            "--title",
            "dev: zero media upload",
            "--context",
            "Test zero attachment failure.",
            "--scope",
            "Upload one image.",
            "--has-screenshots",
            "--screenshot-file",
            "Only",
            str(img),
        )
        self.assertEqual(zero.returncode, 0, zero.stderr)
        zero_payload = json.loads(zero.stdout)
        self.assertEqual(zero_payload["uploaded_attachments"], [])
        self.assertEqual(zero_payload["missing_attachments"], ["Only"])
        self.assertTrue(zero_payload["needs_screenshots"])

    def test_plan_apply_receipt_verifies_supplemented_screenshots_and_rejects_drift(self) -> None:
        img = self.root / "shot.png"
        img.write_bytes(b"png")
        base_args = [
            "--kind",
            "dev",
            "--title",
            "dev: verify receipt recovery",
            "--context",
            "Create issue first then verify supplemented screenshot.",
            "--scope",
            "Check receipt digest and CRLF body verification.",
            "--has-screenshots",
        ]
        applied = self.run_cli("apply", *base_args, "--screenshot-file", "Initial", str(img))
        self.assertEqual(applied.returncode, 0, applied.stderr)
        receipt = json.loads(applied.stdout)
        receipt_path = self.root / "apply-receipt.json"
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")

        uploaded_url = receipt["uploaded_attachments"][0]["url"]
        state = self.read_state()
        state["view_crlf"] = True
        self.write_state(**state)

        verified = self.run_cli(
            "plan",
            *base_args,
            "--apply-receipt",
            str(receipt_path),
            "--verify-issue",
            str(receipt["issue_number"]),
            "--screenshot",
            "Initial",
            uploaded_url,
            cwd=self.non_git_dir,
        )
        self.assertEqual(verified.returncode, 0, verified.stderr)
        verified_payload = json.loads(verified.stdout)
        self.assertEqual(verified_payload["issue_verification"]["status"], "passed")

        # Mutating non-screenshot scope must be rejected against receipt.
        mutated = self.run_cli(
            "plan",
            "--kind",
            "dev",
            "--title",
            "dev: verify receipt recovery",
            "--context",
            "Create issue first then verify supplemented screenshot.",
            "--scope",
            "Tampered scope.",
            "--has-screenshots",
            "--apply-receipt",
            str(receipt_path),
            "--screenshot",
            "Initial",
            uploaded_url,
        )
        self.assertNotEqual(mutated.returncode, 0)
        self.assertIn("non-screenshot Issue body differs", mutated.stderr)

    def test_empty_attachment_file_is_rejected_before_create(self) -> None:
        empty_img = self.root / "empty.png"
        empty_img.write_bytes(b"")
        res = self.run_cli(
            "apply",
            "--kind",
            "dev",
            "--title",
            "dev: reject empty attachment",
            "--context",
            "Empty screenshots fail before upload.",
            "--scope",
            "Check zero-byte attachment validation.",
            "--has-screenshots",
            "--screenshot-file",
            "Empty",
            str(empty_img),
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("attachment file is empty", res.stderr)
        self.assertEqual(self.read_state()["create_calls"], [])


if __name__ == "__main__":
    unittest.main()
