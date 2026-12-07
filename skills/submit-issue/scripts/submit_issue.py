#!/usr/bin/env python3
"""Plan and safely create or reuse a GitHub Issue with bundled fixed templates."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any, Iterator, Sequence

SCRIPT_DIR = str(Path(__file__).resolve().parent)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from issue_content import (  # noqa: E402
    ARCHIVE_OR_LOG_EXTENSIONS,
    ASSETS_DIR,
    DEFAULT_LABELS,
    GITHUB_ASSET_URL,
    IMAGE_EXTENSIONS,
    ISSUE_KINDS,
    MEDIA_EXTENSIONS,
    PLACEHOLDER_PATTERN,
    REFERENCE_PATTERNS,
    SCREENSHOT_NOTICE,
    TEMPLATE_SPECS,
    VIDEO_EXTENSIONS,
    IssueContent,
    SubmitIssueError,
    attachment_files,
    escape_image_label,
    load_issue_body_template,
    prepare_content,
    read_creation_attachments,
    render_issue_body,
    render_issue_body_parts,
    validate_content,
    validate_https_url,
    validate_single_line,
)

MINIMUM_PYTHON = (3, 10)
REPO_SLUG_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
TITLE_PREFIX_PATTERN = re.compile(r"^(?:🐞|🚀|dev\s*:)\s*", re.IGNORECASE)


def require_supported_python(
    version_info: Sequence[int] = sys.version_info,
) -> None:
    actual = tuple(version_info[:2])
    if actual < MINIMUM_PYTHON:
        required = ".".join(str(part) for part in MINIMUM_PYTHON)
        detected = ".".join(str(part) for part in actual)
        raise SubmitIssueError(
            f"Python {required}+ is required; detected {detected}. "
            "Select one compatible interpreter and reuse it for plan and apply."
        )


@contextmanager
def measure_phase(
    timings_ms: dict[str, float],
    name: str,
) -> Iterator[None]:
    started = time.monotonic()
    try:
        yield
    finally:
        timings_ms[name] = round((time.monotonic() - started) * 1000, 3)


@dataclass(frozen=True)
class RepositoryInfo:
    name_with_owner: str
    is_fork: bool
    parent: str | None
    has_issues_enabled: bool
    is_archived: bool

    @property
    def root(self) -> str:
        return self.parent or self.name_with_owner


def run_command(
    command: Sequence[str],
    *,
    cwd: Path,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        list(command),
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
    )
    if check and result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise SubmitIssueError(
            f"command failed ({result.returncode}): {' '.join(command)}"
            f"\n{detail}"
        )
    return result


def run_json(command: Sequence[str], *, cwd: Path) -> Any:
    result = run_command(command, cwd=cwd)
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise SubmitIssueError(
            f"command did not return valid JSON: {' '.join(command)}"
        ) from error


def git_output(repo_root: Path, *arguments: str) -> str:
    return run_command(["git", *arguments], cwd=repo_root).stdout.strip()


def git_result(repo_root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return run_command(["git", *arguments], cwd=repo_root, check=False)


def normalize_repository_from_remote(remote_url: str) -> str | None:
    patterns = (
        re.compile(r"^git@github\.com:(?P<repo>.+?)(?:\.git)?$"),
        re.compile(r"^ssh://git@github\.com/(?P<repo>.+?)(?:\.git)?$"),
        re.compile(r"^https://github\.com/(?P<repo>.+?)(?:\.git)?/?$"),
    )
    for pattern in patterns:
        match = pattern.match(remote_url.strip())
        if match is not None:
            return match.group("repo").removesuffix(".git").rstrip("/")
    return None


def remote_repositories(repo_root: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for remote in git_output(repo_root, "remote").splitlines():
        remote_result = git_result(repo_root, "remote", "get-url", remote)
        if remote_result.returncode != 0:
            detail = remote_result.stderr.strip() or remote_result.stdout.strip()
            raise SubmitIssueError(f"cannot inspect remote {remote}: {detail}")
        urls = list(dict.fromkeys(remote_result.stdout.splitlines()))
        url = urls[0] if urls else ""
        repository = normalize_repository_from_remote(url)
        if repository is not None:
            result[remote] = repository
    if not result:
        raise SubmitIssueError("no GitHub remote is configured for this checkout; pass --repo owner/repo")
    return result


def github_repository_info(cwd: Path, repository: str) -> RepositoryInfo:
    payload = run_json(
        [
            "gh",
            "repo",
            "view",
            repository,
            "--json",
            "nameWithOwner,isFork,parent,hasIssuesEnabled,isArchived",
        ],
        cwd=cwd,
    )
    if not isinstance(payload, dict):
        raise SubmitIssueError(f"gh repo view returned invalid data for {repository}")
    canonical = payload.get("nameWithOwner")
    parent_payload = payload.get("parent")
    parent = (
        parent_payload.get("nameWithOwner")
        if isinstance(parent_payload, dict)
        else None
    )
    if not isinstance(canonical, str) or REPO_SLUG_PATTERN.fullmatch(canonical) is None:
        raise SubmitIssueError(f"cannot resolve GitHub repository metadata: {repository}")
    return RepositoryInfo(
        name_with_owner=canonical,
        is_fork=bool(payload.get("isFork")),
        parent=parent if isinstance(parent, str) else None,
        has_issues_enabled=bool(payload.get("hasIssuesEnabled")),
        is_archived=bool(payload.get("isArchived")),
    )


def ensure_issues_writable(info: RepositoryInfo) -> None:
    if info.is_archived:
        raise SubmitIssueError(
            f"repository {info.name_with_owner} is archived and cannot accept new issues"
        )
    if not info.has_issues_enabled:
        raise SubmitIssueError(
            f"issues are disabled on repository {info.name_with_owner}"
        )


def resolve_repository(args: argparse.Namespace, cwd: Path) -> RepositoryInfo:
    requested_repo = args.repo or os.environ.get("GH_REPO")
    if requested_repo:
        cleaned = requested_repo.strip()
        if REPO_SLUG_PATTERN.fullmatch(cleaned) is None:
            raise SubmitIssueError(
                f"expected owner/repo repository format, got {requested_repo!r}"
            )
        info = github_repository_info(cwd, cleaned)
        ensure_issues_writable(info)
        return info

    remotes = remote_repositories(cwd)
    infos = {
        repository: github_repository_info(cwd, repository)
        for repository in dict.fromkeys(remotes.values())
    }
    roots = list(dict.fromkeys(info.root for info in infos.values()))
    if len(roots) != 1:
        detail = ", ".join(roots) if roots else "none"
        raise SubmitIssueError(
            f"cannot determine target repository from GitHub remotes; candidates: {detail}. "
            "Pass --repo owner/repo explicitly."
        )
    root_repo = roots[0]
    root_info = next(
        (info for info in infos.values() if info.name_with_owner.casefold() == root_repo.casefold()),
        None,
    )
    if root_info is None:
        root_info = github_repository_info(cwd, root_repo)
    ensure_issues_writable(root_info)
    return root_info


def resolve_labels(
    cwd: Path,
    repository: str,
    kind: str | None,
    requested_labels: Sequence[str],
    *,
    no_default_label: bool,
) -> tuple[tuple[str, ...], bool, int]:
    payload = run_json(
        [
            "gh",
            "label",
            "list",
            "--repo",
            repository,
            "--limit",
            "1000",
            "--json",
            "name",
        ],
        cwd=cwd,
    )
    if not isinstance(payload, list):
        raise SubmitIssueError(f"gh label list returned unexpected data for {repository}")
    available_map: dict[str, str] = {}
    for item in payload:
        if isinstance(item, dict) and isinstance(item.get("name"), str):
            available_map.setdefault(item["name"].casefold(), item["name"])

    if requested_labels:
        missing: list[str] = []
        resolved: list[str] = []
        seen: set[str] = set()
        for raw_label in requested_labels:
            cleaned = raw_label.strip()
            validate_single_line(cleaned, "issue label")
            folded = cleaned.casefold()
            if folded in seen:
                raise SubmitIssueError(f"duplicate issue label: {cleaned!r}")
            seen.add(folded)
            if folded not in available_map:
                missing.append(cleaned)
            else:
                resolved.append(available_map[folded])
        if missing:
            raise SubmitIssueError(
                f"unknown repository label(s) for {repository}: {', '.join(missing)}. "
                "Create them on GitHub first or choose existing labels."
            )
        return tuple(resolved), False, len(available_map)

    if kind is not None and not no_default_label:
        default_name = DEFAULT_LABELS[kind]
        canonical = available_map.get(default_name.casefold())
        if canonical is not None:
            return (canonical,), True, len(available_map)

    return (), False, len(available_map)


def build_duplicate_search_query(title: str, explicit_query: str | None) -> str:
    if explicit_query is not None:
        cleaned = re.sub(r"[\x00-\x1f\x7f]+", " ", explicit_query).strip()
        return cleaned[:120]
    stripped = TITLE_PREFIX_PATTERN.sub("", title.strip())
    cleaned = re.sub(r'["\'\x00-\x1f\x7f]+', " ", stripped)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" :-：")
    return cleaned[:120]


def normalize_issue_labels(item: dict[str, Any]) -> list[str]:
    labels_payload = item.get("labels")
    if not isinstance(labels_payload, list):
        return []
    names: list[str] = []
    for entry in labels_payload:
        if isinstance(entry, dict) and isinstance(entry.get("name"), str):
            names.append(entry["name"])
    return names


def search_potential_duplicates(
    cwd: Path,
    repository: str,
    title: str,
    explicit_query: str | None,
) -> list[dict[str, Any]]:
    query = build_duplicate_search_query(title, explicit_query)
    if not query:
        return []
    payload = run_json(
        [
            "gh",
            "issue",
            "list",
            "--repo",
            repository,
            "--state",
            "all",
            "--limit",
            "10",
            "--search",
            query,
            "--json",
            "number,title,url,state,labels",
        ],
        cwd=cwd,
    )
    if not isinstance(payload, list):
        raise SubmitIssueError("gh issue list returned unexpected duplicate-search data")
    duplicates: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        duplicates.append(
            {
                "number": item.get("number"),
                "title": item.get("title"),
                "url": item.get("url"),
                "state": item.get("state"),
                "labels": normalize_issue_labels(item),
            }
        )
    return duplicates


def list_matching_open_issues(
    cwd: Path,
    repository: str,
    title: str,
) -> list[dict[str, Any]]:
    cleaned = re.sub(r'["\x00-\x1f\x7f]+', " ", title).strip()
    command = [
        "gh",
        "issue",
        "list",
        "--repo",
        repository,
        "--state",
        "open",
        "--limit",
        "100",
    ]
    if cleaned and re.search(r"[0-9A-Za-z\u4e00-\u9fff]", cleaned):
        command.extend(("--search", f'in:title "{cleaned}"'))
    command.extend(("--json", "number,title,url,body,state,labels"))

    payload = run_json(command, cwd=cwd)
    if not isinstance(payload, list) or not all(isinstance(item, dict) for item in payload):
        raise SubmitIssueError("gh issue list returned an unexpected payload")
    return [item for item in payload if item.get("title") == title]


def check_github_auth(cwd: Path) -> None:
    run_command(["gh", "auth", "status", "--hostname", "github.com"], cwd=cwd)


def validate_creation_attachments(
    cwd: Path,
    files: Sequence[tuple[str, Path, bool]],
) -> None:
    if len({path.resolve() for _, path, _ in files}) != len(files):
        raise SubmitIssueError("the same attachment file cannot be attached twice")
    for _, path, _ in files:
        if not path.is_file():
            raise SubmitIssueError(f"attachment file is not accessible: {path}")
        try:
            size = path.stat().st_size
        except OSError as error:
            raise SubmitIssueError(f"attachment file is not accessible: {path}") from error
        if size <= 0:
            raise SubmitIssueError(f"attachment file is empty: {path}")
    help_text = run_command(["gh", "issue", "create", "--help"], cwd=cwd).stdout
    if "--attach" not in help_text:
        raise SubmitIssueError(
            "this GitHub CLI does not support gh issue create --attach; "
            "upgrade gh or upload the attachments in GitHub and pass their URLs"
        )


def create_issue(
    cwd: Path,
    plan: dict[str, Any],
    body: str,
    files: Sequence[tuple[str, Path, bool]],
) -> tuple[str, str]:
    with tempfile.TemporaryDirectory(prefix="submit-issue-") as directory:
        body_file = Path(directory) / "body.md"
        body_file.write_text(body, encoding="utf-8")
        command = [
            "gh",
            "issue",
            "create",
            "--repo",
            plan["repository"],
            "--title",
            plan["title"],
            "--body-file",
            str(body_file),
        ]
        for label in plan["labels"]:
            command.extend(("--label", label))
        for index, (label, path, is_video) in enumerate(files, start=1):
            # Keep original file paths out of Markdown's attachment rewrite scope.
            staged = Path(directory) / f"attachment-{index}{path.suffix.lower()}"
            try:
                shutil.copyfile(path, staged)
            except OSError as error:
                raise SubmitIssueError(f"cannot prepare attachment {path}: {error}") from error
            attach_arg = str(staged) if is_video else f"{staged}#{label}"
            command.extend(("--attach", attach_arg))
        result = run_command(command, cwd=cwd, check=not files)

    url = result.stdout.strip().splitlines()[-1] if result.stdout.strip() else ""
    repository = re.escape(plan["repository"])
    if not re.fullmatch(rf"https://github\.com/{repository}/issues/[1-9]\d*", url):
        detail = result.stderr.strip()
        raise SubmitIssueError(
            "gh issue create did not return an Issue URL for the target repository; "
            f"check for an existing Issue before retrying{': ' + detail if detail else ''}"
        )
    return url, result.stderr.strip() if result.returncode else ""


def view_issue(cwd: Path, repository: str, reference: str) -> dict[str, Any]:
    payload = run_json(
        [
            "gh",
            "issue",
            "view",
            reference,
            "--repo",
            repository,
            "--json",
            "number,title,url,body,state,labels",
        ],
        cwd=cwd,
    )
    if not isinstance(payload, dict):
        raise SubmitIssueError("gh issue view returned an unexpected payload")
    return payload


def verify_issue(
    issue: dict[str, Any],
    plan: dict[str, Any],
    *,
    allow_cli_attachment_syntax: bool = False,
) -> None:
    mismatches: list[str] = []
    if issue.get("state") != "OPEN":
        mismatches.append(f"state: expected 'OPEN', got {issue.get('state')!r}")
    if issue.get("title") != plan["title"]:
        mismatches.append(f"title: expected {plan['title']!r}, got {issue.get('title')!r}")

    actual_labels = sorted(normalize_issue_labels(issue))
    expected_labels = sorted(plan["labels"])
    if actual_labels != expected_labels:
        mismatches.append(
            f"labels: expected {expected_labels!r}, got {actual_labels!r}"
        )

    raw_body = issue.get("body")
    actual_body = raw_body.replace("\r\n", "\n") if isinstance(raw_body, str) else raw_body
    if (
        allow_cli_attachment_syntax
        and isinstance(actual_body, str)
        and actual_body.startswith(plan["body_prefix"])
    ):
        prefix = plan["body_prefix"]
        screenshots = re.sub(
            rf"^(!\[(?:\\.|[^\]\\\n])*\])\(({GITHUB_ASSET_URL})\)$",
            r"\1(<\2>)",
            actual_body[len(prefix):],
            flags=re.MULTILINE,
        )
        paragraphs = screenshots.rstrip().split("\n\n")
        if paragraphs.count(SCREENSHOT_NOTICE) == 1:
            paragraphs.remove(SCREENSHOT_NOTICE)
            paragraphs.append(SCREENSHOT_NOTICE)
        actual_body = prefix + "\n\n".join(paragraphs)

    expected_body = plan["body"].replace("\r\n", "\n").rstrip()
    if not isinstance(actual_body, str) or actual_body.rstrip() != expected_body:
        mismatches.append("body differs from the generated Issue body")

    if mismatches:
        raise SubmitIssueError(
            "existing or created Issue failed verification:\n- " + "\n- ".join(mismatches)
        )


def issue_verification_receipt(issue: dict[str, Any]) -> dict[str, Any]:
    body = issue.get("body")
    if not isinstance(body, str):
        raise SubmitIssueError("verified Issue body is missing from the final payload")
    return {
        "status": "passed",
        "state": issue.get("state"),
        "title": issue.get("title"),
        "labels": sorted(normalize_issue_labels(issue)),
        "body_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
    }


def plan_fingerprint(plan: dict[str, Any]) -> str:
    payload = {
        "repository": plan["repository"],
        "kind": plan["kind"],
        "title": plan["title"],
        "body": plan["body"],
        "labels": sorted(plan["labels"]),
    }
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_plan(
    args: argparse.Namespace,
    repository: str,
    resolved_labels: tuple[str, ...],
    default_label_applied: bool,
) -> dict[str, Any]:
    content = prepare_content(args, resolved_labels=resolved_labels)
    body_prefix, screenshots = render_issue_body_parts(content)
    body = (body_prefix + screenshots).rstrip() + "\n"
    plan: dict[str, Any] = {
        "repository": repository,
        "kind": content.kind,
        "labels": list(content.labels),
        "default_label_applied": default_label_applied,
        "title": content.title.strip(),
        "body": body,
        "body_prefix": body_prefix,
        "non_screenshot_sha256": hashlib.sha256(body_prefix.encode("utf-8")).hexdigest(),
        "needs_screenshots": content.needs_screenshots,
    }
    plan["plan_sha256"] = plan_fingerprint(plan)
    return plan


def plan_from_apply_receipt(args: argparse.Namespace, cwd: Path) -> dict[str, Any]:
    """Render and optionally verify against the original Issue delivery's identity."""
    try:
        receipt = json.loads(Path(args.apply_receipt).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SubmitIssueError(f"cannot read apply receipt: {error}") from error
    if not isinstance(receipt, dict) or receipt.get("mode") != "apply":
        raise SubmitIssueError("--apply-receipt requires the JSON output of a successful apply")

    verification = receipt.get("issue_verification")
    number = receipt.get("issue_number")
    repository = receipt.get("repository")
    kind = receipt.get("kind")
    receipt_labels = receipt.get("labels")
    non_screenshot_sha256 = receipt.get("non_screenshot_sha256")
    if (
        not isinstance(verification, dict)
        or verification.get("status") != "passed"
        or type(number) is not int
        or number < 1
        or not isinstance(repository, str)
        or REPO_SLUG_PATTERN.fullmatch(repository) is None
        or receipt.get("issue_url") != f"https://github.com/{repository}/issues/{number}"
        or kind not in ISSUE_KINDS
        or not isinstance(receipt_labels, list)
        or not all(isinstance(lbl, str) and lbl.strip() for lbl in receipt_labels)
        or not isinstance(non_screenshot_sha256, str)
        or not non_screenshot_sha256
    ):
        raise SubmitIssueError("apply receipt is missing a verified Issue identity or digest")

    if args.verify_issue is not None and args.verify_issue != number:
        raise SubmitIssueError("--verify-issue must match the Issue number in the apply receipt")
    if args.repo is not None and args.repo.strip().casefold() != repository.casefold():
        raise SubmitIssueError("--repo must match the apply receipt")
    if args.kind != kind:
        raise SubmitIssueError("--kind must match the apply receipt")
    if args.label:
        requested = sorted(lbl.strip().casefold() for lbl in args.label)
        recorded = sorted(lbl.strip().casefold() for lbl in receipt_labels)
        if requested != recorded:
            raise SubmitIssueError("--label must match the apply receipt")

    content = prepare_content(args, resolved_labels=receipt_labels)
    if content.title.strip() != verification.get("title"):
        raise SubmitIssueError("title must match the apply receipt")

    body_prefix, screenshots = render_issue_body_parts(content)
    if hashlib.sha256(body_prefix.encode("utf-8")).hexdigest() != non_screenshot_sha256:
        raise SubmitIssueError("non-screenshot Issue body differs from the original apply receipt")

    plan: dict[str, Any] = {
        "mode": "plan",
        "repository": repository,
        "kind": content.kind,
        "labels": list(content.labels),
        "issue_number": number,
        "issue_url": receipt["issue_url"],
        "title": content.title.strip(),
        "body": (body_prefix + screenshots).rstrip() + "\n",
        "body_prefix": body_prefix,
        "non_screenshot_sha256": non_screenshot_sha256,
        "needs_screenshots": content.needs_screenshots,
    }
    if args.verify_issue is not None:
        issue = view_issue(cwd, repository, str(number))
        if issue.get("number") != number or issue.get("url") != plan["issue_url"]:
            raise SubmitIssueError("gh issue view returned a different Issue than the apply receipt")
        verify_issue(issue, plan, allow_cli_attachment_syntax=True)
        plan["issue_verification"] = issue_verification_receipt(issue)
    del plan["body_prefix"]
    return plan


@contextmanager
def optional_git_locks() -> Iterator[None]:
    previous = os.environ.get("GIT_OPTIONAL_LOCKS")
    os.environ["GIT_OPTIONAL_LOCKS"] = "0"
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("GIT_OPTIONAL_LOCKS", None)
        else:
            os.environ["GIT_OPTIONAL_LOCKS"] = previous


def preflight_command(args: argparse.Namespace, cwd: Path) -> dict[str, Any]:
    with optional_git_locks():
        info = resolve_repository(args, cwd)
        resolved_labels, default_applied, available_count = resolve_labels(
            cwd,
            info.name_with_owner,
            args.kind,
            args.label,
            no_default_label=args.no_default_label,
        )
    return {
        "mode": "preflight",
        "repository": info.name_with_owner,
        "has_issues_enabled": info.has_issues_enabled,
        "is_archived": info.is_archived,
        "available_label_count": available_count,
        "resolved_labels": list(resolved_labels),
        "default_label_applied": default_applied,
        "status": "passed",
    }


def plan_command(args: argparse.Namespace, cwd: Path) -> dict[str, Any]:
    if args.apply_receipt is not None:
        return plan_from_apply_receipt(args, cwd)
    if args.verify_issue is not None:
        raise SubmitIssueError("--verify-issue requires --apply-receipt from the original delivery")

    with optional_git_locks():
        info = resolve_repository(args, cwd)
        resolved_labels, default_applied, _ = resolve_labels(
            cwd,
            info.name_with_owner,
            args.kind,
            args.label,
            no_default_label=args.no_default_label,
        )
        plan = build_plan(args, info.name_with_owner, resolved_labels, default_applied)
        duplicates = search_potential_duplicates(
            cwd,
            info.name_with_owner,
            plan["title"],
            args.search_query,
        )
    del plan["body_prefix"]
    plan["mode"] = "plan"
    plan["potential_duplicates"] = duplicates
    return plan


def apply_command(args: argparse.Namespace, cwd: Path) -> dict[str, Any]:
    started = time.monotonic()
    timings_ms: dict[str, float] = {}
    files = attachment_files(args)
    uploaded: list[dict[str, str]] = []
    attachment_warning = ""

    with measure_phase(timings_ms, "github_auth"):
        check_github_auth(cwd)
    with measure_phase(timings_ms, "repository"):
        info = resolve_repository(args, cwd)
    with measure_phase(timings_ms, "labels"):
        resolved_labels, default_applied, _ = resolve_labels(
            cwd,
            info.name_with_owner,
            args.kind,
            args.label,
            no_default_label=args.no_default_label,
        )
    with measure_phase(timings_ms, "plan_revalidation"):
        content = prepare_content(args, resolved_labels=resolved_labels)
        plan = build_plan(args, info.name_with_owner, resolved_labels, default_applied)
        if args.expected_plan_sha256 and plan["plan_sha256"] != args.expected_plan_sha256:
            raise SubmitIssueError(
                "Issue plan changed after preview: "
                f"expected {args.expected_plan_sha256}, got {plan['plan_sha256']}; "
                "re-run plan before apply"
            )
    with measure_phase(timings_ms, "existing_issue_lookup"):
        open_issues = list_matching_open_issues(cwd, plan["repository"], plan["title"])
    if len(open_issues) > 1:
        raise SubmitIssueError("multiple open Issues exist with the same exact title")

    upload_body = plan["body"]
    if files:
        prefix, screenshots = render_issue_body_parts(content, attach_on_create=True)
        upload_body = (prefix + screenshots).rstrip() + "\n"
        if not open_issues:
            validate_creation_attachments(cwd, files)

    if open_issues:
        existing_body = open_issues[0].get("body")
        if files and (
            not isinstance(existing_body, str) or existing_body.rstrip() != plan["body"].rstrip()
        ):
            uploaded = read_creation_attachments(open_issues[0], upload_body, files, content)
            plan["body"] = open_issues[0]["body"]
        verify_issue(open_issues[0], plan)
        issue_reference = str(open_issues[0]["number"])
        issue_action = "reused"
    else:
        with measure_phase(timings_ms, "issue_create"):
            issue_reference, attachment_warning = create_issue(cwd, plan, upload_body, files)
        issue_action = "created"

    with measure_phase(timings_ms, "final_issue_verification"):
        issue = view_issue(cwd, plan["repository"], issue_reference)
        if issue_action == "created" and files:
            if issue.get("url") != issue_reference:
                raise SubmitIssueError("gh issue view returned a different Issue than gh issue create")
            uploaded = read_creation_attachments(issue, upload_body, files, content)
            plan["body"] = issue["body"]
        verify_issue(issue, plan)

    timings_ms["total"] = round((time.monotonic() - started) * 1000, 3)
    result: dict[str, Any] = {
        "mode": "apply",
        "repository": plan["repository"],
        "kind": plan["kind"],
        "labels": plan["labels"],
        "default_label_applied": plan["default_label_applied"],
        "issue_action": issue_action,
        "issue_number": issue.get("number"),
        "issue_url": issue.get("url"),
        "issue_verification": issue_verification_receipt(issue),
        "non_screenshot_sha256": plan["non_screenshot_sha256"],
        "timings_ms": timings_ms,
        "needs_screenshots": plan["needs_screenshots"],
    }
    if files:
        missing = [label for label, _, _ in files[len(uploaded):]]
        result["uploaded_attachments"] = uploaded
        result["missing_attachments"] = missing
        result["needs_screenshots"] = content.screenshots_incomplete or bool(missing)
        if attachment_warning:
            result["attachment_warning"] = attachment_warning
    return result


def resolve_working_directory(args: argparse.Namespace) -> Path:
    base = Path(args.repo_root).resolve() if args.repo_root else Path.cwd().resolve()
    if not base.is_dir():
        raise SubmitIssueError(f"--repo-root directory does not exist: {base}")
    if args.repo or os.environ.get("GH_REPO"):
        return base
    if args.command == "plan" and args.apply_receipt is not None:
        return base
    with optional_git_locks():
        result = run_command(["git", "rev-parse", "--show-toplevel"], cwd=base)
    return Path(result.stdout.strip()).resolve()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Preflight, plan, or submit a GitHub Issue using bundled templates.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("preflight", "plan", "apply"):
        subparser = subparsers.add_parser(command)
        subparser.add_argument("--repo", help="Target repository in owner/repo format")
        subparser.add_argument("--repo-root", help="Working directory or local git checkout")
        subparser.add_argument("--label", action="append", default=[], help="Explicit repository label")
        subparser.add_argument(
            "--no-default-label",
            action="store_true",
            help="Do not automatically apply the kind's default label",
        )
        if command == "preflight":
            subparser.add_argument("--kind", choices=ISSUE_KINDS)
            continue

        subparser.add_argument("--kind", choices=ISSUE_KINDS, required=True)
        subparser.add_argument("--title", required=True)
        subparser.add_argument("--description", default="")
        subparser.add_argument("--reproducible", default="")
        subparser.add_argument("--steps", default="")
        subparser.add_argument("--expected", default="")
        subparser.add_argument("--environment", default="")
        subparser.add_argument("--logs", default="")
        subparser.add_argument("--solution", default="")
        subparser.add_argument("--use-case", default="")
        subparser.add_argument("--context", default="")
        subparser.add_argument("--scope", default="")
        subparser.add_argument("--acceptance", default="")
        subparser.add_argument(
            "--reference",
            action="append",
            default=[],
            metavar="REF_OR_URL [RELATION]",
        )
        subparser.add_argument("--has-screenshots", action="store_true")
        subparser.add_argument(
            "--screenshot",
            action="append",
            nargs=2,
            default=[],
            metavar=("LABEL", "URL"),
        )
        subparser.add_argument("--screenshots-incomplete", action="store_true")
        if command == "plan":
            subparser.add_argument("--search-query", help="Override duplicate search query")
            subparser.add_argument("--verify-issue", type=int, metavar="NUMBER")
            subparser.add_argument("--apply-receipt", metavar="PATH")
        else:
            subparser.add_argument(
                "--screenshot-file",
                action="append",
                nargs=2,
                default=[],
                metavar=("LABEL", "PATH"),
            )
            subparser.add_argument("--expected-plan-sha256", metavar="SHA256")
    return parser


def main() -> int:
    try:
        require_supported_python()
        args = build_parser().parse_args()
        cwd = resolve_working_directory(args)
        if args.command == "preflight":
            result = preflight_command(args, cwd)
        elif args.command == "plan":
            result = plan_command(args, cwd)
        else:
            result = apply_command(args, cwd)
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    except SubmitIssueError as error:
        print(f"submit-issue: error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
