#!/usr/bin/env python3
"""Validate published skills, discovery entries, documentation links, and repository hygiene."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Sequence
from urllib.parse import unquote


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SKILLS_ROOT = REPOSITORY_ROOT / "skills"
FRONTMATTER_PATTERN = re.compile(r"\A---\n(?P<body>.*?)\n---(?:\n|\Z)", re.DOTALL)
SKILL_NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MARKDOWN_LINK_PATTERN = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")
HTML_ANCHOR_PATTERN = re.compile(
    r"""<a\s+(?:[^>]*?\s)?(?:id|name)=["']([^"']+)["']""",
    re.IGNORECASE,
)
HEADING_PATTERN = re.compile(r"^\s{0,3}(#{1,6})\s+(.*)$")
FENCE_PATTERN = re.compile(r"^\s*(`{3,}|~{3,})")
CONFLICT_MARKER_PATTERN = re.compile(
    r"^(?:<{7}(?: |$)|={7}$|>{7}(?: |$))",
    re.MULTILINE,
)
RECORD_FILENAME_PATTERN = re.compile(
    r"^(?P<month>\d{4}-\d{2})-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*(?:\.\d+\.\d+)?\.md$"
)
LOCAL_PATH_PATTERN = re.compile(
    r"(?:/Users/[A-Za-z0-9._-]+/|/home/[A-Za-z0-9._-]+/|[A-Za-z]:[/\\]Users[/\\][A-Za-z0-9._-]+[/\\])"
)
AGENT_AUTHOR_PATTERN = re.compile(
    r"^(?:#|//)\s*Created by .*\b"
    r"(?:Claude|Codex|ChatGPT|Copilot|Gemini|Antigravity|OpenAI|Anthropic|AI Agent)\b",
    re.IGNORECASE,
)
MAX_NAME_LENGTH = 64
MAX_DESCRIPTION_LENGTH = 1024
RECORD_META_FILENAMES = {"README.md", "template.md", "templates.md"}
SKIP_DIR_NAMES = {".git", "__pycache__", ".venv"}


def required_frontmatter_scalar(
    frontmatter: str,
    field: str,
    label: str,
) -> tuple[str | None, list[str]]:
    """Read one required, repository-supported single-line YAML scalar."""

    matches = re.findall(
        rf"^{re.escape(field)}:[ \t]*(.*)$",
        frontmatter,
        re.MULTILINE,
    )
    if not matches:
        return None, [f"{label}: missing {field}"]
    if len(matches) > 1:
        return None, [f"{label}: duplicate {field}"]

    value = matches[0].strip()
    if value.startswith(("|", ">")):
        return None, [f"{label}: {field} must use a single-line scalar"]
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        value = value[1:-1].strip()
    if not value:
        return None, [f"{label}: {field} must not be empty"]
    return value, []


def validate_frontmatter(frontmatter: str, directory_name: str, label: str) -> list[str]:
    """Validate the deterministic Agent Skills metadata used by this repository."""

    errors: list[str] = []
    name, field_errors = required_frontmatter_scalar(frontmatter, "name", label)
    errors.extend(field_errors)
    if name is not None:
        if len(name) > MAX_NAME_LENGTH or SKILL_NAME_PATTERN.fullmatch(name) is None:
            errors.append(
                f"{label}: name must be 1-{MAX_NAME_LENGTH} lowercase letters, "
                "numbers, or single hyphens"
            )
        if name != directory_name:
            errors.append(f"{label}: name does not match directory")

    description, field_errors = required_frontmatter_scalar(
        frontmatter, "description", label
    )
    errors.extend(field_errors)
    if description is not None and len(description) > MAX_DESCRIPTION_LENGTH:
        errors.append(
            f"{label}: description exceeds {MAX_DESCRIPTION_LENGTH} characters"
        )

    return errors


def github_slug(heading_text: str) -> str:
    """Compute a GitHub-compatible Markdown heading anchor slug."""

    text = re.sub(r"`([^`]*)`", r"\1", heading_text)
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text).strip().lower()
    out: list[str] = []
    for ch in text:
        if ch == " ":
            out.append("-")
        elif ch in {"-", "_"}:
            out.append(ch)
        elif unicodedata.category(ch)[0] in {"L", "N"}:
            out.append(ch)
    return "".join(out)


def is_skipped_path(path: Path, repository_root: Path) -> bool:
    """Skip internal metadata/cache directories relative to repository_root only."""

    try:
        rel_parts = path.relative_to(repository_root).parts
    except ValueError:
        rel_parts = path.parts
    return any(part in SKIP_DIR_NAMES for part in rel_parts)


def iter_lines_outside_fences(text: str):
    """Yield (lineno, line) pairs outside CommonMark fenced code blocks."""

    in_fence = False
    fence_char = ""
    fence_len = 0
    for lineno, line in enumerate(text.splitlines(), start=1):
        fence_match = FENCE_PATTERN.match(line)
        if fence_match:
            marker = fence_match.group(1)
            trailing = line[fence_match.end() :]
            if not in_fence:
                if not (marker[0] == "`" and "`" in trailing):
                    in_fence = True
                    fence_char = marker[0]
                    fence_len = len(marker)
                    continue
            elif (
                marker[0] == fence_char
                and len(marker) >= fence_len
                and not trailing.strip()
            ):
                in_fence = False
                fence_char = ""
                fence_len = 0
                continue
        if not in_fence:
            yield lineno, line


def extract_markdown_anchors(markdown_file: Path) -> set[str]:
    """Collect heading slugs and explicit HTML anchors outside fenced code blocks."""

    anchors: set[str] = set()
    counts: dict[str, int] = {}
    for _, line in iter_lines_outside_fences(
        markdown_file.read_text(encoding="utf-8", errors="replace")
    ):
        for anchor in HTML_ANCHOR_PATTERN.findall(line):
            anchors.add(anchor)
        heading_match = HEADING_PATTERN.match(line)
        if heading_match:
            slug = github_slug(heading_match.group(2))
            if slug:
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
    """Validate relative Markdown file targets and optional #fragment anchors."""

    errors: list[str] = []
    resolved_root = repository_root.resolve()
    resolved_bound = stay_within.resolve() if stay_within is not None else resolved_root
    resolved_file = markdown_file.resolve()
    try:
        label = str(resolved_file.relative_to(resolved_root))
    except ValueError:
        label = str(markdown_file)
    cache = anchor_cache if anchor_cache is not None else {}

    for lineno, raw_line in iter_lines_outside_fences(
        resolved_file.read_text(encoding="utf-8")
    ):

        cleaned = re.sub(r"`[^`]*`", "", raw_line)
        for match in MARKDOWN_LINK_PATTERN.finditer(cleaned):
            target_raw = match.group(1).strip()
            if not target_raw:
                continue
            if target_raw.startswith("<") and ">" in target_raw:
                target_raw = target_raw[1 : target_raw.index(">")].strip()
            else:
                target_raw = target_raw.split()[0]
            if "://" in target_raw or target_raw.startswith("mailto:"):
                continue

            if "#" in target_raw:
                path_part, fragment = target_raw.split("#", 1)
            else:
                path_part, fragment = target_raw, ""

            if path_part:
                dest = (resolved_file.parent / unquote(path_part)).resolve()
                if not dest.is_relative_to(resolved_bound):
                    errors.append(f"{label}:{lineno}: link escapes allowed root: {target_raw}")
                    continue
                if not dest.exists():
                    errors.append(f"{label}:{lineno}: broken link {target_raw}")
                    continue
            else:
                dest = resolved_file

            if fragment and dest.is_file() and dest.suffix.lower() == ".md":
                anchors = cache.get(dest)
                if anchors is None:
                    anchors = extract_markdown_anchors(dest)
                    cache[dest] = anchors
                decoded_fragment = unquote(fragment).lower()
                if decoded_fragment not in {item.lower() for item in anchors}:
                    dest_label = (
                        str(dest.relative_to(resolved_root))
                        if dest.is_relative_to(resolved_root)
                        else str(dest)
                    )
                    errors.append(
                        f"{label}:{lineno}: missing anchor #{fragment} in {dest_label}"
                    )
    return errors


