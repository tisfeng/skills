#!/usr/bin/env python3
"""Validate published skills, discovery entries, documentation links, and repository hygiene."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Sequence
import unicodedata
from urllib.parse import unquote


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SKILLS_ROOT = REPOSITORY_ROOT / "skills"
FRONTMATTER_RE = re.compile(r"\A---\n(?P<body>.*?)\n---(?:\n|\Z)", re.DOTALL)
SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MD_LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")
HTML_ANCHOR_RE = re.compile(r"""<a\s+(?:[^>]*?\s)?(?:id|name)=["']([^"']+)["']""", re.IGNORECASE)
HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.*)$")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
CONFLICT_RE = re.compile(r"^(?:<{7}(?: |$)|={7}$|>{7}(?: |$))", re.MULTILINE)
RECORD_FILENAME_RE = re.compile(r"^(?P<month>\d{4}-\d{2})-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*(?:\.\d+\.\d+)?\.md$")
LOCAL_PATH_RE = re.compile(r"(?:/Users/[A-Za-z0-9._-]+/|/home/[A-Za-z0-9._-]+/|[A-Za-z]:[/\\]Users[/\\][A-Za-z0-9._-]+[/\\])")
AGENT_AUTHOR_RE = re.compile(
    r"^(?:#|//)\s*Created by .*\b(?:Claude|Codex|ChatGPT|Copilot|Gemini|Antigravity|OpenAI|Anthropic|AI Agent)\b",
    re.IGNORECASE,
)
SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules"}
RECORD_META = {"README.md", "template.md"}


def required_frontmatter_scalar(frontmatter: str, field: str, label: str) -> tuple[str | None, list[str]]:
    matches = re.findall(rf"^{re.escape(field)}:[ \t]*(.*)$", frontmatter, re.MULTILINE)
    if not matches:
        return None, [f"{label}: missing {field}"]
    if len(matches) > 1:
        return None, [f"{label}: duplicate {field}"]
    val = matches[0].strip()
    if val.startswith(("|", ">")):
        return None, [f"{label}: {field} must use a single-line scalar"]
    if len(val) >= 2 and val[0] == val[-1] and val[0] in {'"', "'"}:
        val = val[1:-1].strip()
    return (val, []) if val else (None, [f"{label}: {field} must not be empty"])


def validate_frontmatter(frontmatter: str, directory_name: str, label: str) -> list[str]:
    errors: list[str] = []
    name, errs = required_frontmatter_scalar(frontmatter, "name", label)
    errors.extend(errs)
    if name is not None:
        if len(name) > 64 or SKILL_NAME_RE.fullmatch(name) is None:
            errors.append(f"{label}: name must be 1-64 lowercase letters, numbers, or single hyphens")
        if name != directory_name:
            errors.append(f"{label}: name does not match directory")
    desc, errs = required_frontmatter_scalar(frontmatter, "description", label)
    errors.extend(errs)
    if desc is not None and len(desc) > 1024:
        errors.append(f"{label}: description exceeds 1024 characters")
    return errors


def github_slug(heading_text: str) -> str:
    text = re.sub(r"`([^`]*)`", r"\1", heading_text)
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text).strip().lower()
    return "".join("-" if c == " " else c for c in text if c in {" ", "-", "_"} or unicodedata.category(c)[0] in {"L", "N"})


def iter_lines_outside_fences(text: str):
    in_fence, fence_char, fence_len = False, "", 0
    for lineno, line in enumerate(text.splitlines(), start=1):
        m = FENCE_RE.match(line)
        if m:
            marker, trailing = m.group(1), line[m.end():]
            if not in_fence:
                if not (marker[0] == "`" and "`" in trailing):
                    in_fence, fence_char, fence_len = True, marker[0], len(marker)
                    continue
            elif marker[0] == fence_char and len(marker) >= fence_len and not trailing.strip():
                in_fence, fence_char, fence_len = False, "", 0
                continue
        if not in_fence:
            yield lineno, line


def extract_markdown_anchors(markdown_file: Path) -> set[str]:
    anchors: set[str] = set()
    counts: dict[str, int] = {}
    for _, line in iter_lines_outside_fences(markdown_file.read_text(encoding="utf-8", errors="replace")):
        anchors.update(HTML_ANCHOR_RE.findall(line))
        if m := HEADING_RE.match(line):
            if slug := github_slug(m.group(2)):
                seen = counts.get(slug, 0)
                counts[slug] = seen + 1
                anchors.add(slug if seen == 0 else f"{slug}-{seen}")
    return anchors


def validate_markdown_links(
    markdown_file: Path,
    *,
    repository_root: Path = REPOSITORY_ROOT,
    anchor_cache: dict[Path, set[str]] | None = None,
    stay_within: Path | None = None,
) -> list[str]:
    errors: list[str] = []
    resolved_root = repository_root.resolve()
    resolved_bound = stay_within.resolve() if stay_within is not None else resolved_root
    resolved_file = markdown_file.resolve()
    label = str(resolved_file.relative_to(resolved_root)) if resolved_file.is_relative_to(resolved_root) else str(markdown_file)
    cache = anchor_cache if anchor_cache is not None else {}

    for lineno, raw_line in iter_lines_outside_fences(resolved_file.read_text(encoding="utf-8")):
        cleaned = re.sub(r"`[^`]*`", "", raw_line)
        for match in MD_LINK_RE.finditer(cleaned):
            raw = match.group(1).strip()
            if not raw:
                continue
            target = raw[1:raw.index(">")].strip() if raw.startswith("<") and ">" in raw else raw.split()[0]
            if "://" in target or target.startswith("mailto:"):
                continue
            path_part, _, fragment = target.partition("#")
            if path_part:
                dest = (resolved_file.parent / unquote(path_part)).resolve()
                if not dest.is_relative_to(resolved_bound):
                    errors.append(f"{label}:{lineno}: link escapes allowed root: {target}")
                    continue
                if not dest.exists():
                    errors.append(f"{label}:{lineno}: broken link {target}")
                    continue
            else:
                dest = resolved_file
            if fragment and dest.is_file() and dest.suffix.lower() == ".md":
                anchors = cache.get(dest)
                if anchors is None:
                    anchors = extract_markdown_anchors(dest)
                    cache[dest] = anchors
                if unquote(fragment).lower() not in {a.lower() for a in anchors}:
                    dest_label = str(dest.relative_to(resolved_root)) if dest.is_relative_to(resolved_root) else str(dest)
                    errors.append(f"{label}:{lineno}: missing anchor #{fragment} in {dest_label}")
    return errors


def validate_skill(
    skill_directory: Path,
    *,
    repository_root: Path = REPOSITORY_ROOT,
    skills_root: Path | None = None,
    anchor_cache: dict[Path, set[str]] | None = None,
) -> list[str]:
    bound = (skills_root or (repository_root / "skills")).resolve()
    entrypoint = skill_directory / "SKILL.md"
    if not entrypoint.is_file():
        return [f"{skill_directory.relative_to(repository_root)}: missing SKILL.md"]
    text = entrypoint.read_text(encoding="utf-8")
    fm = FRONTMATTER_RE.match(text)
    if fm is None:
        return [f"{entrypoint.relative_to(repository_root)}: invalid frontmatter"]
    errors = validate_frontmatter(fm.group("body"), skill_directory.name, str(entrypoint.relative_to(repository_root)))
    for md in sorted(skill_directory.rglob("*.md")):
        errors.extend(validate_markdown_links(md, repository_root=repository_root, anchor_cache=anchor_cache, stay_within=bound))
    return errors


def validate_discovery_entries(skill_directories: Sequence[Path], *, repository_root: Path = REPOSITORY_ROOT) -> list[str]:
    errors: list[str] = []
    discovery = repository_root / ".agents" / "skills"
    if discovery.is_symlink() or not discovery.is_dir():
        return [".agents/skills: must be a real directory containing discovery entries"]
    published = {d.name for d in skill_directories}
    for name in sorted(published):
        entry = discovery / name
        expected = Path("../../skills") / name
        if not entry.is_symlink():
            errors.append(f"{entry.relative_to(repository_root)}: create a relative symlink to {expected}")
        elif entry.readlink() != expected:
            errors.append(f"{entry.relative_to(repository_root)}: symlink must target {expected}")
        elif not (entry / "SKILL.md").is_file():
            errors.append(f"{entry.relative_to(repository_root)}: broken skill link; restore skills/{name}/SKILL.md")
    for entry in sorted(discovery.iterdir()):
        if entry.name not in published:
            errors.append(f"{entry.relative_to(repository_root)}: unexpected entry in discovery path")
    return errors


def validate_readme_catalog(
    skill_directories: Sequence[Path],
    *,
    repository_root: Path = REPOSITORY_ROOT,
    anchor_cache: dict[Path, set[str]] | None = None,
) -> list[str]:
    errors: list[str] = []
    expected = {d.name for d in skill_directories}
    row_re = re.compile(r"^\|\s*\[`(?P<name>[a-z0-9-]+)`\]\((?P<target>[^)\n]+)\)\s*\|", re.MULTILINE)
    for filename in ("README.md", "README.en.md"):
        readme = repository_root / filename
        if not readme.is_file():
            errors.append(f"{filename}: missing README")
            continue
        errors.extend(validate_markdown_links(readme, repository_root=repository_root, anchor_cache=anchor_cache))
        entries = [(n, t) for n, t in row_re.findall(readme.read_text(encoding="utf-8")) if n in expected or t.startswith("skills/")]
        documented = {n for n, _ in entries}
        if missing := sorted(expected - documented):
            errors.append(f"{filename}: missing skills in catalog: {', '.join(missing)}")
        if unknown := sorted(documented - expected):
            errors.append(f"{filename}: unknown skills in catalog: {', '.join(unknown)}")
        for name, target in entries:
            if name in expected and target != f"skills/{name}/SKILL.md":
                errors.append(f"{filename}: {name} must link to skills/{name}/SKILL.md, found {target}")
    return errors


def validate_current_doc_links(repository_root: Path = REPOSITORY_ROOT, *, anchor_cache: dict[Path, set[str]] | None = None) -> list[str]:
    candidates: list[Path] = []
    if (agents := repository_root / "AGENTS.md").is_file():
        candidates.append(agents)
    for folder in ("docs/agents", "docs/design-docs", "docs/histories/active", "release", "tests"):
        if (root := repository_root / folder).is_dir():
            candidates.extend(sorted(root.rglob("*.md")))
    if (histories_root := repository_root / "docs" / "histories").is_dir():
        candidates.extend(sorted(histories_root.glob("*.md")))
    errors: list[str] = []
    for md in candidates:
        errors.extend(validate_markdown_links(md, repository_root=repository_root, anchor_cache=anchor_cache))
    return errors


def validate_plan_and_history_paths(repository_root: Path = REPOSITORY_ROOT) -> list[str]:
    errors: list[str] = []
    histories_root = repository_root / "docs" / "histories"
    active_root = histories_root / "active"

    if active_root.is_dir():
        for path in sorted(active_root.rglob("*.md")):
            if path.name in RECORD_META:
                continue
            rel = path.relative_to(repository_root)
            if RECORD_FILENAME_RE.match(path.name) is None:
                errors.append(f"{rel}: invalid history filename")

    if histories_root.is_dir():
        for path in sorted(histories_root.rglob("*.md")):
            if path.name in RECORD_META:
                continue
            rel_hist = path.relative_to(histories_root)
            if rel_hist.parts[0] == "active":
                continue
            rel = path.relative_to(repository_root)
            m = RECORD_FILENAME_RE.match(path.name)
            if m is None:
                errors.append(f"{rel}: invalid history filename")
            elif len(rel_hist.parts) != 2 or rel_hist.parts[0] != m.group("month"):
                errors.append(f"{rel}: must be archived directly under docs/histories/{m.group('month')}/")
    return errors


def _walk_files(repository_root: Path) -> list[Path]:
    files: list[Path] = []
    for root, dirs, names in os.walk(repository_root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        root_path = Path(root)
        for name in sorted(names):
            if name in SKIP_DIRS:
                continue
            p = root_path / name
            if not p.is_symlink():
                files.append(p)
    return files


def validate_repo_tree(repository_root: Path = REPOSITORY_ROOT, *, check_syntax: bool = True) -> list[str]:
    """Single-pass scan checking locations, conflict markers, hygiene, and script/JSON syntax."""
    errors: list[str] = []
    if (repository_root / "docs" / "release").exists():
        errors.append("docs/release: obsolete directory must not exist")
    if (repository_root / "docs" / "exec-plans").exists():
        errors.append("docs/exec-plans: obsolete directory must not exist; use docs/histories/")

    allowed_skill_roots = ((repository_root / "skills").resolve(), (repository_root / ".agents" / "skills").resolve())
    obsolete_roots = {("AGENTS.md",), ("docs", "histories", "README.md"), ("docs", "histories", "template.md")}
    bash_bin = shutil.which("bash") if check_syntax else None

    for path in _walk_files(repository_root):
        rel = path.relative_to(repository_root)
        if path.name == "SKILL.md":
            resolved = path.resolve()
            if not any(r in resolved.parents for r in allowed_skill_roots):
                errors.append(f"{rel}: keep SKILL.md inside skills/ or .agents/skills/")

        in_code_tree = rel.parts[:1] in {("scripts",), ("skills",), ("tests",)}
        if check_syntax and in_code_tree:
            if path.suffix == ".py":
                try:
                    compile(path.read_text(encoding="utf-8"), str(rel), "exec")
                except (OSError, SyntaxError, UnicodeDecodeError) as err:
                    errors.append(f"{rel}: Python syntax error: {err}")
            elif path.suffix == ".sh" and bash_bin is not None:
                res = subprocess.run([bash_bin, "-n", str(path)], text=True, capture_output=True, check=False)
                if res.returncode != 0:
                    errors.append(f"{rel}: Shell syntax error: {(res.stderr or res.stdout).strip()}")
            elif path.suffix == ".json":
                try:
                    json.loads(path.read_text(encoding="utf-8"))
                except (OSError, UnicodeDecodeError, json.JSONDecodeError) as err:
                    errors.append(f"{rel}: invalid JSON: {err}")

        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        if CONFLICT_RE.search(text):
            errors.append(f"{rel}: conflict marker found")

        lines = text.splitlines()
        for lineno, line in enumerate(lines, start=1):
            if line.endswith((" ", "\t")):
                errors.append(f"{rel}:{lineno}: trailing whitespace")
                break

        in_obsolete_scope = (
            rel.parts in obsolete_roots
            or rel.parts[:2] in {("docs", "agents"), ("docs", "design-docs"), ("release",)}
        ) and path.suffix == ".md"
        if in_obsolete_scope:
            for obsolete_ref in ("docs/release", "docs/exec-plans"):
                if obsolete_ref in text:
                    for lineno, line in enumerate(lines, start=1):
                        if obsolete_ref in line:
                            errors.append(f"{rel}:{lineno}: obsolete {obsolete_ref} reference")

        in_archived = rel.parts[:2] == ("docs", "histories") and len(rel.parts) >= 3 and rel.parts[2].startswith("20")
        in_tests = (rel.parts[:1] == ("skills",) and "tests" in rel.parts) or rel.parts[:1] == ("tests",)
        if not in_archived and not in_tests and LOCAL_PATH_RE.search(text):
            for lineno, line in enumerate(lines, start=1):
                if LOCAL_PATH_RE.search(line):
                    errors.append(f"{rel}:{lineno}: machine-local absolute path found")

        if path.suffix in {".py", ".sh"} and in_code_tree:
            for lineno, line in enumerate(lines[:15], start=1):
                if AGENT_AUTHOR_RE.match(line):
                    errors.append(f"{rel}:{lineno}: script header must not use an AI/Agent name as author")
    return errors


def validate_repo_hygiene(repository_root: Path = REPOSITORY_ROOT) -> list[str]:
    return validate_repo_tree(repository_root, check_syntax=False)


def validate_scripts_and_json(repository_root: Path = REPOSITORY_ROOT) -> list[str]:
    errors: list[str] = []
    bash_bin = shutil.which("bash")
    for folder in ("scripts", "skills", "tests"):
        root = repository_root / folder
        if not root.is_dir():
            continue
        for path in _walk_files(root):
            rel = path.relative_to(repository_root)
            if path.suffix == ".py":
                try:
                    compile(path.read_text(encoding="utf-8"), str(rel), "exec")
                except (OSError, SyntaxError, UnicodeDecodeError) as err:
                    errors.append(f"{rel}: Python syntax error: {err}")
            elif path.suffix == ".sh" and bash_bin is not None:
                res = subprocess.run([bash_bin, "-n", str(path)], text=True, capture_output=True, check=False)
                if res.returncode != 0:
                    errors.append(f"{rel}: Shell syntax error: {(res.stderr or res.stdout).strip()}")
            elif path.suffix == ".json":
                try:
                    json.loads(path.read_text(encoding="utf-8"))
                except (OSError, UnicodeDecodeError, json.JSONDecodeError) as err:
                    errors.append(f"{rel}: invalid JSON: {err}")
    return errors


def main() -> int:
    if not SKILLS_ROOT.is_dir():
        print("skills directory is missing", file=sys.stderr)
        return 1
    skill_dirs = sorted(p for p in SKILLS_ROOT.iterdir() if p.is_dir())
    anchor_cache: dict[Path, set[str]] = {}
    errors: list[str] = []
    for d in skill_dirs:
        errors.extend(validate_skill(d, repository_root=REPOSITORY_ROOT, skills_root=SKILLS_ROOT, anchor_cache=anchor_cache))
    errors.extend(validate_discovery_entries(skill_dirs, repository_root=REPOSITORY_ROOT))
    errors.extend(validate_readme_catalog(skill_dirs, repository_root=REPOSITORY_ROOT, anchor_cache=anchor_cache))
    errors.extend(validate_current_doc_links(REPOSITORY_ROOT, anchor_cache=anchor_cache))
    errors.extend(validate_plan_and_history_paths(REPOSITORY_ROOT))
    errors.extend(validate_repo_tree(REPOSITORY_ROOT, check_syntax=True))
    if errors:
        for err in errors:
            print(err, file=sys.stderr)
        return 1
    print(f"Validated {len(skill_dirs)} skills and repository discovery entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
