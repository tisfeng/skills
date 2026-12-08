from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
VALIDATOR_PATH = REPOSITORY_ROOT / "scripts" / "validate-skills.py"
SPEC = importlib.util.spec_from_file_location("validate_skills", VALIDATOR_PATH)
assert SPEC is not None and SPEC.loader is not None
validate_skills = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = validate_skills
SPEC.loader.exec_module(validate_skills)


class FrontmatterValidationTests(unittest.TestCase):
    def validate(self, frontmatter: str, directory: str = "sample-skill") -> list[str]:
        return validate_skills.validate_frontmatter(
            frontmatter,
            directory,
            f"skills/{directory}/SKILL.md",
        )

    def test_accepts_required_fields(self) -> None:
        self.assertEqual(
            self.validate(
                "name: sample-skill\n"
                "description: Handle representative tasks when requested."
            ),
            [],
        )

    def test_rejects_invalid_required_fields(self) -> None:
        cases = {
            "missing name": (
                "description: Valid description.",
                "sample-skill",
                "missing name",
            ),
            "invalid name": (
                "name: sample--skill\ndescription: Valid description.",
                "sample--skill",
                "name must be 1-64",
            ),
            "long name": (
                f"name: {'a' * 65}\ndescription: Valid description.",
                "a" * 65,
                "name must be 1-64",
            ),
            "directory mismatch": (
                "name: another-skill\ndescription: Valid description.",
                "sample-skill",
                "name does not match directory",
            ),
            "missing description": (
                "name: sample-skill",
                "sample-skill",
                "missing description",
            ),
            "empty description": (
                'name: sample-skill\ndescription: ""',
                "sample-skill",
                "description must not be empty",
            ),
            "block description": (
                "name: sample-skill\ndescription: >-",
                "sample-skill",
                "description must use a single-line scalar",
            ),
            "long description": (
                f"name: sample-skill\ndescription: {'x' * 1025}",
                "sample-skill",
                "description exceeds 1024 characters",
            ),
            "duplicate description": (
                "name: sample-skill\n"
                "description: First.\n"
                "description: Second.",
                "sample-skill",
                "duplicate description",
            ),
        }
        for label, (frontmatter, directory, expected_error) in cases.items():
            with self.subTest(case=label):
                self.assertTrue(
                    any(
                        expected_error in error
                        for error in self.validate(frontmatter, directory)
                    ),
                    label,
                )


class RepositoryValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name)
        (self.root / "skills" / "demo").mkdir(parents=True)
        (self.root / "docs" / "agents").mkdir(parents=True)

    def test_validates_markdown_anchors_and_skill_closure(self) -> None:
        doc = self.root / "docs" / "agents" / "guide.md"
        doc.write_text("# 标题 / Guide\n\n<a id=\"custom-anchor\"></a>\n", encoding="utf-8")
        entry = self.root / "AGENTS.md"
        entry.write_text(
            "[ok](docs/agents/guide.md#标题--guide)\n"
            "[custom](docs/agents/guide.md#custom-anchor)\n"
            "[missing](docs/agents/guide.md#no-such-anchor)\n"
            "`[ignored-inline](docs/agents/missing.md#bad)`\n"
            "```markdown\n[ignored-fenced](docs/agents/missing.md#bad)\n```\n"
            "````markdown\n```text\n# Fake Anchor\n[nested](docs/agents/missing.md)\n```\n````\n",
            encoding="utf-8",
        )
        histories_dir = self.root / "docs" / "histories"
        (histories_dir / "active").mkdir(parents=True)
        (histories_dir / "README.md").write_text("[broken](broken.md)\n", encoding="utf-8")
        (histories_dir / "active" / "2026-12-08-task.md").write_text("[broken-active](missing.md)\n", encoding="utf-8")
        errors = validate_skills.validate_current_doc_links(self.root)
        self.assertEqual(len(errors), 3, errors)
        self.assertTrue(any("missing anchor #no-such-anchor" in e for e in errors), errors)
        self.assertTrue(any("README.md:1: broken link broken.md" in e for e in errors), errors)
        self.assertTrue(any("2026-12-08-task.md:1: broken link missing.md" in e for e in errors), errors)
        self.assertNotIn(
            "fake-anchor",
            validate_skills.extract_markdown_anchors(entry),
        )

        skill_md = self.root / "skills" / "demo" / "SKILL.md"
        skill_md.write_text(
            "---\nname: demo\ndescription: Demo skill.\n---\n\n[escape](../../AGENTS.md)\n",
            encoding="utf-8",
        )
        skill_errors = validate_skills.validate_skill(
            self.root / "skills" / "demo",
            repository_root=self.root,
            skills_root=self.root / "skills",
        )
        self.assertTrue(any("link escapes allowed root" in item for item in skill_errors), skill_errors)

    def test_validates_plan_history_names_and_hygiene(self) -> None:
        histories_dir = self.root / "docs" / "histories"
        active = histories_dir / "active"
        archived_ok = histories_dir / "2026-12"
        archived_wrong = histories_dir / "2026-11"
        archived_nested = histories_dir / "extra" / "2026-12"
        active.mkdir(parents=True)
        archived_ok.mkdir(parents=True)
        archived_wrong.mkdir(parents=True)
        archived_nested.mkdir(parents=True)

        (active / "2026-12-07-valid-plan.md").write_text("# ok\nlocal /Users/alice/active\n", encoding="utf-8")
        (active / "Bad_Name.md").write_text("# bad\n", encoding="utf-8")
        (histories_dir / "2026-12-07-root.md").write_text("# bad root\n", encoding="utf-8")
        (archived_ok / "2026-12-07-ok.md").write_text("# ok\narchived /Users/alice/exempt\n", encoding="utf-8")
        (archived_wrong / "2026-12-07-wrong-month.md").write_text("# bad\n", encoding="utf-8")
        (archived_nested / "2026-12-07-nested.md").write_text("# bad nested\n", encoding="utf-8")
        path_errors = validate_skills.validate_plan_and_history_paths(self.root)
        self.assertEqual(len(path_errors), 4, path_errors)
        self.assertTrue(any("Bad_Name.md: invalid history filename" in e for e in path_errors), path_errors)
        self.assertTrue(any("2026-12-07-root.md: must be archived directly under docs/histories/2026-12/" in e for e in path_errors), path_errors)
        self.assertTrue(any("wrong-month.md: must be archived directly under docs/histories/2026-12/" in e for e in path_errors), path_errors)
        self.assertTrue(any("nested.md: must be archived directly under docs/histories/2026-12/" in e for e in path_errors), path_errors)

        (self.root / "docs" / "exec-plans").mkdir(parents=True)
        (self.root / "AGENTS.md").write_text(
            "unix path /Users/alice/work/repo\n"
            r"win path C:\Users\alice\work\repo" + "\n"
            "obsolete docs/release/foo.md\nobsolete docs/exec-plans/bar.md\ntrailing   \n",
            encoding="utf-8",
        )
        (self.root / "skills" / "demo" / "helper.py").write_text(
            "# Created by Claude\nprint('ok')\n",
            encoding="utf-8",
        )
        (self.root / ".git").write_text("gitdir: /Users/alice/repo/.git/worktrees/demo\n", encoding="utf-8")
        hygiene_errors = validate_skills.validate_repo_hygiene(self.root)
        self.assertFalse(any(e.startswith(".git:") for e in hygiene_errors), hygiene_errors)
        self.assertTrue(any("docs/exec-plans: obsolete directory" in e for e in hygiene_errors), hygiene_errors)
        self.assertTrue(any("trailing whitespace" in e for e in hygiene_errors), hygiene_errors)
        self.assertEqual(
            sum("machine-local absolute path" in e for e in hygiene_errors),
            3,
            hygiene_errors,
        )
        self.assertTrue(any("2026-12-07-valid-plan.md" in e and "machine-local absolute path" in e for e in hygiene_errors), hygiene_errors)
        self.assertFalse(any("2026-12-07-ok.md" in e and "machine-local absolute path" in e for e in hygiene_errors), hygiene_errors)
        self.assertTrue(any("obsolete docs/release reference" in e for e in hygiene_errors), hygiene_errors)
        self.assertTrue(any("obsolete docs/exec-plans reference" in e for e in hygiene_errors), hygiene_errors)
        self.assertTrue(any("AI/Agent name as author" in e for e in hygiene_errors), hygiene_errors)

        (self.root / "skills" / "demo" / "broken.py").write_text("def broken(:\n", encoding="utf-8")
        syntax_errors = validate_skills.validate_scripts_and_json(self.root)
        self.assertTrue(any("Python syntax error" in e for e in syntax_errors), syntax_errors)

        # Nested repositories inside an ancestor named .venv must still be checked.
        nested_root = self.root / ".venv" / "repo"
        (nested_root / "skills" / "demo").mkdir(parents=True)
        (nested_root / "skills" / "demo" / "broken.py").write_text("def bad(:\n", encoding="utf-8")
        self.assertTrue(
            any("Python syntax error" in e for e in validate_skills.validate_scripts_and_json(nested_root)),
        )


if __name__ == "__main__":
    unittest.main()
