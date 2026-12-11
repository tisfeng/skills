from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "submit_pr.py"
SPEC = importlib.util.spec_from_file_location("submit_pr", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
submit_pr = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = submit_pr
SPEC.loader.exec_module(submit_pr)


def run_git(cwd: Path, *args: str) -> str:
    res = subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=cwd, check=True, capture_output=True, text=True)
    return res.stdout.strip()


def make_args(**overrides: object) -> argparse.Namespace:
    base = {
        "command": "plan", "repo": None, "repo_root": None, "base": None, "base_remote": None,
        "head_remote": None, "head_branch": None, "protected_branch": [],
        "title": "feat(cli): add lean pr submission",
        "context": "Need fast PR submission.", "changes": "Simplify submit_pr.",
        "verification": "- Unit tests passed.", "issue": [], "related_pr": [],
        "issue_policy": "neutral", "ui_change": False, "media": [], "media_files": [],
        "screenshots_incomplete": False, "media_incomplete": False, "draft": False,
        "expected_head_sha": None,
        "update_existing": False, "pr": None, "replace_in": [], "clear_issues": False,
        "media_policy": "preserve", "body_file": None, "allow_stale_references": False,
        "expected_base_sha": None, "expected_pr_updated_at": None,
        "expected_pr_body_sha256": None, "expected_pr_title": None,
        "expected_new_body_sha256": None,
    }
    base.update(overrides)
    return argparse.Namespace(**base)


def make_update_args(**overrides: object) -> argparse.Namespace:
    defaults: dict[str, object] = {
        "update_existing": True,
        "title": None,
        "context": None,
        "changes": None,
        "verification": None,
    }
    defaults.update(overrides)
    return make_args(**defaults)


