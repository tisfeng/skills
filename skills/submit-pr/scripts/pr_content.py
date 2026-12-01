"""PR content validation, fixed-template body rendering, and media parsing."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any, Sequence
from urllib.parse import urlsplit


PR_BODY_TEMPLATE_PATH = Path(__file__).resolve().parents[1] / "assets" / "pull_request_template.md"
PR_BODY_TEMPLATE_FIELDS = ("context", "changes", "issues", "verification", "media_heading", "media")
PR_BODY_TEMPLATE_PLACEHOLDER = re.compile(r"\{\{(?P<name>[a-z_]+)\}\}")
UI_SCREENSHOT_NOTICE = "请在 GitHub PR 页面补充截图。 / Please add screenshots on the GitHub PR page."
UI_MEDIA_NOTICE = (
    "请在 GitHub PR 页面补充验证截图或录屏。 / "
    "Please add verification screenshots or recordings on the GitHub PR page."
)
GITHUB_ASSET_URL = r"https://github\.com/user-attachments/assets/[A-Za-z0-9-]+"
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm"}
ISSUE_PATTERNS = (
    re.compile(r"^#[1-9]\d*$"),
    re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/issues/[1-9]\d*/?$"),
    re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[1-9]\d*$"),
)
RELATED_PR_PATTERN = re.compile(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/[1-9]\d*/?")
AUTO_CLOSE_PATTERN = re.compile(
    r"(?i)\b(?:fix(?:e[sd])?|close[sd]?|resolve[sd]?)\s*:?[ \t]+"
    r"(?:#[1-9]\d*|https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/issues/[1-9]\d*|"
    r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[1-9]\d*)"
)
TITLE_PATTERN = re.compile(
    r"^(?:feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)"
    r"(?:\([a-z0-9][a-z0-9._/-]*\))?!?:\s+\S.*$"
)


class SubmitPRError(RuntimeError):
    """Raised when PR planning or submission is unsafe."""


@dataclass(frozen=True)
class MediaAttachment:
    kind: str
    label: str
    source: str


class AppendMedia(argparse.Action):
    """Keep argument order when image and video flags share a destination."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: Sequence[str],
        option_string: str | None = None,
    ) -> None:
        kind = "video" if option_string in ("--video", "--video-file") else "screenshot"
        label, source = values
        if self.dest == "media":
            source = source.strip()
        items = getattr(namespace, self.dest)
        setattr(namespace, self.dest, [*items, MediaAttachment(kind, label.strip(), source)])


@dataclass(frozen=True)
class PRContent:
    title: str
    context: str
    changes: str
    verification: str
    issues: tuple[str, ...]
    ui_change: bool
    draft: bool
    issue_policy: str = "neutral"
    related_prs: tuple[tuple[str, str], ...] = ()
    media: tuple[MediaAttachment, ...] = ()
    media_files: tuple[MediaAttachment, ...] = ()
    media_incomplete: bool = False
    use_media_heading: bool = False

    @property
    def needs_media(self) -> bool:
        return self.media_incomplete or bool(self.media_files) or (self.ui_change and not self.media)


def validate_single_line(value: str, label: str) -> None:
    if not value.strip() or len(value.splitlines()) != 1 or re.search(r"[\x00-\x1f\x7f]", value):
        raise SubmitPRError(f"{label} must be a non-empty single line")


def validate_content(content: PRContent) -> None:
    title = content.title.strip()
    if not title or "\n" in title or "\r" in title:
        raise SubmitPRError("PR title must be a non-empty single line")
    if len(title) > 256:
        raise SubmitPRError("PR title exceeds 256 characters")
    if TITLE_PATTERN.fullmatch(title) is None:
        raise SubmitPRError("PR title must use Angular-style type(scope): subject")
    for name in ("context", "changes", "verification"):
        if not getattr(content, name).strip():
            raise SubmitPRError(f"PR {name} must not be empty")

    references: set[str] = set()
    for issue in content.issues:
        validate_single_line(issue.strip(), "linked Issue")
        ref = issue.split(maxsplit=1)[0]
        if not any(pattern.fullmatch(ref) for pattern in ISSUE_PATTERNS):
            raise SubmitPRError(f"unsupported linked Issue reference: {issue!r}")
        key = ref.rstrip("/").casefold()
        if key in references:
            raise SubmitPRError("duplicate linked Issue reference")
        references.add(key)

    references.clear()
    for url, relationship in content.related_prs:
        if RELATED_PR_PATTERN.fullmatch(url) is None:
            raise SubmitPRError(f"expected a GitHub pull request URL: {url!r}")
        validate_single_line(relationship, "PR relationship")
        key = url.rstrip("/").casefold()
        if key in references:
            raise SubmitPRError("duplicate related PR reference")
        references.add(key)

    for item in content.media:
        validate_single_line(item.label, f"{item.kind} label")
        url = item.source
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
            raise SubmitPRError(f"{item.kind} URL must be a valid HTTPS URL")


def load_pr_body_template() -> str:
    try:
        template_text = PR_BODY_TEMPLATE_PATH.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise SubmitPRError(f"cannot read bundled PR body template: {PR_BODY_TEMPLATE_PATH}") from error
    if sorted(PR_BODY_TEMPLATE_PLACEHOLDER.findall(template_text)) != sorted(PR_BODY_TEMPLATE_FIELDS):
        expected = ", ".join(PR_BODY_TEMPLATE_FIELDS)
        raise SubmitPRError(
            f"bundled PR body template must contain each required placeholder exactly once: {expected}"
        )
    return template_text


def escape_image_label(label: str) -> str:
    return re.sub(r"([\\\[\]])", r"\\\1", label)