def validate_skill(
    skill_directory: Path,
    *,
    repository_root: Path = REPOSITORY_ROOT,
    skills_root: Path | None = None,
    anchor_cache: dict[Path, set[str]] | None = None,
) -> list[str]:
    """Validate one skill directory's entrypoint frontmatter and internal links."""

    errors: list[str] = []
    bound = (skills_root or (repository_root / "skills")).resolve()
    entrypoint = skill_directory / "SKILL.md"
    if not entrypoint.is_file():
        return [f"{skill_directory.relative_to(repository_root)}: missing SKILL.md"]

    text = entrypoint.read_text(encoding="utf-8")
    frontmatter = FRONTMATTER_PATTERN.match(text)
    if frontmatter is None:
        errors.append(f"{entrypoint.relative_to(repository_root)}: invalid frontmatter")
        return errors

    label = str(entrypoint.relative_to(repository_root))
    errors.extend(
        validate_frontmatter(frontmatter.group("body"), skill_directory.name, label)
    )

    for markdown_file in sorted(skill_directory.rglob("*.md")):
        errors.extend(
            validate_markdown_links(
                markdown_file,
                repository_root=repository_root,
                anchor_cache=anchor_cache,
                stay_within=bound,
            )
        )

    return errors


def validate_conflict_markers(repository_root: Path = REPOSITORY_ROOT) -> list[str]:
    """Reject unresolved merge conflict markers across repository text files."""

    errors: list[str] = []
    for path in sorted(repository_root.rglob("*")):
        if not path.is_file() or is_skipped_path(path, repository_root):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if CONFLICT_MARKER_PATTERN.search(text):
            errors.append(f"{path.relative_to(repository_root)}: conflict marker found")
    return errors


