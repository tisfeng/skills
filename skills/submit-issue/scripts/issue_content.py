"""Issue content validation, fixed-template body rendering, and attachment parsing."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any, Sequence
from urllib.parse import urlsplit


ISSUE_KINDS = ("bug", "feature", "dev")
DEFAULT_LABELS = {
    "bug": "bug",
    "feature": "enhancement",
    "dev": "dev",
}
ASSETS_DIR = Path(__file__).resolve().parents[1] / "assets"
TEMPLATE_SPECS: dict[str, tuple[str, tuple[str, ...]]] = {
    "bug": (
        "bug_report_template.md",
        (
            "description",
            "reproducible",
            "steps",
            "expected",
            "solution",
            "environment",
            "logs",
            "references",
            "screenshots",
        ),
    ),
    "feature": (
        "feature_request_template.md",
        (
            "description",
            "use_case",
            "solution",
            "references",
            "screenshots",
        ),
    ),
    "dev": (
        "dev_issue_template.md",
        (
            "context",
            "scope",
            "acceptance",
            "references",
            "screenshots",
        ),
    ),
}
PLACEHOLDER_PATTERN = re.compile(r"\{\{(?P<name>[a-z_]+)\}\}")
SCREENSHOT_NOTICE = (
    "请在 GitHub Issue 页面补充截图或录屏。 / "
    "Please add screenshots or recordings on the GitHub Issue page."
)
GITHUB_ASSET_URL = r"https://github\.com/user-attachments/assets/[A-Za-z0-9-]+"
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm"}
MEDIA_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS
ARCHIVE_OR_LOG_EXTENSIONS = {".zip", ".tar", ".gz", ".tgz", ".7z", ".rar", ".log", ".txt"}
REFERENCE_PATTERNS = (
    re.compile(r"^#[1-9]\d*$"),
    re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[1-9]\d*$"),
    re.compile(
        r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/"
        r"(?:issues|pull)/[1-9]\d*/?$"
    ),
)

_DISALLOWED_BY_KIND: dict[str, tuple[tuple[str, str], ...]] = {
    "bug": (
        ("use_case", "--use-case"),
        ("context", "--context"),
        ("scope", "--scope"),
        ("acceptance", "--acceptance"),
    ),
    "feature": (
        ("reproducible", "--reproducible"),
        ("steps", "--steps"),
        ("expected", "--expected"),
        ("environment", "--environment"),
        ("logs", "--logs"),
        ("context", "--context"),
        ("scope", "--scope"),
        ("acceptance", "--acceptance"),
    ),
    "dev": (
        ("description", "--description"),
        ("reproducible", "--reproducible"),
        ("steps", "--steps"),
        ("expected", "--expected"),
        ("environment", "--environment"),
        ("logs", "--logs"),
        ("solution", "--solution"),
        ("use_case", "--use-case"),
    ),
}


class SubmitIssueError(RuntimeError):
    """Raised when Issue planning or submission is unsafe or invalid."""


@dataclass(frozen=True)
class IssueContent:
    kind: str
    title: str
    labels: tuple[str, ...] = ()
    references: tuple[str, ...] = ()
    screenshots: tuple[tuple[str, str], ...] = ()
    has_screenshots: bool = False
    screenshots_incomplete: bool = False
    description: str = ""
    reproducible: str = ""
    steps: str = ""
    expected: str = ""
    environment: str = ""
    logs: str = ""
    solution: str = ""
    use_case: str = ""
    context: str = ""
    scope: str = ""
    acceptance: str = ""

    @property
    def needs_screenshots(self) -> bool:
        return self.screenshots_incomplete or (self.has_screenshots and not self.screenshots)


def validate_single_line(value: str, label: str) -> None:
    if not value.strip() or len(value.splitlines()) != 1 or re.search(r"[\x00-\x1f\x7f]", value):
        raise SubmitIssueError(f"{label} must be a non-empty single line")


def validate_https_url(url: str, label: str) -> None:
    try:
        parsed = urlsplit(url)
        valid = (
            parsed.scheme == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
        )
    except ValueError:
        valid = False
    if not valid or re.search(r"[\s\x00-\x1f\x7f<>\\]", url):
        raise SubmitIssueError(f"{label} must be a valid HTTPS URL")


def validate_content(content: IssueContent) -> None:
    if content.kind not in ISSUE_KINDS:
        supported = ", ".join(ISSUE_KINDS)
        raise SubmitIssueError(f"unsupported issue kind {content.kind!r}; expected one of: {supported}")

    title = content.title.strip()
    if not title or "\n" in title or "\r" in title or re.search(r"[\x00-\x1f\x7f]", title):
        raise SubmitIssueError("Issue title must be a non-empty single line")
    if len(title) > 256:
        raise SubmitIssueError("Issue title exceeds 256 characters")

    for attr, flag in _DISALLOWED_BY_KIND[content.kind]:
        if getattr(content, attr).strip():
            raise SubmitIssueError(f"{flag} is not supported for issue kind {content.kind!r}")

    if content.kind == "bug":
        if not content.description.strip():
            raise SubmitIssueError("bug issue --description must not be empty")
        validate_single_line(content.reproducible.strip(), "bug issue --reproducible")
        if not content.steps.strip():
            raise SubmitIssueError("bug issue --steps must not be empty")
        if not content.expected.strip():
            raise SubmitIssueError("bug issue --expected must not be empty")
        if not content.environment.strip():
            raise SubmitIssueError("bug issue --environment must not be empty")
    elif content.kind == "feature":
        if not content.description.strip():
            raise SubmitIssueError("feature issue --description must not be empty")
        if not content.use_case.strip():
            raise SubmitIssueError("feature issue --use-case must not be empty")
    elif content.kind == "dev":
        if not content.context.strip():
            raise SubmitIssueError("dev issue --context must not be empty")
        if not content.scope.strip():
            raise SubmitIssueError("dev issue --scope must not be empty")

    seen_labels: set[str] = set()
    for label in content.labels:
        cleaned = label.strip()
        validate_single_line(cleaned, "issue label")
        folded = cleaned.casefold()
        if folded in seen_labels:
            raise SubmitIssueError(f"duplicate issue label: {cleaned!r}")
        seen_labels.add(folded)

    seen_references: set[str] = set()
    for reference in content.references:
        cleaned = reference.strip()
        validate_single_line(cleaned, "reference")
        target = cleaned.split(maxsplit=1)[0]
        if not any(pattern.fullmatch(target) for pattern in REFERENCE_PATTERNS):
            validate_https_url(target, "reference target")
        folded = target.rstrip("/").casefold()
        if folded in seen_references:
            raise SubmitIssueError(f"duplicate reference: {target!r}")
        seen_references.add(folded)

    for label, url in content.screenshots:
        validate_single_line(label, "screenshot label")
        validate_https_url(url, "screenshot URL")


def load_issue_body_template(kind: str) -> str:
    if kind not in TEMPLATE_SPECS:
        raise SubmitIssueError(f"unsupported issue kind: {kind!r}")
    filename, required_fields = TEMPLATE_SPECS[kind]
    template_path = ASSETS_DIR / filename
    try:
        template_text = template_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise SubmitIssueError(f"cannot read bundled issue body template: {template_path}") from error

    placeholders = PLACEHOLDER_PATTERN.findall(template_text)
    if sorted(placeholders) != sorted(required_fields) or len(placeholders) != len(required_fields):
        expected = ", ".join(required_fields)
        raise SubmitIssueError(
            f"bundled issue template {filename} must contain each required placeholder "
            f"exactly once: {expected}"
        )
    return template_text


def escape_image_label(label: str) -> str:
    return re.sub(r"([\\\[\]])", r"\\\1", label)


def _format_references(references: Sequence[str]) -> str:
    if not references:
        return "N/A"
    lines = []
    for reference in references:
        parts = reference.strip().split(maxsplit=1)
        lines.append("- " + " — ".join(parts))
    return "\n".join(lines)


def render_issue_body_parts(
    content: IssueContent,
    *,
    attach_on_create: bool = False,
) -> tuple[str, str]:
    """Return the immutable template prefix and its final screenshot section."""
    validate_content(content)

    screenshots = [
        f"![{escape_image_label(label)}](<{url}>)"
        for label, url in content.screenshots
    ]
    if content.screenshots_incomplete or (content.needs_screenshots and not attach_on_create):
        screenshots.append(SCREENSHOT_NOTICE)

    references_text = _format_references(content.references)
    if content.kind == "bug":
        generated = {
            "description": content.description.strip(),
            "reproducible": content.reproducible.strip(),
            "steps": content.steps.strip(),
            "expected": content.expected.strip(),
            "solution": content.solution.strip() or "N/A",
            "environment": content.environment.strip(),
            "logs": content.logs.strip() or "N/A",
            "references": references_text,
        }
    elif content.kind == "feature":
        generated = {
            "description": content.description.strip(),
            "use_case": content.use_case.strip(),
            "solution": content.solution.strip() or "N/A",
            "references": references_text,
        }
    else:
        generated = {
            "context": content.context.strip(),
            "scope": content.scope.strip(),
            "acceptance": content.acceptance.strip() or "N/A",
            "references": references_text,
        }

    template_prefix, _, suffix = load_issue_body_template(content.kind).partition("{{screenshots}}")
    if suffix.strip():
        raise SubmitIssueError("the screenshot placeholder must end the bundled issue body template")

    prefix = PLACEHOLDER_PATTERN.sub(
        lambda match: generated[match.group("name")],
        template_prefix,
    )
    screenshot_section = "\n\n".join(screenshots)
    if not screenshot_section and not attach_on_create:
        screenshot_section = "N/A"
    return prefix, screenshot_section


def render_issue_body(content: IssueContent) -> str:
    prefix, screenshots = render_issue_body_parts(content)
    return (prefix + screenshots).rstrip() + "\n"


def prepare_content(
    args: argparse.Namespace,
    resolved_labels: Sequence[str] = (),
) -> IssueContent:
    return IssueContent(
        kind=args.kind,
        title=args.title,
        labels=tuple(label.strip() for label in resolved_labels),
        references=tuple(reference.strip() for reference in args.reference),
        screenshots=tuple((label.strip(), url.strip()) for label, url in args.screenshot),
        has_screenshots=args.has_screenshots,
        screenshots_incomplete=args.screenshots_incomplete,
        description=args.description,
        reproducible=args.reproducible,
        steps=args.steps,
        expected=args.expected,
        environment=args.environment,
        logs=args.logs,
        solution=args.solution,
        use_case=args.use_case,
        context=args.context,
        scope=args.scope,
        acceptance=args.acceptance,
    )


def attachment_files(args: argparse.Namespace) -> tuple[tuple[str, Path, bool], ...]:
    raw_items = getattr(args, "screenshot_file", ())
    files: list[tuple[str, Path, bool]] = []
    for label, path_str in raw_items:
        cleaned_label = label.strip()
        validate_single_line(cleaned_label, "attachment label")
        path = Path(path_str).absolute()
        suffix = path.suffix.lower()
        if suffix not in MEDIA_EXTENSIONS:
            if suffix in ARCHIVE_OR_LOG_EXTENSIONS:
                raise SubmitIssueError(
                    f"unsupported attachment file type {suffix!r}: {path}. "
                    "gh issue create --attach only supports images and videos; "
                    "summarize log contents in --logs or upload archive files on the GitHub web UI."
                )
            raise SubmitIssueError(f"unsupported attachment file type: {path}")
        files.append((cleaned_label, path, suffix in VIDEO_EXTENSIONS))

    if len(files) > 50:
        raise SubmitIssueError("--screenshot-file accepts at most 50 files")

    image_labels = [label for label, _, is_video in files if not is_video]
    if len(set(image_labels)) != len(image_labels):
        raise SubmitIssueError("--screenshot-file image labels must be distinct")

    return tuple(files)


def read_creation_attachments(
    issue: dict[str, Any],
    upload_body: str,
    files: Sequence[tuple[str, Path, bool]],
    content: IssueContent,
) -> list[dict[str, str]]:
    """Accept only the ordered image/video suffix GitHub CLI appends to the frozen body."""
    body = issue.get("body")
    if not isinstance(body, str):
        raise SubmitIssueError("Issue body differs from the planned body for attachment creation")
    normalized_body = body.replace("\r\n", "\n")
    stripped_upload = upload_body.rstrip()
    if normalized_body.rstrip() == stripped_upload:
        return []
    prefix = stripped_upload + "\n\n"
    if not normalized_body.startswith(prefix):
        raise SubmitIssueError("Issue body differs from the planned body for attachment creation")

    tail = normalized_body[len(prefix):].rstrip()
    paragraphs = tail.split("\n\n") if tail else []
    if len(paragraphs) > len(files):
        raise SubmitIssueError("Issue body contains more attachments than requested")

    urls = {url for _, url in content.screenshots}
    uploaded: list[dict[str, str]] = []
    for paragraph, (label, _, is_video) in zip(paragraphs, files):
        if is_video:
            match = re.fullmatch(rf"({GITHUB_ASSET_URL})", paragraph)
        else:
            alt = re.escape(escape_image_label(label))
            match = re.fullmatch(rf"!\[{alt}\]\(({GITHUB_ASSET_URL})\)", paragraph)
        if not match or match[1] in urls:
            raise SubmitIssueError(
                f"Issue body does not contain the expected GitHub attachment for {label!r}"
            )
        urls.add(match[1])
        uploaded.append(
            {
                "label": label,
                "url": match[1],
                "kind": "video" if is_video else "image",
            }
        )
    return uploaded