def render_media(item: MediaAttachment) -> str:
    label = escape_image_label(item.label)
    if item.kind == "screenshot":
        return f"![{label}](<{item.source}>)"
    if re.fullmatch(GITHUB_ASSET_URL, item.source):
        return item.source
    return f"[{label}](<{item.source}>)"


def render_pr_body_parts(content: PRContent, *, attach_on_create: bool = False) -> tuple[str, str]:
    """Return the immutable template prefix and its final media section."""
    validate_content(content)
    links = [f"- {' — '.join(issue.split(maxsplit=1))}" for issue in content.issues]
    links.extend(f"- {url} — {relationship}" for url, relationship in content.related_prs)
    media = [render_media(item) for item in content.media]
    if content.media_incomplete or (content.needs_media and not attach_on_create):
        media.append(UI_MEDIA_NOTICE if content.use_media_heading else UI_SCREENSHOT_NOTICE)
    generated = {
        "context": content.context.strip(),
        "changes": content.changes.strip(),
        "issues": "\n".join(links),
        "verification": content.verification.strip(),
        "media_heading": "验证附件 / Verification Media" if content.use_media_heading else "截图 / Screenshots",
    }
    template_prefix, _, suffix = load_pr_body_template().partition("{{media}}")
    if suffix.strip():
        raise SubmitPRError("the media placeholder must end the bundled PR body template")
    prefix = PR_BODY_TEMPLATE_PLACEHOLDER.sub(lambda m: generated[m.group("name")], template_prefix)
    media_section = "\n\n".join(media)
    if not media_section and not attach_on_create:
        media_section = "N/A"
    if content.issue_policy == "forbid" and AUTO_CLOSE_PATTERN.search(prefix + media_section):
        raise SubmitPRError("PR body contains a GitHub auto-closing Issue reference")
    return prefix, media_section


def render_pr_body(content: PRContent) -> str:
    prefix, media = render_pr_body_parts(content)
    return (prefix + media).rstrip() + "\n"


def validate_media_file_options(files: Sequence[MediaAttachment], issue_policy: str) -> None:
    if len(files) > 50:
        raise SubmitPRError("at most 50 files can be attached with --screenshot-file and --video-file")
    for item in files:
        validate_single_line(item.label, f"{item.kind} label")
        if issue_policy == "forbid" and AUTO_CLOSE_PATTERN.search(item.label):
            raise SubmitPRError(f"{item.kind} label contains a GitHub auto-closing Issue reference")
        extensions = VIDEO_EXTENSIONS if item.kind == "video" else IMAGE_EXTENSIONS
        if Path(item.source).suffix.lower() not in extensions:
            raise SubmitPRError(f"unsupported {item.kind} file type: {item.source}")
    if len({(item.kind, item.label) for item in files}) != len(files):
        raise SubmitPRError("attachment file labels must be distinct within each media type")


def prepare_content(args: argparse.Namespace) -> PRContent:
    media = tuple(args.media)
    files = tuple(args.media_files)
    validate_media_file_options(files, args.issue_policy)
    return PRContent(
        title=args.title,
        context=args.context,
        changes=args.changes,
        verification=args.verification,
        issues=tuple(issue.strip() for issue in args.issue),
        ui_change=args.ui_change,
        draft=args.draft,
        issue_policy=args.issue_policy,
        related_prs=tuple((url.strip(), reason.strip()) for url, reason in args.related_pr),
        media=media,
        media_files=files,
        media_incomplete=args.screenshots_incomplete or args.media_incomplete,
        use_media_heading=args.media_incomplete or any(item.kind == "video" for item in (*media, *files)),
    )


def normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n")


def read_creation_attachments(
    pr: dict[str, Any],
    upload_body: str,
    files: Sequence[MediaAttachment],
    content: PRContent,
) -> list[dict[str, str]]:
    """Match the ordered suffix since GitHub CLI stops at the first failed upload."""
    body = pr.get("body")
    prefix = normalize_newlines(upload_body).rstrip() + "\n\n"
    if not isinstance(body, str):
        raise SubmitPRError("PR body differs from the planned body for attachment creation")
    normalized_body = normalize_newlines(body)
    if not normalized_body.startswith(prefix):
        raise SubmitPRError("PR body differs from the planned body for attachment creation")
    paragraphs = normalized_body[len(prefix):].rstrip().split("\n\n")
    if len(paragraphs) > len(files):
        raise SubmitPRError("PR body contains more attachments than requested")
    urls = {item.source for item in content.media}
    uploaded = []
    for paragraph, item in zip(paragraphs, files):
        pattern = rf"({GITHUB_ASSET_URL})"
        if item.kind == "screenshot":
            pattern = rf"!\[{re.escape(escape_image_label(item.label))}\]\({pattern}\)"
        match = re.fullmatch(pattern, paragraph)
        if not match or match[1] in urls:
            raise SubmitPRError(
                f"PR body does not contain the expected GitHub {item.kind} attachment for {item.label!r}"
            )
        urls.add(match[1])
        uploaded.append({"kind": item.kind, "label": item.label, "url": match[1]})
    return uploaded


def normalize_cli_media_body(body: str, prefix: str, original_notice: str | None) -> str:
    """Accept equivalent image markup and the original CLI notice placement."""
    body = normalize_newlines(body)
    prefix = normalize_newlines(prefix)
    if not body.startswith(prefix):
        return body
    media = re.sub(
        rf"^(!\[(?:\\.|[^\]\\\n])*\])\(({GITHUB_ASSET_URL})\)$",
        r"\1(<\2>)",
        body[len(prefix):],
        flags=re.MULTILINE,
    )
    paragraphs = media.rstrip().split("\n\n")
    if original_notice is not None and paragraphs.count(original_notice) == 1:
        paragraphs.remove(original_notice)
        paragraphs.append(original_notice)
    return prefix + "\n\n".join(paragraphs)