def validate_discovery_entries(
    skill_directories: Sequence[Path],
    *,
    repository_root: Path = REPOSITORY_ROOT,
) -> list[str]:
    """Ensure .agents/skills mirrors skills/ with relative symlinks only."""

    errors: list[str] = []
    discovery_root = repository_root / ".agents" / "skills"
    if discovery_root.is_symlink() or not discovery_root.is_dir():
        return [".agents/skills: must be a real directory containing discovery entries"]

    published_names = {directory.name for directory in skill_directories}
    for name in sorted(published_names):
        entry = discovery_root / name
        label = entry.relative_to(repository_root)
        expected_target = Path("../../skills") / name
        if not entry.is_symlink():
            errors.append(f"{label}: create a relative symlink to {expected_target}")
        elif entry.readlink() != expected_target:
            errors.append(f"{label}: symlink must target {expected_target}")
        elif not (entry / "SKILL.md").is_file():
            errors.append(f"{label}: broken skill link; restore skills/{name}/SKILL.md")

    for entry in sorted(discovery_root.iterdir()):
        if entry.name in published_names:
            continue
        errors.append(
            f"{entry.relative_to(repository_root)}: keep repository-specific skills out of the "
            "discovery path so installers cannot copy them into consumer projects"
        )
    return errors


def validate_skill_locations(repository_root: Path = REPOSITORY_ROOT) -> list[str]:
    """Keep SKILL.md inside the published tree or its discovery links."""

    errors: list[str] = []
    allowed_roots = (
        (repository_root / "skills").resolve(),
        (repository_root / ".agents" / "skills").resolve(),
    )
    for entrypoint in sorted(repository_root.rglob("SKILL.md")):
        if is_skipped_path(entrypoint, repository_root):
            continue
        resolved = entrypoint.resolve()
        if any(root in resolved.parents for root in allowed_roots):
            continue
        errors.append(
            f"{entrypoint.relative_to(repository_root)}: keep SKILL.md inside skills/ "
            "or .agents/skills/"
        )
    return errors


