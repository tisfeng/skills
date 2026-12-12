from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location("validate_skills", Path(__file__).resolve().parents[1] / "scripts" / "validate-skills.py")
assert SPEC and SPEC.loader
vs = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = vs
SPEC.loader.exec_module(vs)


class ValidateSkillsTests(unittest.TestCase):
    def test_frontmatter_contract(self) -> None:
        self.assertEqual(vs.validate_frontmatter("name: demo\ndescription: Valid.", "demo", "SKILL.md"), [])
        cases = [
            ("description: Valid.", "demo", "missing name"),
            ("name: bad--name\ndescription: Valid.", "bad--name", "name must be 1-64"),
            ("name: other\ndescription: Valid.", "demo", "name does not match"),
            ("name: demo", "demo", "missing description"),
            ('name: demo\ndescription: ""', "demo", "must not be empty"),
            ("name: demo\ndescription: >-", "demo", "single-line scalar"),
            (f"name: demo\ndescription: {'x' * 1025}", "demo", "exceeds 1024"),
            ("name: demo\ndescription: A\ndescription: B", "demo", "duplicate description"),
        ]
        for fm, directory, needle in cases:
            self.assertTrue(any(needle in e for e in vs.validate_frontmatter(fm, directory, "SKILL.md")), needle)

    def test_markdown_anchors_fences_and_skill_escape(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs" / "agents").mkdir(parents=True)
            (root / "skills" / "demo").mkdir(parents=True)
            (root / "docs" / "agents" / "g.md").write_text("# 标题 / Guide\n<a id=\"custom\"></a>\n", encoding="utf-8")
            entry = root / "AGENTS.md"
            entry.write_text(
                "[ok](docs/agents/g.md#标题--guide) [c](docs/agents/g.md#custom) [bad](docs/agents/g.md#none)\n"
                "````md\n```text\n# Fake\n[ignored](docs/agents/missing.md)\n```\n````\n",
                encoding="utf-8",
            )
            link_errs = vs.validate_current_doc_links(root)
            self.assertEqual(len(link_errs), 1, link_errs)
            self.assertIn("#none", link_errs[0])
            self.assertNotIn("fake", vs.extract_markdown_anchors(entry))

            (root / "skills" / "demo" / "SKILL.md").write_text("---\nname: demo\ndescription: Ok.\n---\n[up](../../AGENTS.md)\n", encoding="utf-8")
            self.assertTrue(any("escapes allowed root" in e for e in vs.validate_skill(root / "skills" / "demo", repository_root=root, skills_root=root / "skills")))

            (root / "skills" / "demo" / "broken.py").write_text("def bad(:\n", encoding="utf-8")
            self.assertTrue(any("Python syntax error" in e for e in vs.validate_repo_tree(root)))


if __name__ == "__main__":
    unittest.main()