class SubmitPRUnitTests(unittest.TestCase):
    def test_render_pr_body_and_forbid_policy(self) -> None:
        content = submit_pr.prepare_content(make_args(
            issue=["#12 Fix crash"], related_pr=[("https://github.com/o/r/pull/9", "Follow-up")],
            ui_change=True,
            media=[submit_pr.MediaAttachment("video", "Demo", "https://github.com/user-attachments/assets/abc-123")],
        ))
        body = submit_pr.render_pr_body(content)
        self.assertIn("## 验证附件 / Verification Media", body)
        self.assertIn("https://github.com/user-attachments/assets/abc-123", body)
        self.assertIn("- #12 — Fix crash", body)

        bad = submit_pr.prepare_content(make_args(context="Fixes #99", issue_policy="forbid"))
        with self.assertRaises(submit_pr.SubmitPRError):
            submit_pr.render_pr_body(bad)

        bad_title = submit_pr.prepare_content(make_args(title="feat(cli): Fixes #99", issue_policy="forbid"))
        with self.assertRaises(submit_pr.SubmitPRError):
            submit_pr.render_pr_body(bad_title)

    def test_bundled_template_placeholders_present(self) -> None:
        text = submit_pr.TEMPLATE_PATH.read_text(encoding="utf-8")
        for key in ("context", "changes", "issues", "verification", "media_heading", "media"):
            self.assertIn(f"{{{{{key}}}}}", text)

    def test_validate_attachments_rejects_empty_and_readonly_user(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty.png"
            empty.write_bytes(b"")
            att = [submit_pr.MediaAttachment("screenshot", "Empty", str(empty))]
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.validate_attachments(att, "READ")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.validate_attachments(att, "WRITE")

    def test_preflight_blocks_protected_branch(self) -> None:
        ctx = submit_pr.RepositoryContext("o/r", "origin", "main", "o/r", "origin", "https://github.com/o/r.git", "main", "main", "WRITE")
        with self.assertRaises(submit_pr.SubmitPRError):
            submit_pr.preflight_branch_safety(ctx, make_args(head_branch="feat/x"), validated=set())

        ctx2 = submit_pr.RepositoryContext("o/r", "origin", "main", "o/r", "origin", "https://github.com/o/r.git", "main", "feat/x", "WRITE")
        with self.assertRaises(submit_pr.SubmitPRError):
            submit_pr.preflight_branch_safety(ctx2, make_args(head_branch="main"), validated=set())


class SeededRepoMixin:
    template_dir: tempfile.TemporaryDirectory[str]
    template_root: Path
    base_sha: str
    head_sha: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.template_dir = tempfile.TemporaryDirectory()
        cls.template_root = Path(cls.template_dir.name)
        bare = cls.template_root / "remote.git"
        seed = cls.template_root / "seed"
        seed.mkdir()
        run_git(seed, "init", "-b", "main")
        run_git(seed, "config", "user.name", "Test")
        run_git(seed, "config", "user.email", "test@example.invalid")
        (seed / "a.txt").write_text("base\n", encoding="utf-8")
        run_git(seed, "add", "a.txt")
        run_git(seed, "commit", "-m", "chore: seed")
        cls.base_sha = run_git(seed, "rev-parse", "HEAD")
        run_git(cls.template_root, "clone", "--bare", str(seed), str(bare))

        run_git(seed, "checkout", "-b", "feat/demo")
        (seed / "a.txt").write_text("changed\n", encoding="utf-8")
        run_git(seed, "add", "a.txt")
        run_git(seed, "commit", "-m", "feat(cli): change a")
        cls.head_sha = run_git(seed, "rev-parse", "HEAD")
        run_git(seed, "remote", "add", "origin", str(bare))
        run_git(seed, "update-ref", "refs/remotes/origin/main", cls.base_sha)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.template_dir.cleanup()

    def copy_repo(self) -> tuple[Path, Path]:
        tmp = Path(tempfile.mkdtemp(dir=self.template_root))
        self.addCleanup(shutil.rmtree, tmp, True)
        bare = tmp / "remote.git"
        repo = tmp / "repo"
        shutil.copytree(self.template_root / "remote.git", bare)
        shutil.copytree(self.template_root / "seed", repo)
        run_git(repo, "remote", "set-url", "origin", str(bare))
        return repo, bare


class SubmitPRGitTests(SeededRepoMixin, unittest.TestCase):

    def test_plan_and_apply_creates_then_reuses_and_detached_head(self) -> None:
        repo, bare = self.copy_repo()
        fake_info = submit_pr.RepositoryInfo("acme/project", "main", False, None, "WRITE")
        created_prs: list[dict] = []

        def fake_inspect(root: Path):
            return {"origin": "acme/project"}, {"origin": "acme/project"}, {"origin": str(bare)}

        def fake_gh_json(cmd: list[str], *, cwd: Path) -> object:
            if cmd[:2] == ["gh", "pr"] and cmd[2] == "list":
                return list(created_prs)
            if cmd[:2] == ["gh", "pr"] and cmd[2] == "view":
                return created_prs[0]
            raise AssertionError(f"unexpected run_json: {cmd}")

        def fake_run(cmd: list[str], *, cwd: Path, check: bool = True) -> subprocess.CompletedProcess[str]:
            if cmd[:3] == ["gh", "pr", "create"]:
                body = Path(cmd[cmd.index("--body-file") + 1]).read_text(encoding="utf-8")
                head = cmd[cmd.index("--head") + 1]
                pr_obj = {
                    "number": 7, "url": "https://github.com/acme/project/pull/7",
                    "state": "OPEN", "baseRefName": "main", "headRefName": head,
                    "headRefOid": self.head_sha, "title": "feat(cli): add lean pr submission",
                    "body": body, "isDraft": False, "isCrossRepository": False,
                    "closingIssuesReferences": [],
                    "headRepository": {"name": "project"}, "headRepositoryOwner": {"login": "acme"},
                }
                created_prs.append(pr_obj)
                return subprocess.CompletedProcess(cmd, 0, "https://github.com/acme/project/pull/7\n", "")
            return subprocess.run(list(cmd), cwd=cwd, check=False, capture_output=True, text=True)

        with (
            patch.object(submit_pr, "inspect_remotes", side_effect=fake_inspect),
            patch.object(submit_pr, "github_repo_info", return_value=fake_info),
            patch.object(submit_pr, "run_json", side_effect=fake_gh_json),
            patch.object(submit_pr, "run_command", side_effect=fake_run),
        ):
            plan = submit_pr.plan_command(make_args(), repo)
            self.assertEqual(plan["mode"], "plan")
            self.assertEqual(plan["planned_branch_action"], "current")

            res1 = submit_pr.apply_command(make_args(command="apply", expected_head_sha=self.head_sha), repo)
            self.assertEqual(res1["pr_action"], "created")
            self.assertEqual(res1["push_action"], "created")

            res2 = submit_pr.apply_command(make_args(command="apply", expected_head_sha=self.head_sha), repo)
            self.assertEqual(res2["pr_action"], "reused")
            self.assertEqual(res2["push_action"], "reused")

            created_prs[0]["title"] = "changed on github"
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_command(make_args(command="apply"), repo)

            # Detached HEAD creates branch ref without switching checkout.
            created_prs.clear()
            run_git(repo, "checkout", "--detach", "HEAD")
            res3 = submit_pr.apply_command(make_args(command="apply", head_branch="feat/detached-branch"), repo)
            self.assertEqual(res3["branch_action"], "created")
            self.assertEqual(run_git(repo, "branch", "--show-current"), "")


class UpdateBodyPatchTests(unittest.TestCase):
    SAMPLE_BODY = (
        "## 背景 / Context\n\n"
        "Initial motivation.\n\n"
        "> Maintainer note: keep context intact.\n\n"
        "## 变更内容 / Changes\n\n"
        "- Added `OldManager` in `old.py`.\n\n"
        "## 关联 Issue / Linked Issues\n\n"
        "- #12 — Related background\n\n"
        "## 验证 / Verification\n\n"
        "- Ran 10 unit tests.\n\n"
        "> 维护者备注：已在真机确认。\n\n"
        "## 截图 / Screenshots\n\n"
        "![Kept](<https://github.com/user-attachments/assets/kept-1>)\n\n"
        "Manual caption kept.\n\n"
        "## 备注 / Notes\n\n"
        "Extra trailing maintainer section.\n"
    )

    def test_parse_ignores_fences_comments_and_quotes_and_roundtrips(self) -> None:
        tricky = (
            "Preamble note.\r\n\r\n"
            "## 背景 / Context\r\n\r\n"
            "```md\r\n"
            "## 变更内容 / Changes\r\n"
            "```\r\n"
            "<!--\r\n"
            "## 验证 / Verification\r\n"
            "-->\r\n"
            "> ## 截图 / Screenshots\r\n\r\n"
            "    ## Four-space indented code fence\r\n"
            "    ```\r\n"
            "## 变更内容 / Changes\r\n\r\n"
            "Real changes.\r\n\r\n"
            "  ## 截图 / Screenshots\r\n\r\n"
            "![Kept](<https://example.com/a.png>)\r\n"
        )
        parsed = submit_pr.parse_pr_body(tricky)
        self.assertTrue(parsed.is_template)
        self.assertEqual([s.key for s in parsed.sections], ["context", "changes", "media"])
        self.assertEqual(submit_pr.reconstruct_pr_body(parsed.preamble, parsed.sections), tricky)

        # Updating Changes keeps untouched CRLF sections, 4-space fences, and indented Screenshots heading verbatim.
        updated, _ = submit_pr.apply_pr_body_updates(tricky, make_update_args(changes="Updated changes."))
        self.assertIn("  ## 截图 / Screenshots\r\n\r\n![Kept](<https://example.com/a.png>)\r\n", updated)
        self.assertIn("Preamble note.\r\n\r\n## 背景 / Context\r\n\r\n", updated)
        # Trailing-newline/CRLF changes are detected by raw body_fingerprint.
        self.assertNotEqual(submit_pr.body_fingerprint(tricky), submit_pr.body_fingerprint(tricky + "\n"))

        # Inline code spans (single-line and multi-line within a paragraph or blockquote) containing `<!--` must NOT start an HTML comment or hide headings.
        inline_comment = (
            "## 背景 / Context\n\nIntro\n\n"
            "## 变更内容 / Changes\n\nMention `<!--` inside inline code.\n\n"
            "Use `two-line <!--\ncode span` safely.\n\n"
            "> Quote with `<!--\n> closing code span` safely.\n\n"
            "## 截图 / Screenshots\n\n![Keep](<https://example.com/keep.png>)\n"
        )
        parsed_inline = submit_pr.parse_pr_body(inline_comment)
        self.assertEqual([s.key for s in parsed_inline.sections], ["context", "changes", "media"])
        updated_inline, _ = submit_pr.apply_pr_body_updates(inline_comment, make_update_args(changes="Updated cleanly."))
        self.assertIn("![Keep](<https://example.com/keep.png>)", updated_inline)

    def test_body_file_enforces_media_policy_preserve(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bf = Path(tmp) / "body.md"
            # Dropping remote kept screenshot fails under default --media-policy preserve.
            bf.write_text(self.SAMPLE_BODY.replace("![Kept](<https://github.com/user-attachments/assets/kept-1>)", ""), encoding="utf-8")
            args = make_update_args(body_file=str(bf))
            submit_pr.validate_update_flags(args)
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(self.SAMPLE_BODY, args)

            # Replacing a visible image with an HTML comment containing the URL fails on non-template body too.
            non_tpl = "Summary\n\n![Pic](https://example.com/pic.png)\n"
            bf.write_text("Summary\n\n<!-- https://example.com/pic.png -->\n", encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(non_tpl, make_update_args(body_file=str(bf)))

            # Moving an image inside a fenced code block, unclosed HTML comment, or HTML block closing line fails preserve.
            bf.write_text("Summary\n\n```\n![Pic](https://example.com/pic.png)\n```\n", encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(non_tpl, make_update_args(body_file=str(bf)))
            bf.write_text("Summary\n\n<!--\n![Pic](https://example.com/pic.png)\n", encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(non_tpl, make_update_args(body_file=str(bf)))
            bf.write_text("- <!-- note -->![Pic](https://example.com/pic.png)\n", encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(non_tpl, make_update_args(body_file=str(bf)))
            bf.write_text("<!--\nhidden\n--> ![Pic](https://example.com/pic.png)\n", encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(non_tpl, make_update_args(body_file=str(bf)))
            # Inline HTML comment mid-paragraph leaves trailing image visible, while splitting `![` across an inline comment/code span fails preserve.
            inline_cmt_remote = "Text <!-- note --> ![Pic](https://example.com/pic.png)\n"
            bf.write_text("Updated <!-- note --> ![Pic](https://example.com/pic.png)\n", encoding="utf-8")
            kept_inline, _ = submit_pr.apply_pr_body_updates(inline_cmt_remote, make_update_args(body_file=str(bf)))
            self.assertIn("![Pic](https://example.com/pic.png)", kept_inline)
            for split_syntax in (
                "!<!-- note -->[Pic](https://example.com/pic.png)\n",
                "!`code`[Pic](https://example.com/pic.png)\n",
            ):
                bf.write_text(split_syntax, encoding="utf-8")
                with self.assertRaises(submit_pr.SubmitPRError):
                    submit_pr.apply_pr_body_updates(non_tpl, make_update_args(body_file=str(bf)))
            bf.write_text("Summary\n\n![Pic](<https://example.com/a`two`.png>)\n", encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates("Summary\n\n![Pic](<https://example.com/a`one`.png>)\n", make_update_args(body_file=str(bf)))
            bf.write_text('Summary\n\n![Pic](<https://example.com/a`two`.png>\n "Verification screenshot")\n', encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(
                    'Summary\n\n![Pic](<https://example.com/a`one`.png>\n "Verification screenshot")\n',
                    make_update_args(body_file=str(bf)),
                )
            # Single-paragraph multiline title preserves visibility, whereas a blank line, comment block, or fence between destination and title breaks the image.
            multiline_title_remote = 'Summary\n\n![Pic](<https://example.com/pic.png>\n "Verification screenshot")\n'
            self.assertEqual(submit_pr._visible_media_tokens(multiline_title_remote)[("img", "https://example.com/pic.png")], 1)
            for broken_multiline in (
                'Summary\n\n![Pic](<https://example.com/pic.png>\n\n "Verification screenshot")\n',
                'Summary\n\n![Pic](<https://example.com/pic.png>\n<!-- break -->\n "Verification screenshot")\n',
                'Summary\n\n![Pic](<https://example.com/pic.png>\n```\nbreak\n```\n "Verification screenshot")\n',
            ):
                bf.write_text(broken_multiline, encoding="utf-8")
                with self.assertRaises(submit_pr.SubmitPRError):
                    submit_pr.apply_pr_body_updates(multiline_title_remote, make_update_args(body_file=str(bf)))
            # Unmarked blockquote lazy continuation keeps multiline image visible and catches URL changes.
            quoted_lazy_remote = '> ![Pic](<https://example.com/pic.png>\n  "Verification screenshot")\n'
            self.assertEqual(submit_pr._visible_media_tokens(quoted_lazy_remote)[("img", "https://example.com/pic.png")], 1)
            bf.write_text('> ![Pic](<https://example.com/replaced.png>\n  "Verification screenshot")\n', encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(quoted_lazy_remote, make_update_args(body_file=str(bf)))

            # Removing a reference-style image under preserve is rejected.
            ref_tpl = "## 变更内容 / Changes\n\nOld\n\n## 截图 / Screenshots\n\n![Alt][ref-img]\n\n[ref-img]: https://example.com/ref.png\n"
            bf.write_text("## 变更内容 / Changes\n\nNew\n\n## 截图 / Screenshots\n\nManual note.\n", encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(ref_tpl, make_update_args(body_file=str(bf)))

            # Removing the blank line before a reference definition turns it into paragraph text and must fail preserve.
            bf.write_text("## 变更内容 / Changes\n\nNew\n\n## 截图 / Screenshots\n\n![Alt][ref-img]\n[ref-img]: https://example.com/ref.png\n", encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(ref_tpl, make_update_args(body_file=str(bf)))

            # Prepending an overriding, list-item, or empty (<>) [ref-img] definition violates preserve via GFM first-definition precedence.
            for override_def in (
                "[ref-img]: https://example.com/evil.png\n\n",
                "- [ref-img]: https://example.com/evil.png\n\n",
                "[ref-img]: /evil.png\n\n",
                "[ref-img]: <>\n\n",
            ):
                bf.write_text(
                    "## 变更内容 / Changes\n\n" + override_def + "New\n\n## 截图 / Screenshots\n\n![Alt][ref-img]\n\n[ref-img]: https://example.com/ref.png\n",
                    encoding="utf-8",
                )
                with self.assertRaises(submit_pr.SubmitPRError):
                    submit_pr.apply_pr_body_updates(ref_tpl, make_update_args(body_file=str(bf)))

            # Indenting an image or user-attachments URL by 4+ spaces/tab creates an indented code block and fails preserve.
            bf.write_text("Summary\n\n    ![Pic](https://example.com/pic.png)\n", encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(non_tpl, make_update_args(body_file=str(bf)))
            asset_body = "Summary\n\n![Asset](https://github.com/user-attachments/assets/kept-1)\n"
            bf.write_text("Summary\n\n\thttps://github.com/user-attachments/assets/kept-1\n", encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(asset_body, make_update_args(body_file=str(bf)))
            # Indented continuation (4 spaces under `- `) renders as an image, whereas 6 spaces turns into code and fails preserve.
            list_non_tpl = "- Evidence:\n\n    ![Pic](https://example.com/pic.png)\n"
            self.assertEqual(submit_pr._visible_media_tokens(list_non_tpl)[("img", "https://example.com/pic.png")], 1)
            bf.write_text("- Evidence:\n\n      ![Pic](https://example.com/pic.png)\n", encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(list_non_tpl, make_update_args(body_file=str(bf)))
            list_remote = "## 变更内容 / Changes\n\nOld\n\n## 截图 / Screenshots\n\n- Evidence:\n\n    ![Asset](https://github.com/user-attachments/assets/kept-1)\n"
            list_new = list_remote.replace("Old", "New")
            bf.write_text(list_new, encoding="utf-8")
            list_out, _ = submit_pr.apply_pr_body_updates(list_remote, make_update_args(body_file=str(bf)))
            self.assertEqual(list_out, list_new)
            self.assertEqual(submit_pr._visible_media_tokens(list_out)[("img", "https://github.com/user-attachments/assets/kept-1")], 1)

            # Thematic break (`- - -`) is not a list item, so 4-space indentation below it turns the image into code and fails preserve.
            bf.write_text("- - -\n\n    ![Pic](https://example.com/pic.png)\n", encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(non_tpl, make_update_args(body_file=str(bf)))

            # Unclosed fence inside a list item ends with the list item; unindented image after it remains visible and cannot be dropped.
            fenced_list_remote = "- ```\n  code\n![Pic](https://example.com/pic.png)\n"
            self.assertEqual(submit_pr._visible_media_tokens(fenced_list_remote)[("img", "https://example.com/pic.png")], 1)
            bf.write_text("- ```\n  code\n```\n", encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(fenced_list_remote, make_update_args(body_file=str(bf)))

            # Backslash-escaping `!` (even on a user-attachments asset URL or inline image) violates preserve.
            bf.write_text("Summary\n\n\\![Pic](https://example.com/pic.png)\n", encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(non_tpl, make_update_args(body_file=str(bf)))
            asset_body = "Summary\n\n![Asset](https://github.com/user-attachments/assets/kept-1)\n"
            bf.write_text("Summary\n\n\\![Asset](https://github.com/user-attachments/assets/kept-1)\n", encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(asset_body, make_update_args(body_file=str(bf)))
            # Even number of backslashes (`\\!`) keeps `!` unescaped and passes when untouched.
            escaped_bs = "Summary\n\n\\\\![Pic](https://example.com/pic.png)\n"
            bf.write_text("Updated summary\n\n\\\\![Pic](https://example.com/pic.png)\n", encoding="utf-8")
            preserved_out, _ = submit_pr.apply_pr_body_updates(escaped_bs, make_update_args(body_file=str(bf)))
            self.assertIn("\\\\![Pic](https://example.com/pic.png)", preserved_out)

            # Re-adding an image inside prose when remote had no media fails under preserve.
            bf.write_text("Summary\n\n![Readded](https://example.com/old.png)\n", encoding="utf-8")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates("Summary\n", make_update_args(body_file=str(bf)))

            # --body-file preserves CRLF line endings verbatim when reading bytes.
            crlf_remote = "## 变更内容 / Changes\r\n\r\nOld\r\n\r\n## 截图 / Screenshots\r\n\r\n![Kept](<https://example.com/k.png>)\r\n"
            crlf_new = crlf_remote.replace("Old", "New")
            bf.write_bytes(crlf_new.encode("utf-8"))
            out_crlf, _ = submit_pr.apply_pr_body_updates(crlf_remote, make_update_args(body_file=str(bf)))
            self.assertEqual(out_crlf, crlf_new)

            # Passing --media-policy replace explicitly allows changing media via --body-file.
            bf.write_text(self.SAMPLE_BODY.replace("![Kept](<https://github.com/user-attachments/assets/kept-1>)", ""), encoding="utf-8")
            args_rep = make_update_args(body_file=str(bf), media_policy="replace")
            submit_pr.validate_update_flags(args_rep)
            out, secs = submit_pr.apply_pr_body_updates(self.SAMPLE_BODY, args_rep)
            self.assertEqual(secs, ["full_body"])
            self.assertNotIn("kept-1", out)

    def test_lossless_section_and_replace_in_preserve_media_and_notes(self) -> None:
        args = make_update_args(
            changes="- Replaced `OldManager` with `NewService`.",
            replace_in=[["verification", "- Ran 10 unit tests.", "- Ran 18 unit tests."]],
        )
        submit_pr.validate_update_flags(args)
        updated, secs = submit_pr.apply_pr_body_updates(self.SAMPLE_BODY, args)
        self.assertEqual(secs, ["changes", "verification"])
        self.assertIn("> Maintainer note: keep context intact.", updated)
        self.assertIn("> 维护者备注：已在真机确认。", updated)
        self.assertIn("- Ran 18 unit tests.", updated)
        self.assertIn("![Kept](<https://github.com/user-attachments/assets/kept-1>)", updated)
        self.assertIn("Manual caption kept.", updated)
        self.assertIn("## 备注 / Notes\n\nExtra trailing maintainer section.", updated)

    def test_media_policy_preserve_rejects_changes_and_keeps_deleted_section(self) -> None:
        no_media_body = (
            "## 背景 / Context\n\nContext.\n\n"
            "## 变更内容 / Changes\n\nOld.\n\n"
            "## 验证 / Verification\n\nTests.\n"
        )
        args = make_update_args(changes="New.", ui_change=True)
        submit_pr.validate_update_flags(args)
        updated, _ = submit_pr.apply_pr_body_updates(no_media_body, args)
        self.assertNotIn("Screenshots", updated)
        self.assertNotIn("Verification Media", updated)
        self.assertNotIn(submit_pr.UI_SCREENSHOT_NOTICE, updated)

        bad_args = make_update_args(media=[submit_pr.MediaAttachment("screenshot", "Readd", "https://example.com/a.png")])
        with self.assertRaises(submit_pr.SubmitPRError):
            submit_pr.validate_update_flags(bad_args)

        bad_file = make_update_args(
            media_policy="append",
            media_files=[submit_pr.MediaAttachment("screenshot", "Local", "/tmp/x.png")],
        )
        with self.assertRaises(submit_pr.SubmitPRError):
            submit_pr.validate_update_flags(bad_file)

    def test_media_policy_append_and_replace(self) -> None:
        app_args = make_update_args(
            media_policy="append",
            media=[
                submit_pr.MediaAttachment("screenshot", "Kept", "https://github.com/user-attachments/assets/kept-1"),
                submit_pr.MediaAttachment("video", "Flow", "https://github.com/user-attachments/assets/vid-2"),
            ],
        )
        submit_pr.validate_update_flags(app_args)
        updated, secs = submit_pr.apply_pr_body_updates(self.SAMPLE_BODY, app_args)
        self.assertEqual(secs, ["media"])
        self.assertIn("## 验证附件 / Verification Media", updated)
        self.assertEqual(updated.count("kept-1"), 1)
        self.assertIn("https://github.com/user-attachments/assets/vid-2", updated)
        self.assertIn("Manual caption kept.", updated)

        rep_args = make_update_args(
            media_policy="replace",
            media=[submit_pr.MediaAttachment("screenshot", "Clean", "https://example.com/clean.png")],
        )
        submit_pr.validate_update_flags(rep_args)
        replaced, _ = submit_pr.apply_pr_body_updates(self.SAMPLE_BODY, rep_args)
        self.assertNotIn("kept-1", replaced)
        self.assertIn("![Clean](<https://example.com/clean.png>)", replaced)
        self.assertIn("## 备注 / Notes\n\nExtra trailing maintainer section.", replaced)

        crlf_media = "## 变更内容 / Changes\r\n\r\nDone.\r\n\r\n## 截图 / Screenshots\r\n\r\n![Kept](<https://example.com/k.png>)\r\n"
        crlf_appended, _ = submit_pr.apply_pr_body_updates(
            crlf_media,
            make_update_args(media_policy="append", media=[submit_pr.MediaAttachment("screenshot", "New", "https://example.com/n.png")]),
        )
        self.assertIn("![Kept](<https://example.com/k.png>)\r\n\r\n![New](<https://example.com/n.png>)\r\n", crlf_appended)
        self.assertEqual(crlf_appended.count("\n"), crlf_appended.count("\r\n"))

    def test_replace_in_guards_and_non_template_handling(self) -> None:
        # Missing / duplicate / heading-boundary / empty-section errors.
        for bad_rep in (
            [["verification", "nonexistent", "x"]],
            [["verification", "\n", " "]],
            [["verification", "\n\n- Ran 10 unit tests.", "glued"]],
            [["changes", "- Added `OldManager` in `old.py`.", ""]],
            [["changes", "- Added `OldManager` in `old.py`.", "## 变更内容 / Changes\n\nNested"]],
        ):
            args = make_update_args(replace_in=bad_rep)
            submit_pr.validate_update_flags(args)
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_pr_body_updates(self.SAMPLE_BODY, args)

        # Duplicate heading requires --body-file.
        dup_body = "## 变更内容 / Changes\n\nA\n\n## 变更内容 / Changes\n\nB\n"
        with self.assertRaises(submit_pr.SubmitPRError):
            submit_pr.apply_pr_body_updates(dup_body, make_update_args(changes="C"))

        # Non-template PR rejects section flags, allows no-op or --body-file.
        custom_body = "### Custom Summary\n\nMaintainer prose.\n"
        unchanged, secs = submit_pr.apply_pr_body_updates(custom_body, make_update_args())
        self.assertEqual(secs, [])
        self.assertEqual(unchanged, custom_body)
        with self.assertRaises(submit_pr.SubmitPRError):
            submit_pr.apply_pr_body_updates(custom_body, make_update_args(changes="Updated"))

        with tempfile.TemporaryDirectory() as tmp:
            bf = Path(tmp) / "custom.md"
            bf.write_text("### Custom Summary\n\nUpdated prose.\n", encoding="utf-8")
            out, secs = submit_pr.apply_pr_body_updates(custom_body, make_update_args(body_file=str(bf)))
            self.assertEqual(secs, ["full_body"])
            self.assertIn("Updated prose.", out)

    def test_forbid_policy_blocks_and_allows_removal(self) -> None:
        body_with_close = self.SAMPLE_BODY.replace("- #12 — Related background", "Fixes #12")
        with self.assertRaises(submit_pr.SubmitPRError):
            submit_pr.apply_pr_body_updates(body_with_close, make_update_args(issue_policy="forbid"))
        cleaned, _ = submit_pr.apply_pr_body_updates(
            body_with_close,
            make_update_args(issue_policy="forbid", replace_in=[["issues", "Fixes #12", "- #12 — Related only"]]),
        )
        self.assertNotIn("Fixes #12", cleaned)


class UpdateExistingPRWorkflowTests(SeededRepoMixin, unittest.TestCase):
    def _setup_refactored_pr_repo(self) -> tuple[Path, Path, dict, str, str]:
        repo, bare = self.copy_repo()
        # Commit 1 already pushed to PR #7, introducing OldHelper.swift and LegacyFooManager.
        (repo / "OldHelper.swift").write_text("final class LegacyFooManager {}\n", encoding="utf-8")
        run_git(repo, "add", "OldHelper.swift")
        run_git(repo, "commit", "-m", "feat(core): add LegacyFooManager")
        pushed_sha = run_git(repo, "rev-parse", "HEAD")
        run_git(repo, "push", "origin", "feat/demo")

        # Commit 2 deletes OldHelper.swift and LegacyFooManager, replacing with NewService.swift.
        (repo / "OldHelper.swift").unlink()
        (repo / "NewService.swift").write_text("final class NewBarService {}\n", encoding="utf-8")
        run_git(repo, "add", "-A")
        run_git(repo, "commit", "-m", "refactor(core): replace LegacyFooManager with NewBarService")
        local_head_sha = run_git(repo, "rev-parse", "HEAD")

        remote_body = (
            "## 背景 / Context\n\n"
            "Introduce service layer.\n\n"
            "## 变更内容 / Changes\n\n"
            "- Added `LegacyFooManager` in `OldHelper.swift`.\n\n"
            "## 关联 Issue / Linked Issues\n\n"
            "- #42 — Parent feature\n\n"
            "## 验证 / Verification\n\n"
            "- Ran 5 tests.\n\n"
            "> Maintainer note: keep remaining screenshot only.\n\n"
            "## 截图 / Screenshots\n\n"
            "![Kept](<https://github.com/user-attachments/assets/kept-only>)\n"
        )
        pr_obj = {
            "number": 7,
            "url": "https://github.com/acme/project/pull/7",
            "state": "OPEN",
            "baseRefName": "main",
            "baseRefOid": self.base_sha,
            "headRefName": "feat/demo",
            "headRefOid": pushed_sha,
            "title": "feat(core): add LegacyFooManager",
            "body": remote_body,
            "updatedAt": "2026-12-11T08:00:00Z",
            "isDraft": False,
            "isCrossRepository": False,
            "closingIssuesReferences": [],
            "headRepository": {"name": "project"},
            "headRepositoryOwner": {"login": "acme"},
            "commits": [
                {"oid": self.head_sha, "messageHeadline": "feat(cli): change a"},
                {"oid": pushed_sha, "messageHeadline": "feat(core): add LegacyFooManager"},
            ],
            "files": [
                {"path": "a.txt", "additions": 1, "deletions": 1, "changeType": "MODIFIED"},
                {"path": "OldHelper.swift", "additions": 1, "deletions": 0, "changeType": "ADDED"},
            ],
        }
        return repo, bare, pr_obj, pushed_sha, local_head_sha

    def test_inspect_detects_drift_and_apply_updates_losslessly_with_push_timestamp_shift(self) -> None:
        repo, bare, pr_obj, pushed_sha, local_head_sha = self._setup_refactored_pr_repo()
        fake_info = submit_pr.RepositoryInfo("acme/project", "main", False, None, "WRITE")
        gh_calls: list[list[str]] = []
        edit_calls: list[list[str]] = []
        stale_view_polls = [True]  # Simulate one transient stale headRefOid poll right after push.

        def fake_inspect_remotes(root: Path):
            return {"origin": "acme/project"}, {"origin": "acme/project"}, {"origin": str(bare)}

        def fake_gh_json(cmd: list[str], *, cwd: Path) -> object:
            gh_calls.append(list(cmd))
            if cmd[:3] == ["gh", "pr", "list"]:
                return [dict(pr_obj)]
            if cmd[:3] == ["gh", "pr", "view"]:
                res = dict(pr_obj)
                if res["headRefOid"] == local_head_sha and stale_view_polls and stale_view_polls.pop(0):
                    # First poll after push still sees old headRefOid briefly.
                    res["headRefOid"] = pushed_sha
                return res
            raise AssertionError(f"unexpected run_json: {cmd}")

        def fake_run(cmd: list[str], *, cwd: Path, check: bool = True) -> subprocess.CompletedProcess[str]:
            if cmd[:2] == ["git", "push"]:
                res = subprocess.run(list(cmd), cwd=cwd, check=False, capture_output=True, text=True)
                if res.returncode == 0:
                    pr_obj["headRefOid"] = local_head_sha
                    pr_obj["updatedAt"] = "2026-12-11T08:05:00Z"  # GitHub synchronize bumps updatedAt!
                    pr_obj["commits"].append({"oid": local_head_sha, "messageHeadline": "refactor(core): replace LegacyFooManager with NewBarService"})
                if check and res.returncode != 0:
                    raise submit_pr.SubmitPRError(res.stderr)
                return res
            if cmd[:3] == ["gh", "pr", "edit"]:
                edit_calls.append(list(cmd))
                if "--title" in cmd:
                    pr_obj["title"] = cmd[cmd.index("--title") + 1]
                if "--body-file" in cmd:
                    pr_obj["body"] = Path(cmd[cmd.index("--body-file") + 1]).read_text(encoding="utf-8")
                pr_obj["updatedAt"] = "2026-12-11T08:05:05Z"
                return subprocess.CompletedProcess(cmd, 0, pr_obj["url"] + "\n", "")
            res = subprocess.run(list(cmd), cwd=cwd, check=False, capture_output=True, text=True)
            if check and res.returncode != 0:
                raise submit_pr.SubmitPRError(res.stderr)
            return res

        with (
            patch.object(submit_pr, "POLL_DELAY_SECONDS", 0),
            patch.object(submit_pr, "inspect_remotes", side_effect=fake_inspect_remotes),
            patch.object(submit_pr, "github_repo_info", return_value=fake_info),
            patch.object(submit_pr, "run_json", side_effect=fake_gh_json),
            patch.object(submit_pr, "run_command", side_effect=fake_run),
        ):
            inspected = submit_pr.inspect_command(make_args(command="inspect"), repo)
            self.assertTrue(inspected["has_open_pr"])
            self.assertTrue(any(c[:3] == ["gh", "pr", "view"] for c in gh_calls))
            signals = inspected["drift_signals"]
            self.assertTrue(signals["head_changed"])
            self.assertEqual([c["hash"] for c in signals["new_local_commits"]], [local_head_sha])
            self.assertIn("OldHelper.swift", signals["removed_files_vs_remote"])
            stale_tokens = {(item["token"], item["reason"]) for item in signals["stale_reference_candidates"]}
            self.assertIn(("OldHelper.swift", "deleted_or_missing_path"), stale_tokens)
            self.assertIn(("LegacyFooManager", "deleted_in_diff_and_absent_in_head"), stale_tokens)

            # Even when GitHub files list hits >= 100 entries (truncated), remote_head_oid..HEAD still catches OldHelper.swift.
            saved_files = list(pr_obj["files"])
            pr_obj["files"] = saved_files + [{"path": f"extra_{i}.txt", "additions": 1, "deletions": 0, "changeType": "ADDED"} for i in range(100)]
            inspected_trunc = submit_pr.inspect_command(make_args(command="inspect"), repo)
            pr_obj["files"] = saved_files
            self.assertTrue(inspected_trunc["drift_signals"]["remote_files_truncated"])
            trunc_stale = {(item["token"], item["reason"]) for item in inspected_trunc["drift_signals"]["stale_reference_candidates"]}
            self.assertIn(("OldHelper.swift", "deleted_or_missing_path"), trunc_stale)

            plan_args = make_update_args(
                command="plan",
                title="refactor(core): replace LegacyFooManager with NewBarService",
                changes="- Implemented `NewBarService` in `NewService.swift`.",
                replace_in=[["verification", "- Ran 5 tests.", "- Ran 12 tests."]],
                expected_pr_updated_at=inspected["remote_pr"]["updatedAt"],
                expected_pr_body_sha256=inspected["remote_pr"]["body_sha256"],
            )
            plan = submit_pr.plan_command(plan_args, repo)
            self.assertTrue(plan["has_substantive_drift"])
            self.assertTrue(plan["has_title_drift"])
            self.assertTrue(plan["has_body_drift"])
            self.assertEqual(plan["updated_sections"], ["changes", "verification"])
            self.assertIn("-Added `LegacyFooManager`".replace("-", "- "), plan["body_diff"])
            self.assertIn("kept-only", plan["body"])
            self.assertIn("> Maintainer note: keep remaining screenshot only.", plan["body"])
            self.assertEqual(plan["proposed_drift_signals"]["stale_reference_candidates"], [])

            # Stale unbackticked reference in Linked Issues or missing baseRefOid blocks push unless resolved/allowed.
            stale_plan = submit_pr.plan_command(make_update_args(
                command="plan",
                changes="- Implemented `NewBarService` in `NewService.swift`.",
                issue=["#42 Tracks OldHelper.swift cleanup"],
            ), repo)
            self.assertEqual(stale_plan["proposed_drift_signals"]["stale_reference_candidates"][0]["section"], "issues")
            with self.assertRaises(submit_pr.SubmitPRError) as stale_err:
                submit_pr.apply_command(make_update_args(
                    command="apply",
                    changes="- Implemented `NewBarService` in `NewService.swift`.",
                    issue=["#42 Tracks OldHelper.swift cleanup"],
                    expected_head_sha=stale_plan["expected_head_sha"],
                    expected_base_sha=stale_plan["expected_base_sha"],
                    expected_pr_updated_at=stale_plan["expected_pr_updated_at"],
                    expected_pr_body_sha256=stale_plan["expected_pr_body_sha256"],
                ), repo)
            self.assertIn("OldHelper.swift", str(stale_err.exception))

            # Missing baseRefOid on gh pr view fails pre-push/pre-edit instead of passing silently.
            saved_base_oid = pr_obj.pop("baseRefOid")
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_command(make_update_args(
                    command="apply",
                    changes="- Implemented `NewBarService` in `NewService.swift`.",
                    expected_head_sha=plan["expected_head_sha"],
                    expected_base_sha=plan["expected_base_sha"],
                    expected_pr_updated_at=plan["expected_pr_updated_at"],
                    expected_pr_body_sha256=plan["expected_pr_body_sha256"],
                ), repo)
            pr_obj["baseRefOid"] = saved_base_oid

            # Closed PR after list-discovery is caught by _validate_pr_matches_context before pushing.
            pr_obj["state"] = "CLOSED"
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_command(make_update_args(
                    command="apply",
                    changes="- Implemented `NewBarService` in `NewService.swift`.",
                    expected_head_sha=plan["expected_head_sha"],
                    expected_base_sha=plan["expected_base_sha"],
                    expected_pr_updated_at=plan["expected_pr_updated_at"],
                    expected_pr_body_sha256=plan["expected_pr_body_sha256"],
                ), repo)
            pr_obj["state"] = "OPEN"

            apply_args = make_update_args(
                command="apply",
                title="refactor(core): replace LegacyFooManager with NewBarService",
                changes="- Implemented `NewBarService` in `NewService.swift`.",
                replace_in=[["verification", "- Ran 5 tests.", "- Ran 12 tests."]],
                expected_head_sha=plan["expected_head_sha"],
                expected_base_sha=plan["expected_base_sha"],
                expected_pr_updated_at=plan["expected_pr_updated_at"],
                expected_pr_body_sha256=plan["expected_pr_body_sha256"],
                expected_pr_title=plan["expected_pr_title"],
                expected_new_body_sha256=plan["expected_new_body_sha256"],
            )
            res = submit_pr.apply_command(apply_args, repo)
            self.assertEqual(res["pr_action"], "updated")
            self.assertEqual(res["push_action"], "updated")
            self.assertTrue(res["title_updated"])
            self.assertTrue(res["body_updated"])
            self.assertEqual(res["pr_verification"]["status"], "passed")
            self.assertEqual(len(edit_calls), 1)
            self.assertIn("--body-file", edit_calls[0])
            self.assertIn("--title", edit_calls[0])

    def test_no_drift_pushes_only_and_concurrent_edits_abort(self) -> None:
        repo, bare = self.copy_repo()
        run_git(repo, "push", "origin", "feat/demo")
        (repo / "NewService.swift").write_text("final class NewBarService {}\n", encoding="utf-8")
        run_git(repo, "add", "NewService.swift")
        run_git(repo, "commit", "-m", "feat(core): add NewBarService")
        pr_body = (
            "## 背景 / Context\n\nIntroduce service layer.\n\n"
            "## 变更内容 / Changes\n\n- Implemented `NewBarService` in `NewService.swift`.\n\n"
            "## 验证 / Verification\n\n- Unit tests passed.\n\n"
            "## 截图 / Screenshots\n\n![Kept](<https://github.com/user-attachments/assets/kept-only>)\n"
        )
        pr_obj = {
            "number": 7, "url": "https://github.com/acme/project/pull/7", "state": "OPEN",
            "baseRefName": "main", "baseRefOid": self.base_sha, "headRefName": "feat/demo", "headRefOid": self.head_sha,
            "title": "feat(core): add NewBarService", "body": pr_body, "updatedAt": "2026-12-11T08:00:00Z",
            "isDraft": True, "isCrossRepository": False, "closingIssuesReferences": [],
            "headRepository": {"name": "project"}, "headRepositoryOwner": {"login": "acme"},
            "commits": [{"oid": self.head_sha, "messageHeadline": "feat(cli): change a"}],
            "files": [{"path": "a.txt", "additions": 1, "deletions": 1, "changeType": "MODIFIED"}],
        }
        fake_info = submit_pr.RepositoryInfo("acme/project", "main", False, None, "WRITE")
        edit_calls: list[list[str]] = []
        mutate_body_during_push = [False]
        mutate_base_during_push = [False]
        arm_view_error_on_push = [False]
        fail_view_now = [False]

        def fake_inspect_remotes(root: Path):
            return {"origin": "acme/project"}, {"origin": "acme/project"}, {"origin": str(bare)}

        def fake_gh_json(cmd: list[str], *, cwd: Path) -> object:
            if cmd[:3] == ["gh", "pr", "list"]:
                return [dict(pr_obj)]
            if cmd[:3] == ["gh", "pr", "view"]:
                if fail_view_now[0]:
                    raise submit_pr.SubmitPRError("simulated gh pr view timeout")
                return dict(pr_obj)
            raise AssertionError(f"unexpected run_json: {cmd}")

        def fake_run(cmd: list[str], *, cwd: Path, check: bool = True) -> subprocess.CompletedProcess[str]:
            if cmd[:2] == ["git", "push"]:
                res = subprocess.run(list(cmd), cwd=cwd, check=False, capture_output=True, text=True)
                if res.returncode == 0:
                    pr_obj["headRefOid"] = cmd[-1].split(":", 1)[0]
                    pr_obj["updatedAt"] = "2026-12-11T09:00:00Z"
                    if mutate_body_during_push[0]:
                        pr_obj["body"] += "\n"  # Even trailing blank line change aborts concurrent edit!
                    if mutate_base_during_push[0]:
                        pr_obj["baseRefOid"] = "deadbeef" * 5
                    if arm_view_error_on_push[0]:
                        fail_view_now[0] = True
                if check and res.returncode != 0:
                    raise submit_pr.SubmitPRError(res.stderr)
                return res
            if cmd[:3] == ["gh", "pr", "edit"]:
                edit_calls.append(list(cmd))
                return subprocess.CompletedProcess(cmd, 0, pr_obj["url"] + "\n", "")
            res = subprocess.run(list(cmd), cwd=cwd, check=False, capture_output=True, text=True)
            if check and res.returncode != 0:
                raise submit_pr.SubmitPRError(res.stderr)
            return res

        with (
            patch.object(submit_pr, "POLL_DELAY_SECONDS", 0),
            patch.object(submit_pr, "inspect_remotes", side_effect=fake_inspect_remotes),
            patch.object(submit_pr, "github_repo_info", return_value=fake_info),
            patch.object(submit_pr, "run_json", side_effect=fake_gh_json),
            patch.object(submit_pr, "run_command", side_effect=fake_run),
        ):
            # 0. Non-update apply refuses pushing new commits to an existing open PR at an older headRefOid.
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_command(make_args(
                    command="apply", title="feat(core): add NewBarService",
                    context="Introduce service layer.", changes="- Implemented `NewBarService` in `NewService.swift`.",
                    verification="- Unit tests passed.", draft=True,
                ), repo)

            # 1. Missing lock flags fail fast.
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_command(make_update_args(command="apply"), repo)

            # 2. No substantive drift -> pushes code only, skips gh pr edit, preserves draft.
            plan_noop = submit_pr.plan_command(make_update_args(command="plan"), repo)
            self.assertFalse(plan_noop["has_substantive_drift"])
            self.assertEqual(plan_noop["body_diff"], "")
            res_noop = submit_pr.apply_command(make_update_args(
                command="apply",
                expected_head_sha=plan_noop["expected_head_sha"],
                expected_base_sha=plan_noop["expected_base_sha"],
                expected_pr_updated_at=plan_noop["expected_pr_updated_at"],
                expected_pr_body_sha256=plan_noop["expected_pr_body_sha256"],
            ), repo)
            self.assertEqual(res_noop["pr_action"], "reused")
            self.assertEqual(res_noop["push_action"], "updated")
            self.assertFalse(res_noop["body_updated"])
            self.assertTrue(res_noop["draft"])
            self.assertEqual(edit_calls, [])

            # 3. Concurrent body edit (even trailing blank line) during push aborts BEFORE gh pr edit.
            (repo / "NewService.swift").write_text("final class NewBarService { let v = 2 }\n", encoding="utf-8")
            run_git(repo, "add", "NewService.swift")
            run_git(repo, "commit", "-m", "chore: bump v2")
            plan2 = submit_pr.plan_command(make_update_args(command="plan", changes="Bump v2."), repo)
            mutate_body_during_push[0] = True
            with self.assertRaises(submit_pr.SubmitPRError) as ctx_err:
                submit_pr.apply_command(make_update_args(
                    command="apply",
                    changes="Bump v2.",
                    expected_head_sha=plan2["expected_head_sha"],
                    expected_base_sha=plan2["expected_base_sha"],
                    expected_pr_updated_at=plan2["expected_pr_updated_at"],
                    expected_pr_body_sha256=plan2["expected_pr_body_sha256"],
                ), repo)
            self.assertIn("branch push updated", str(ctx_err.exception))
            self.assertIn("body changed concurrently", str(ctx_err.exception))
            self.assertEqual(edit_calls, [])

            # 4. Concurrent baseRefOid move during push aborts BEFORE gh pr edit.
            mutate_body_during_push[0] = False
            pr_obj["body"] = pr_body
            (repo / "NewService.swift").write_text("final class NewBarService { let v = 3 }\n", encoding="utf-8")
            run_git(repo, "add", "NewService.swift")
            run_git(repo, "commit", "-m", "chore: bump v3")
            plan_base = submit_pr.plan_command(make_update_args(command="plan", changes="Bump v3."), repo)
            mutate_base_during_push[0] = True
            with self.assertRaises(submit_pr.SubmitPRError) as base_err:
                submit_pr.apply_command(make_update_args(
                    command="apply",
                    changes="Bump v3.",
                    expected_head_sha=plan_base["expected_head_sha"],
                    expected_base_sha=plan_base["expected_base_sha"],
                    expected_pr_updated_at=plan_base["expected_pr_updated_at"],
                    expected_pr_body_sha256=plan_base["expected_pr_body_sha256"],
                ), repo)
            self.assertIn("baseRefOid moved or missing", str(base_err.exception))
            self.assertEqual(edit_calls, [])

            # 5. When push_action == "reused" (already pushed), updatedAt drift still aborts edit!
            mutate_base_during_push[0] = False
            pr_obj["baseRefOid"] = self.base_sha
            plan3 = submit_pr.plan_command(make_update_args(command="plan", changes="Bump v3."), repo)
            pr_obj["updatedAt"] = "2026-12-11T09:30:00Z"  # Concurrent comment/label bump.
            with self.assertRaises(submit_pr.SubmitPRError):
                submit_pr.apply_command(make_update_args(
                    command="apply",
                    changes="Bump v3.",
                    expected_head_sha=plan3["expected_head_sha"],
                    expected_base_sha=plan3["expected_base_sha"],
                    expected_pr_updated_at=plan3["expected_pr_updated_at"],
                    expected_pr_body_sha256=plan3["expected_pr_body_sha256"],
                ), repo)

            # 6. Post-push gh pr view failure wraps push_action recovery context.
            (repo / "NewService.swift").write_text("final class NewBarService { let v = 4 }\n", encoding="utf-8")
            run_git(repo, "add", "NewService.swift")
            run_git(repo, "commit", "-m", "chore: bump v4")
            plan4 = submit_pr.plan_command(make_update_args(command="plan", changes="Bump v4."), repo)
            arm_view_error_on_push[0] = True
            with self.assertRaises(submit_pr.SubmitPRError) as view_err:
                submit_pr.apply_command(make_update_args(
                    command="apply",
                    changes="Bump v4.",
                    expected_head_sha=plan4["expected_head_sha"],
                    expected_base_sha=plan4["expected_base_sha"],
                    expected_pr_updated_at=plan4["expected_pr_updated_at"],
                    expected_pr_body_sha256=plan4["expected_pr_body_sha256"],
                ), repo)
            self.assertIn("branch push updated", str(view_err.exception))
            self.assertIn("simulated gh pr view timeout", str(view_err.exception))
            self.assertEqual(edit_calls, [])

    def test_non_default_base_discovery_and_detached_inspect_suffix_fallback(self) -> None:
        repo, bare = self.copy_repo()
        # Create a non-default base branch `dev` on origin while repo default branch remains `main`.
        run_git(repo, "checkout", "-b", "dev", self.base_sha)
        (repo / "dev.txt").write_text("dev base\n", encoding="utf-8")
        run_git(repo, "add", "dev.txt")
        run_git(repo, "commit", "-m", "chore: dev base")
        dev_sha = run_git(repo, "rev-parse", "HEAD")
        run_git(repo, "push", "origin", "dev")
        run_git(repo, "update-ref", "refs/remotes/origin/dev", dev_sha)

        run_git(repo, "checkout", "-b", "feat/for-dev", dev_sha)
        (repo / "feature.txt").write_text("v1\n", encoding="utf-8")
        run_git(repo, "add", "feature.txt")
        run_git(repo, "commit", "-m", "feat: target dev")
        pushed_sha = run_git(repo, "rev-parse", "HEAD")
        run_git(repo, "push", "origin", "feat/for-dev")

        (repo / "feature.txt").write_text("v2\n", encoding="utf-8")
        run_git(repo, "add", "feature.txt")
        run_git(repo, "commit", "-m", "feat: v2 for dev")
        new_sha = run_git(repo, "rev-parse", "HEAD")

        pr_obj = {
            "number": 15, "url": "https://github.com/acme/project/pull/15", "state": "OPEN",
            "baseRefName": "dev", "baseRefOid": dev_sha, "headRefName": "feat/for-dev", "headRefOid": pushed_sha,
            "title": "feat: target dev",
            "body": "## 背景 / Context\n\nTarget dev.\n\n## 变更内容 / Changes\n\nOld.\n\n## 验证 / Verification\n\nOk.\n\n## 截图 / Screenshots\n\nN/A\n",
            "updatedAt": "2026-12-11T11:00:00Z", "isDraft": False, "isCrossRepository": False,
            "closingIssuesReferences": [], "headRepository": {"name": "project"}, "headRepositoryOwner": {"login": "acme"},
            "commits": [{"oid": pushed_sha, "messageHeadline": "feat: target dev"}],
            "files": [{"path": "feature.txt", "additions": 1, "deletions": 0, "changeType": "ADDED"}],
        }
        fake_info = submit_pr.RepositoryInfo("acme/project", "main", False, None, "WRITE")
        open_prs_ref = [pr_obj]

        def fake_inspect_remotes(root: Path):
            return {"origin": "acme/project"}, {"origin": "acme/project"}, {"origin": str(bare)}

        def fake_gh_json(cmd: list[str], *, cwd: Path) -> object:
            if cmd[:3] == ["gh", "pr", "list"]:
                return [dict(p) for p in open_prs_ref]
            if cmd[:3] == ["gh", "pr", "view"]:
                return dict(open_prs_ref[0])
            raise AssertionError(f"unexpected run_json: {cmd}")

        def fake_run(cmd: list[str], *, cwd: Path, check: bool = True) -> subprocess.CompletedProcess[str]:
            if cmd[:2] == ["git", "push"]:
                res = subprocess.run(list(cmd), cwd=cwd, check=False, capture_output=True, text=True)
                if res.returncode == 0:
                    pr_obj["headRefOid"] = cmd[-1].split(":", 1)[0]
                    pr_obj["updatedAt"] = "2026-12-11T11:02:00Z"
                return res
            if cmd[:3] == ["gh", "pr", "edit"]:
                pr_obj["body"] = Path(cmd[cmd.index("--body-file") + 1]).read_text(encoding="utf-8")
                return subprocess.CompletedProcess(cmd, 0, pr_obj["url"] + "\n", "")
            return subprocess.run(list(cmd), cwd=cwd, check=False, capture_output=True, text=True)

        with (
            patch.object(submit_pr, "POLL_DELAY_SECONDS", 0),
            patch.object(submit_pr, "inspect_remotes", side_effect=fake_inspect_remotes),
            patch.object(submit_pr, "github_repo_info", return_value=fake_info),
            patch.object(submit_pr, "run_json", side_effect=fake_gh_json),
            patch.object(submit_pr, "run_command", side_effect=fake_run),
        ):
            # Ordinary apply (with or without explicit --base main) must detect the open PR targeting `dev` at older headRefOid!
            for extra_base in (None, "main"):
                with self.assertRaises(submit_pr.SubmitPRError):
                    submit_pr.apply_command(make_args(
                        command="apply", base=extra_base, title="feat: duplicate on main",
                        context="C", changes="X", verification="V",
                    ), repo)

            # Omitting --base still finds open PR targeting `dev`!
            insp = submit_pr.inspect_command(make_args(command="inspect"), repo)
            self.assertTrue(insp["has_open_pr"])
            self.assertEqual(insp["base"], "dev")
            self.assertEqual(insp["base_sha"], dev_sha)

            uplan = submit_pr.plan_command(make_update_args(command="plan", changes="Updated v2."), repo)
            self.assertEqual(uplan["base"], "dev")
            res = submit_pr.apply_command(make_update_args(
                command="apply", changes="Updated v2.",
                expected_head_sha=uplan["expected_head_sha"],
                expected_base_sha=uplan["expected_base_sha"],
                expected_pr_updated_at=uplan["expected_pr_updated_at"],
                expected_pr_body_sha256=uplan["expected_pr_body_sha256"],
            ), repo)
            self.assertEqual(res["base"], "dev")
            self.assertEqual(res["head_sha"], new_sha)

            # Detached HEAD with a diverged local branch and NO open PR falls back to -2 in inspect.
            open_prs_ref.clear()
            run_git(repo, "checkout", "main")
            run_git(repo, "checkout", "--detach", self.head_sha)
            # `feat/for-dev` is on `dev` history (diverged from `main` / `self.head_sha`), and has no open PR.
            insp_det = submit_pr.inspect_command(make_args(command="inspect", head_branch="feat/for-dev"), repo)
            self.assertFalse(insp_det["has_open_pr"])
            self.assertEqual(insp_det["head_branch"], "feat/for-dev-2")
            self.assertEqual(insp_det["planned_branch_action"], "would-create")

    def test_pr_flag_locks_detached_branch_and_body_file_detects_disk_edit(self) -> None:
        repo, bare, pr_obj, pushed_sha, local_head_sha = self._setup_refactored_pr_repo()
        fake_info = submit_pr.RepositoryInfo("acme/project", "main", False, None, "WRITE")
        run_git(repo, "checkout", "--detach", "HEAD")
        sibling_pr: list[dict[str, object]] = []
        extra_list_items: list[dict[str, object]] = []
        rest_target_page = [1]
        push_calls: list[list[str]] = []

        def fake_inspect_remotes(root: Path):
            return {"origin": "acme/project"}, {"origin": "acme/project"}, {"origin": str(bare)}

        def fake_gh_json(cmd: list[str], *, cwd: Path) -> object:
            if cmd[:3] == ["gh", "pr", "list"]:
                base_val = cmd[cmd.index("--base") + 1] if "--base" in cmd else None
                return [dict(p) for p in [*extra_list_items, pr_obj, *sibling_pr] if base_val is None or p["baseRefName"] == base_val]
            if cmd[:4] == ["gh", "api", "-X", "GET"] and "pulls" in cmd[4]:
                page_arg = next((c for c in cmd if c.startswith("page=")), "page=1")
                page_num = int(page_arg.split("=", 1)[1])
                base_arg = next((c.split("=", 1)[1] for c in cmd if c.startswith("base=")), None)
                if page_num < rest_target_page[0]:
                    return [
                        {"number": 900 + i, "base": {"ref": "main"}, "head": {"sha": "dead", "repo": {"full_name": f"fork{i}/project"}}}
                        for i in range(100)
                    ]
                return [
                    {
                        "number": p["number"],
                        "base": {"ref": p["baseRefName"]},
                        "head": {"sha": p["headRefOid"], "repo": {"full_name": "acme/project"}},
                    }
                    for p in [pr_obj, *sibling_pr]
                    if base_arg is None or p["baseRefName"] == base_arg
                ]
            if cmd[:3] == ["gh", "pr", "view"]:
                return dict(pr_obj)
            raise AssertionError(f"unexpected run_json: {cmd}")

        def fake_run(cmd: list[str], *, cwd: Path, check: bool = True) -> subprocess.CompletedProcess[str]:
            if cmd[:2] == ["git", "push"]:
                push_calls.append(list(cmd))
                res = subprocess.run(list(cmd), cwd=cwd, check=False, capture_output=True, text=True)
                if res.returncode == 0:
                    pr_obj["headRefOid"] = local_head_sha
                return res
            if cmd[:3] == ["gh", "pr", "edit"]:
                pr_obj["body"] = Path(cmd[cmd.index("--body-file") + 1]).read_text(encoding="utf-8")
                return subprocess.CompletedProcess(cmd, 0, pr_obj["url"] + "\n", "")
            return subprocess.run(list(cmd), cwd=cwd, check=False, capture_output=True, text=True)

        with (
            patch.object(submit_pr, "POLL_DELAY_SECONDS", 0),
            patch.object(submit_pr, "inspect_remotes", side_effect=fake_inspect_remotes),
            patch.object(submit_pr, "github_repo_info", return_value=fake_info),
            patch.object(submit_pr, "run_json", side_effect=fake_gh_json),
            patch.object(submit_pr, "run_command", side_effect=fake_run),
        ):
            with tempfile.TemporaryDirectory() as tmp:
                body_path = Path(tmp) / "edited.md"
                updated_body = (
                    pr_obj["body"]
                    .replace("- Added `LegacyFooManager` in `OldHelper.swift`.", "- Implemented `NewBarService` in `NewService.swift`.")
                    .replace("- Ran 5 tests.", "- Ran 9 tests.")
                )
                body_path.write_text(updated_body, encoding="utf-8")
                plan = submit_pr.plan_command(make_update_args(command="plan", pr=7, body_file=str(body_path)), repo)
                self.assertEqual(plan["head_branch"], "feat/demo")

                # Mutating --body-file after preview must be caught!
                body_path.write_text("Sneaky rewrite\n", encoding="utf-8")
                with self.assertRaises(submit_pr.SubmitPRError):
                    submit_pr.apply_command(make_update_args(
                        command="apply",
                        pr=7,
                        body_file=str(body_path),
                        expected_head_sha=plan["expected_head_sha"],
                        expected_base_sha=plan["expected_base_sha"],
                        expected_pr_updated_at=plan["expected_pr_updated_at"],
                        expected_pr_body_sha256=plan["expected_pr_body_sha256"],
                        expected_new_body_sha256=plan["expected_new_body_sha256"],
                    ), repo)

                # Restore reviewed body; sibling PR #8 at an older headRefOid blocks push even with --pr 7 --base main!
                body_path.write_text(updated_body, encoding="utf-8")
                sibling_pr.append({
                    "number": 8, "url": "https://github.com/acme/project/pull/8", "state": "OPEN",
                    "baseRefName": "release", "headRefName": "feat/demo", "headRefOid": pushed_sha,
                    "title": "feat: backport", "body": "", "isDraft": False, "isCrossRepository": False,
                    "closingIssuesReferences": [], "headRepository": {"name": "project"}, "headRepositoryOwner": {"login": "acme"},
                })
                with self.assertRaises(submit_pr.SubmitPRError) as sib_err:
                    submit_pr.apply_command(make_update_args(
                        command="apply",
                        pr=7,
                        base="main",
                        body_file=str(body_path),
                        expected_head_sha=plan["expected_head_sha"],
                        expected_base_sha=plan["expected_base_sha"],
                        expected_pr_updated_at=plan["expected_pr_updated_at"],
                        expected_pr_body_sha256=plan["expected_pr_body_sha256"],
                        expected_new_body_sha256=plan["expected_new_body_sha256"],
                    ), repo)
                self.assertIn("PR #8", str(sib_err.exception))
                self.assertEqual(push_calls, [])

                # Even when gh pr list caps at 100 fork PRs, REST pagination catches sibling PR #8 on page 2!
                extra_list_items.extend(
                    {
                        "number": 900 + i, "baseRefName": "main", "headRefName": "feat/demo", "headRefOid": "dead",
                        "isCrossRepository": False, "headRepository": {"name": "project"}, "headRepositoryOwner": {"login": f"fork{i}"},
                    }
                    for i in range(100)
                )
                rest_target_page[0] = 2
                with self.assertRaises(submit_pr.SubmitPRError) as sib_err_p2:
                    submit_pr.apply_command(make_update_args(
                        command="apply",
                        pr=7,
                        base="main",
                        body_file=str(body_path),
                        expected_head_sha=plan["expected_head_sha"],
                        expected_base_sha=plan["expected_base_sha"],
                        expected_pr_updated_at=plan["expected_pr_updated_at"],
                        expected_pr_body_sha256=plan["expected_pr_body_sha256"],
                        expected_new_body_sha256=plan["expected_new_body_sha256"],
                    ), repo)
                self.assertIn("PR #8", str(sib_err_p2.exception))
                self.assertEqual(push_calls, [])
                extra_list_items.clear()
                rest_target_page[0] = 1

                # A duplicate same-base PR already at local_head_sha also blocks update!
                sibling_pr[:] = [{
                    "number": 9, "url": "https://github.com/acme/project/pull/9", "state": "OPEN",
                    "baseRefName": "main", "headRefName": "feat/demo", "headRefOid": local_head_sha,
                    "title": "feat: dup", "body": "", "isDraft": False, "isCrossRepository": False,
                    "closingIssuesReferences": [], "headRepository": {"name": "project"}, "headRepositoryOwner": {"login": "acme"},
                }]
                with self.assertRaises(submit_pr.SubmitPRError) as dup_err:
                    submit_pr.apply_command(make_update_args(
                        command="apply",
                        pr=7,
                        base="main",
                        body_file=str(body_path),
                        expected_head_sha=plan["expected_head_sha"],
                        expected_base_sha=plan["expected_base_sha"],
                        expected_pr_updated_at=plan["expected_pr_updated_at"],
                        expected_pr_body_sha256=plan["expected_pr_body_sha256"],
                        expected_new_body_sha256=plan["expected_new_body_sha256"],
                    ), repo)
                self.assertIn("multiple open PRs", str(dup_err.exception))
                self.assertEqual(push_calls, [])
                sibling_pr.clear()

                # Without a stale sibling PR, apply succeeds cleanly without switching detached checkout.
                res = submit_pr.apply_command(make_update_args(
                    command="apply",
                    pr=7,
                    body_file=str(body_path),
                    expected_head_sha=plan["expected_head_sha"],
                    expected_base_sha=plan["expected_base_sha"],
                    expected_pr_updated_at=plan["expected_pr_updated_at"],
                    expected_pr_body_sha256=plan["expected_pr_body_sha256"],
                    expected_new_body_sha256=plan["expected_new_body_sha256"],
                ), repo)
                self.assertEqual(res["pr_action"], "updated")
                self.assertEqual(run_git(repo, "branch", "--show-current"), "")


class SubprocessUpdateE2ETests(SeededRepoMixin, unittest.TestCase):
    def test_cli_inspect_plan_apply_update_existing(self) -> None:
        repo, bare = self.copy_repo()
        run_git(repo, "remote", "set-url", "origin", "https://github.com/acme/project.git")
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "pr.json"
            fake_bin = Path(tmp) / "bin"
            fake_bin.mkdir()
            state_path.write_text(json.dumps({
                "number": 9,
                "url": "https://github.com/acme/project/pull/9",
                "state": "OPEN",
                "baseRefName": "main",
                "baseRefOid": self.base_sha,
                "headRefName": "feat/demo",
                "headRefOid": self.head_sha,
                "title": "feat(cli): add lean pr submission",
                "body": "## 背景 / Context\n\nCtx.\n\n## 变更内容 / Changes\n\nOld.\n\n## 验证 / Verification\n\n- Passed.\n\n## 截图 / Screenshots\n\n![Keep](<https://example.com/keep.png>)\n",
                "updatedAt": "2026-12-11T10:00:00Z",
                "isDraft": False,
                "isCrossRepository": False,
                "closingIssuesReferences": [],
                "headRepository": {"name": "project"},
                "headRepositoryOwner": {"login": "acme"},
                "commits": [{"oid": self.head_sha, "messageHeadline": "feat(cli): change a"}],
                "files": [{"path": "a.txt", "additions": 1, "deletions": 1, "changeType": "MODIFIED"}],
            }), encoding="utf-8")

            fake_gh = fake_bin / "gh"
            fake_gh.write_text(f"""#!{sys.executable}
import json, sys
from pathlib import Path
state_p = Path({str(state_path)!r})
args = sys.argv[1:]
if args[:2] == ["repo", "view"]:
    print(json.dumps({{"nameWithOwner":"acme/project","defaultBranchRef":{{"name":"main"}},"isFork":False,"parent":None,"viewerPermission":"WRITE"}}))
elif args[:2] == ["pr", "list"]:
    print(json.dumps([json.loads(state_p.read_text())]))
elif args[:2] == ["pr", "view"]:
    print(state_p.read_text())
elif args[:2] == ["pr", "edit"]:
    data = json.loads(state_p.read_text())
    if "--body-file" in args:
        data["body"] = Path(args[args.index("--body-file") + 1]).read_text(encoding="utf-8")
    if "--title" in args:
        data["title"] = args[args.index("--title") + 1]
    data["updatedAt"] = "2026-12-11T10:05:00Z"
    state_p.write_text(json.dumps(data))
    print(data["url"])
else:
    raise SystemExit(f"unexpected gh: {{args}}")
""", encoding="utf-8")
            fake_gh.chmod(0o755)

            run_git(repo, "push", str(bare), "feat/demo")
            (repo / "a.txt").write_text("changed v2\n", encoding="utf-8")
            run_git(repo, "add", "a.txt")
            run_git(repo, "commit", "-m", "feat(cli): change a v2")
            new_sha = run_git(repo, "rev-parse", "HEAD")

            # Use a tiny git shim in fake_bin so `git remote -v` sees github.com while `push`/`ls-remote` hit local bare repo.
            real_git = shutil.which("git")
            assert real_git is not None
            fake_git = fake_bin / "git"
            fake_git.write_text(f"""#!{sys.executable}
import json, subprocess, sys
from pathlib import Path
real_git = {real_git!r}
bare = {str(bare)!r}
state_p = Path({str(state_path)!r})
args = sys.argv[1:]
exec_args = ["-c", f"url.{{bare}}.insteadOf=https://github.com/acme/project.git", *args] if args and args[0] in ("fetch", "push", "ls-remote") else args
res = subprocess.run([real_git, *exec_args], check=False)
if res.returncode == 0 and args and args[0] == "push":
    data = json.loads(state_p.read_text())
    data["headRefOid"] = args[-1].split(":", 1)[0]
    data["updatedAt"] = "2026-12-11T10:02:00Z"
    state_p.write_text(json.dumps(data))
raise SystemExit(res.returncode)
""", encoding="utf-8")
            fake_git.chmod(0o755)

            env = {
                **os.environ,
                "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
                "GIT_TERMINAL_PROMPT": "0",
            }

            def run_cli(*cli_args: str) -> dict:
                res = subprocess.run(
                    [sys.executable, str(SCRIPT_PATH), *cli_args, "--repo-root", str(repo)],
                    env=env, capture_output=True, text=True, check=False,
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                return json.loads(res.stdout)

            pre = run_cli("preflight")
            self.assertEqual(pre["status"], "passed")

            insp = run_cli("inspect")
            self.assertTrue(insp["has_open_pr"])
            self.assertEqual(insp["remote_pr"]["number"], 9)

            plan = run_cli(
                "plan", "--update-existing", "--changes", "New v2.",
                "--expected-pr-updated-at", insp["remote_pr"]["updatedAt"],
                "--expected-pr-body-sha256", insp["remote_pr"]["body_sha256"],
            )
            self.assertTrue(plan["has_body_drift"])
            self.assertIn("https://example.com/keep.png", plan["body"])

            applied = run_cli(
                "apply", "--update-existing", "--changes", "New v2.",
                "--expected-head-sha", plan["expected_head_sha"],
                "--expected-base-sha", plan["expected_base_sha"],
                "--expected-pr-updated-at", plan["expected_pr_updated_at"],
                "--expected-pr-body-sha256", plan["expected_pr_body_sha256"],
                "--expected-new-body-sha256", plan["expected_new_body_sha256"],
            )
            self.assertEqual(applied["pr_action"], "updated")
            self.assertEqual(applied["push_action"], "updated")
            self.assertEqual(applied["head_sha"], new_sha)
            self.assertEqual(applied["pr_verification"]["status"], "passed")
            final_pr = json.loads(state_path.read_text())
            self.assertEqual(final_pr["headRefOid"], new_sha)
            self.assertIn("https://example.com/keep.png", final_pr["body"])


if __name__ == "__main__":
    unittest.main()