def validate_readme_catalog(
    skill_directories: Sequence[Path],
    *,
    repository_root: Path = REPOSITORY_ROOT,
    anchor_cache: dict[Path, set[str]] | None = None,
) -> list[str]:
    """Ensure README.md and README.en.md catalog every published skill accurately."""

    errors: list[str] = []
    expected_names = {directory.name for directory in skill_directories}
    catalog_row_pattern = re.compile(
        r"^\|\s*\[`(?P<name>[a-z0-9-]+)`\]\((?P<target>[^)\n]+)\)\s*\|",
        re.MULTILINE,
    )
    for filename in ("README.md", "README.en.md"):
        readme = repository_root / filename
        if not readme.is_file():
            errors.append(f"{filename}: missing README")
            continue
        errors.extend(
            validate_markdown_links(
                readme,
                repository_root=repository_root,
                anchor_cache=anchor_cache,
            )
        )
        linked_entries = catalog_row_pattern.findall(readme.read_text(encoding="utf-8"))
        skill_entries = [
            (name, target)
            for name, target in linked_entries
            if name in expected_names or target.startswith("skills/")
        ]
        documented_names = {name for name, _ in skill_entries}
        missing = sorted(expected_names - documented_names)
        unknown = sorted(documented_names - expected_names)
        if missing:
            errors.append(f"{filename}: missing skills in catalog: {', '.join(missing)}")
        if unknown:
            errors.append(f"{filename}: unknown skills in catalog: {', '.join(unknown)}")
        for name, target in skill_entries:
            if name in expected_names:
                expected_target = f"skills/{name}/SKILL.md"
                if target != expected_target:
                    errors.append(
                        f"{filename}: {name} must link to {expected_target}, found {target}"
                    )
    return errors


def validate_current_doc_links(
    repository_root: Path = REPOSITORY_ROOT,
    *,
    anchor_cache: dict[Path, set[str]] | None = None,
) -> list[str]:
    """Validate relative links and anchors across active repository documentation."""

    candidates: list[Path] = []
    for single in ("AGENTS.md",):
        path = repository_root / single
        if path.is_file():
            candidates.append(path)
    for folder in ("docs/agents", "docs/design-docs", "docs/exec-plans/active", "release", "tests"):
        root = repository_root / folder
        if root.is_dir():
            candidates.extend(sorted(root.rglob("*.md")))
    for folder in ("docs/exec-plans", "docs/histories"):
        root = repository_root / folder
        if root.is_dir():
            candidates.extend(sorted(root.glob("*.md")))

    errors: list[str] = []
    for markdown_file in candidates:
        errors.extend(
            validate_markdown_links(
                markdown_file,
                repository_root=repository_root,
                anchor_cache=anchor_cache,
            )
        )
    return errors


def validate_plan_and_history_paths(repository_root: Path = REPOSITORY_ROOT) -> list[str]:
    """Enforce YYYY-MM-DD-<slug>.md naming and YYYY-MM archive directories."""

    errors: list[str] = []
    checks = (
        (repository_root / "docs" / "exec-plans" / "active", False),
        (repository_root / "docs" / "exec-plans" / "completed", True),
        (repository_root / "docs" / "histories", True),
    )
    for root, require_month_dir in checks:
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.md")):
            if path.name in RECORD_META_FILENAMES:
                continue
            rel = path.relative_to(repository_root)
            match = RECORD_FILENAME_PATTERN.match(path.name)
            if match is None:
                errors.append(f"{rel}: invalid plan/history filename")
                continue
            if require_month_dir and path.parent.name != match.group("month"):
                errors.append(
                    f"{rel}: archive directory {path.parent.name!r} does not match "
                    f"filename month {match.group('month')!r}"
                )
    return errors


def validate_repo_hygiene(repository_root: Path = REPOSITORY_ROOT) -> list[str]:
    """Enforce whitespace, local-path, obsolete-link, and author-header rules."""

    errors: list[str] = []
    if (repository_root / "docs" / "release").exists():
        errors.append("docs/release: obsolete directory must not exist")

    obsolete_check_targets: list[Path] = []
    for rel in ("AGENTS.md", "docs/exec-plans/README.md", "docs/histories/README.md"):
        path = repository_root / rel
        if path.is_file():
            obsolete_check_targets.append(path)
    for folder in ("docs/agents", "release"):
        root = repository_root / folder
        if root.is_dir():
            obsolete_check_targets.extend(sorted(root.rglob("*.md")))
    for path in obsolete_check_targets:
        text = path.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            if "docs/release" in line:
                errors.append(
                    f"{path.relative_to(repository_root)}:{lineno}: obsolete docs/release reference"
                )

    for path in sorted(repository_root.rglob("*")):
        if not path.is_file() or is_skipped_path(path, repository_root):
            continue
        rel = path.relative_to(repository_root)
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        lines = text.splitlines()
        for lineno, line in enumerate(lines, start=1):
            if line.endswith((" ", "\t")):
                errors.append(f"{rel}:{lineno}: trailing whitespace")
                break

        in_archived_record = (
            rel.parts[:3] == ("docs", "exec-plans", "completed")
            or (rel.parts[:2] == ("docs", "histories") and len(rel.parts) >= 3 and rel.parts[2].startswith("20"))
        )
        in_skill_tests = rel.parts[:1] == ("skills",) and "tests" in rel.parts
        if not in_archived_record and not in_skill_tests and rel.parts[:1] != ("tests",):
            for lineno, line in enumerate(lines, start=1):
                if LOCAL_PATH_PATTERN.search(line):
                    errors.append(f"{rel}:{lineno}: machine-local absolute path found")

        if path.suffix in {".py", ".sh"} and rel.parts[:1] in {("scripts",), ("skills",), ("tests",)}:
            for lineno, line in enumerate(lines[:15], start=1):
                if AGENT_AUTHOR_PATTERN.match(line):
                    errors.append(
                        f"{rel}:{lineno}: script header must not use an AI/Agent name as author"
                    )
    return errors


def validate_scripts_and_json(repository_root: Path = REPOSITORY_ROOT) -> list[str]:
    """Validate Python/Shell syntax in-memory and JSON syntax without cache writes."""

    errors: list[str] = []
    bash_bin = shutil.which("bash")
    for folder in ("scripts", "skills", "tests"):
        root = repository_root / folder
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            if not path.is_file() or is_skipped_path(path, repository_root):
                continue
            rel = path.relative_to(repository_root)
            if path.suffix == ".py":
                try:
                    source = path.read_text(encoding="utf-8")
                    compile(source, str(rel), "exec")
                except (OSError, SyntaxError, UnicodeDecodeError) as error:
                    errors.append(f"{rel}: Python syntax error: {error}")
            elif path.suffix == ".sh" and bash_bin is not None:
                res = subprocess.run(
                    [bash_bin, "-n", str(path)],
                    text=True,
                    capture_output=True,
                    check=False,
                )
                if res.returncode != 0:
                    detail = (res.stderr or res.stdout).strip()
                    errors.append(f"{rel}: Shell syntax error: {detail}")
            elif path.suffix == ".json":
                try:
                    json.loads(path.read_text(encoding="utf-8"))
                except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
                    errors.append(f"{rel}: invalid JSON: {error}")
    return errors


def main() -> int:
    if not SKILLS_ROOT.is_dir():
        print("skills directory is missing", file=sys.stderr)
        return 1

    skill_directories = sorted(path for path in SKILLS_ROOT.iterdir() if path.is_dir())
    anchor_cache: dict[Path, set[str]] = {}
    errors: list[str] = []
    names: set[str] = set()
    for skill_directory in skill_directories:
        if skill_directory.name in names:
            errors.append(f"duplicate skill directory: {skill_directory.name}")
        names.add(skill_directory.name)
        errors.extend(
            validate_skill(
                skill_directory,
                repository_root=REPOSITORY_ROOT,
                skills_root=SKILLS_ROOT,
                anchor_cache=anchor_cache,
            )
        )

    errors.extend(validate_discovery_entries(skill_directories, repository_root=REPOSITORY_ROOT))
    errors.extend(
        validate_readme_catalog(
            skill_directories,
            repository_root=REPOSITORY_ROOT,
            anchor_cache=anchor_cache,
        )
    )
    errors.extend(validate_current_doc_links(REPOSITORY_ROOT, anchor_cache=anchor_cache))
    errors.extend(validate_plan_and_history_paths(REPOSITORY_ROOT))
    errors.extend(validate_skill_locations(REPOSITORY_ROOT))
    errors.extend(validate_conflict_markers(REPOSITORY_ROOT))
    errors.extend(validate_repo_hygiene(REPOSITORY_ROOT))
    errors.extend(validate_scripts_and_json(REPOSITORY_ROOT))
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1

    print(f"Validated {len(skill_directories)} skills and repository discovery entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
