#!/usr/bin/env python3
"""Plan and safely create or reuse a GitHub pull request from any Git checkout."""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, replace
import difflib
from functools import lru_cache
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
from urllib.parse import urlsplit


TEMPLATE_PATH = Path(__file__).resolve().parents[1] / "assets" / "pull_request_template.md"
UI_SCREENSHOT_NOTICE = "请在 GitHub PR 页面补充截图。 / Please add screenshots on the GitHub PR page."
UI_MEDIA_NOTICE = (
    "请在 GitHub PR 页面补充验证截图或录屏。 / "
    "Please add verification screenshots or recordings on the GitHub PR page."
)
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}
VIDEO_EXTS = {".mp4", ".mov", ".webm"}
UPLOAD_PERMISSIONS = {"ADMIN", "MAINTAIN", "WRITE"}
PR_JSON_FIELDS = (
    "number,title,url,body,baseRefName,headRefName,headRefOid,"
    "headRepository,headRepositoryOwner,isCrossRepository,isDraft,state,closingIssuesReferences"
)
PR_VIEW_FIELDS = f"{PR_JSON_FIELDS},updatedAt,baseRefOid,commits,files"
SECTION_HEADING_KEYS = {
    "背景 / context": "context",
    "变更内容 / changes": "changes",
    "关联 issue / linked issues": "issues",
    "验证 / verification": "verification",
    "截图 / screenshots": "media",
    "验证附件 / verification media": "media",
}
REPLACEABLE_SECTIONS = ("context", "changes", "issues", "verification")
FENCE_LINE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
ATX_HEADING_RE = re.compile(r"^ {0,3}#{1,6}(?:[ \t]|$)")
HEADING2_RE = re.compile(r"^ {0,3}##(?:[ \t]+(.*?))?[ \t]*$")
BLOCKQUOTE_RE = re.compile(r"^ {0,3}> ?")
COMMENT_BLOCK_START_RE = re.compile(r"^ {0,3}<!--")
THEMATIC_BREAK_RE = re.compile(r"^ {0,3}(?:(?:-[ \t]*){3,}|(?:\*[ \t]*){3,}|(?:_[ \t]*){3,})$")
LIST_ITEM_RE = re.compile(r"^( {0,3}(?:[-+*]|\d{1,9}[.)]))(?:([ \t]+)|$)")
LIST_INTERRUPT_RE = re.compile(r"^ {0,3}(?:[-+*]|1[.)])[ \t]")
REF_DEF_LINE1_RE = re.compile(
    r"^ {0,3}\[([^\]\\]*(?:\\.[^\]\\]*)*)\]:[ \t]*(?:<([^\n<>]*)>|([^\s<>]+))(?:[ \t]+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?[ \t]*$"
)
REF_DEF_WRAP_RE = re.compile(
    r"^ {0,3}\[([^\]\\]*(?:\\.[^\]\\]*)*)\]:[ \t]*\n[ \t]*(?:<([^\n<>]*)>|([^\s<>]+))(?:[ \t]+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?[ \t]*$"
)
BACKTICK_TOKEN_RE = re.compile(r"`([^`\n]+)`")
PATH_SUFFIX_RE = re.compile(r"\.(?:py|swift|m|mm|h|hpp|c|cpp|ts|tsx|js|jsx|md|json|ya?ml|sh|toml|txt)$", re.IGNORECASE)
IDENT_TOKEN_RE = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_]{3,}|[A-Za-z0-9_]+\.[A-Za-z0-9_]+)$")
TITLE_RE = re.compile(
    r"^(?:feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)"
    r"(?:\([a-z0-9][a-z0-9._/-]*\))?!?:\s+\S.*$"
)
ISSUE_RES = (
    re.compile(r"^#[1-9]\d*$"),
    re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/issues/[1-9]\d*/?$"),
    re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[1-9]\d*$"),
)
RELATED_PR_RE = re.compile(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/[1-9]\d*/?")
AUTO_CLOSE_RE = re.compile(
    r"(?i)\b(?:fix(?:e[sd])?|close[sd]?|resolve[sd]?)\s*:?[ \t]+"
    r"(?:#[1-9]\d*|https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/issues/[1-9]\d*|"
    r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[1-9]\d*)"
)
GITHUB_REMOTE_RES = (
    re.compile(r"^git@github\.com:(?P<repo>.+?)(?:\.git)?$"),
    re.compile(r"^ssh://git@github\.com/(?P<repo>.+?)(?:\.git)?$"),
    re.compile(r"^https://github\.com/(?P<repo>.+?)(?:\.git)?/?$"),
)


class SubmitPRError(RuntimeError):
    """Raised when PR planning or submission is unsafe or invalid."""


@dataclass(frozen=True)
class MediaAttachment:
    kind: str
    label: str
    source: str


class AppendMedia(argparse.Action):
    """Keep argument order when image and video flags share a destination."""

    def __call__(self, parser: Any, ns: argparse.Namespace, values: Sequence[str], option_string: str | None = None) -> None:
        kind = "video" if option_string in ("--video", "--video-file") else "screenshot"
        label, source = values
        items = getattr(ns, self.dest)
        setattr(ns, self.dest, [*items, MediaAttachment(kind, label.strip(), source.strip() if self.dest == "media" else source)])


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


@dataclass(frozen=True)
class RepositoryInfo:
    name_with_owner: str
    default_branch: str
    is_fork: bool
    parent: str | None
    viewer_permission: str | None = None

    @property
    def root(self) -> str:
        return self.parent or self.name_with_owner


@dataclass(frozen=True)
class RepositoryContext:
    base_repository: str
    base_remote: str
    base_branch: str
    head_repository: str
    head_remote: str
    head_push_url: str
    default_branch: str
    current_branch: str | None
    base_viewer_permission: str | None = None
    base_explicit: bool = True

    @property
    def cross_repository(self) -> bool:
        return self.base_repository.casefold() != self.head_repository.casefold()


@lru_cache(maxsize=1)
def branch_policy() -> dict[str, Any]:
    path = Path(__file__).resolve().parents[2] / "git-commit" / "scripts" / "branch_name.py"
    if not path.is_file():
        raise SubmitPRError("Missing git-commit naming dependency; install the complete git-commit skill beside this skill")
    ns: dict[str, Any] = {"__file__": str(path), "__name__": "shared_branch_naming"}
    # Compile/exec directly so sibling skill directories never gain __pycache__.
    exec(compile(path.read_bytes(), str(path), "exec"), ns)
    return ns


@contextmanager
def optional_git_locks() -> Iterator[None]:
    prev = os.environ.get("GIT_OPTIONAL_LOCKS")
    os.environ["GIT_OPTIONAL_LOCKS"] = "0"
    try:
        yield
    finally:
        if prev is None:
            os.environ.pop("GIT_OPTIONAL_LOCKS", None)
        else:
            os.environ["GIT_OPTIONAL_LOCKS"] = prev


def run_command(cmd: Sequence[str], *, cwd: Path, check: bool = True) -> subprocess.CompletedProcess[str]:
    res = subprocess.run(list(cmd), cwd=cwd, check=False, capture_output=True, text=True)
    if check and res.returncode != 0:
        detail = res.stderr.strip() or res.stdout.strip()
        raise SubmitPRError(f"command failed ({res.returncode}): {' '.join(cmd)}\n{detail}")
    return res


def run_json(cmd: Sequence[str], *, cwd: Path) -> Any:
    res = run_command(cmd, cwd=cwd)
    try:
        return json.loads(res.stdout)
    except json.JSONDecodeError as err:
        raise SubmitPRError(f"command did not return valid JSON: {' '.join(cmd)}") from err


def git_out(repo_root: Path, *args: str) -> str:
    return run_command(["git", *args], cwd=repo_root).stdout.strip()


def is_ancestor(repo_root: Path, ancestor: str, descendant: str) -> bool:
    return run_command(["git", "merge-base", "--is-ancestor", ancestor, descendant], cwd=repo_root, check=False).returncode == 0


def validate_single_line(value: str, label: str) -> None:
    if not value.strip() or len(value.splitlines()) != 1 or re.search(r"[\x00-\x1f\x7f]", value):
        raise SubmitPRError(f"{label} must be a non-empty single line")


def normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def body_fingerprint(body: str) -> str:
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def bodies_equal(left: str, right: str) -> bool:
    ln = normalize_newlines(left)
    rn = normalize_newlines(right)
    if ln.endswith("\n"):
        ln = ln[:-1]
    if rn.endswith("\n"):
        rn = rn[:-1]
    return ln == rn


def validate_title_text(title: str) -> str:
    cleaned = title.strip()
    if not cleaned or "\n" in cleaned or "\r" in cleaned or len(cleaned) > 256:
        raise SubmitPRError("PR title must be a non-empty single line <= 256 characters")
    if TITLE_RE.fullmatch(cleaned) is None:
        raise SubmitPRError("PR title must use Angular-style type(scope): subject")
    return cleaned


def validate_issues_and_media(
    issues: Sequence[str],
    related_prs: Sequence[tuple[str, str]],
    media: Sequence[MediaAttachment],
) -> None:
    seen: set[str] = set()
    for issue in issues:
        validate_single_line(issue, "linked Issue")
        ref = issue.split(maxsplit=1)[0]
        if not any(p.fullmatch(ref) for p in ISSUE_RES):
            raise SubmitPRError(f"unsupported linked Issue reference: {issue!r}")
        key = ref.rstrip("/").casefold()
        if key in seen:
            raise SubmitPRError("duplicate linked Issue reference")
        seen.add(key)

    seen.clear()
    for url, rel in related_prs:
        if RELATED_PR_RE.fullmatch(url) is None:
            raise SubmitPRError(f"expected a GitHub pull request URL: {url!r}")
        validate_single_line(rel, "PR relationship")
        key = url.rstrip("/").casefold()
        if key in seen:
            raise SubmitPRError("duplicate related PR reference")
        seen.add(key)

    for item in media:
        validate_single_line(item.label, f"{item.kind} label")
        try:
            parsed = urlsplit(item.source)
            ok = parsed.scheme == "https" and bool(parsed.hostname) and parsed.username is None and parsed.password is None
        except ValueError:
            ok = False
        if not ok or re.search(r"[\s\x00-\x1f\x7f<>\\]", item.source):
            raise SubmitPRError(f"{item.kind} URL must be a valid HTTPS URL")


def validate_content(content: PRContent) -> None:
    title = validate_title_text(content.title)
    if content.issue_policy == "forbid" and AUTO_CLOSE_RE.search(title):
        raise SubmitPRError("PR title contains a GitHub auto-closing Issue reference")
    for field in ("context", "changes", "verification"):
        if not getattr(content, field).strip():
            raise SubmitPRError(f"PR {field} must not be empty")
    validate_issues_and_media(content.issues, content.related_prs, content.media)


def render_issue_links(issues: Sequence[str], related_prs: Sequence[tuple[str, str]]) -> str:
    links = [f"- {' — '.join(issue.split(maxsplit=1))}" for issue in issues]
    links.extend(f"- {url} — {rel}" for url, rel in related_prs)
    return "\n".join(links)


def render_media_items(
    media: Sequence[MediaAttachment],
    *,
    include_notice: bool,
    use_media_heading: bool,
) -> list[str]:
    media_items: list[str] = []
    for item in media:
        escaped = re.sub(r"([\\\[\]])", r"\\\1", item.label)
        if item.kind == "screenshot":
            media_items.append(f"![{escaped}](<{item.source}>)")
        elif re.fullmatch(r"https://github\.com/user-attachments/assets/[A-Za-z0-9-]+", item.source):
            media_items.append(item.source)
        else:
            media_items.append(f"[{escaped}](<{item.source}>)")
    if include_notice:
        media_items.append(UI_MEDIA_NOTICE if use_media_heading else UI_SCREENSHOT_NOTICE)
    return media_items


def render_pr_body(content: PRContent, *, attach_on_create: bool = False) -> str:
    validate_content(content)
    media_items = render_media_items(
        content.media,
        include_notice=content.media_incomplete or (content.needs_media and not attach_on_create),
        use_media_heading=content.use_media_heading,
    )
    media_section = "\n\n".join(media_items) or ("" if attach_on_create else "N/A")
    values = {
        "context": content.context.strip(),
        "changes": content.changes.strip(),
        "issues": render_issue_links(content.issues, content.related_prs),
        "verification": content.verification.strip(),
        "media_heading": "验证附件 / Verification Media" if content.use_media_heading else "截图 / Screenshots",
        "media": media_section,
    }
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    body = re.sub(r"\{\{([a-z_]+)\}\}", lambda m: values[m.group(1)], template).rstrip() + "\n"
    if content.issue_policy == "forbid" and AUTO_CLOSE_RE.search(body):
        raise SubmitPRError("PR body contains a GitHub auto-closing Issue reference")
    return body


def prepare_content(args: argparse.Namespace) -> PRContent:
    files = tuple(args.media_files)
    if len(files) > 50:
        raise SubmitPRError("at most 50 files can be attached with --screenshot-file and --video-file")
    for item in files:
        validate_single_line(item.label, f"{item.kind} label")
        if args.issue_policy == "forbid" and AUTO_CLOSE_RE.search(item.label):
            raise SubmitPRError(f"{item.kind} label contains a GitHub auto-closing Issue reference")
        exts = VIDEO_EXTS if item.kind == "video" else IMAGE_EXTS
        if Path(item.source).suffix.lower() not in exts:
            raise SubmitPRError(f"unsupported {item.kind} file type: {item.source}")
    if len({(item.kind, item.label) for item in files}) != len(files):
        raise SubmitPRError("attachment file labels must be distinct within each media type")

    media = tuple(args.media)
    return PRContent(
        title=args.title, context=args.context, changes=args.changes, verification=args.verification,
        issues=tuple(i.strip() for i in args.issue), ui_change=args.ui_change, draft=args.draft,
        issue_policy=args.issue_policy, related_prs=tuple((u.strip(), r.strip()) for u, r in args.related_pr),
        media=media, media_files=files,
        media_incomplete=args.screenshots_incomplete or args.media_incomplete,
        use_media_heading=args.media_incomplete or any(i.kind == "video" for i in (*media, *files)),
    )


@dataclass(frozen=True)
class PRSection:
    heading_line: str
    title: str
    key: str | None
    raw_after: str

    @property
    def content(self) -> str:
        return normalize_newlines(self.raw_after).strip("\n")


@dataclass(frozen=True)
class ParsedPRBody:
    preamble: str
    sections: tuple[PRSection, ...]
    duplicate_keys: tuple[str, ...]

    @property
    def is_template(self) -> bool:
        return not self.duplicate_keys and any(s.key is not None for s in self.sections)

    def by_key(self) -> dict[str, PRSection]:
        return {s.key: s for s in self.sections if s.key is not None}


def _column_after(text: str, start_col: int = 0) -> int:
    col = start_col
    for ch in text:
        col += (4 - (col % 4)) if ch == "\t" else 1
    return col


def _leading_columns(line: str) -> int:
    col = 0
    for ch in line:
        if ch == " ":
            col += 1
        elif ch == "\t":
            col += 4 - (col % 4)
        else:
            break
    return col


def _strip_indent_cols(line: str, cols: int) -> str:
    col = 0
    for i, ch in enumerate(line):
        if ch == " ":
            col += 1
        elif ch == "\t":
            tab_end = col + (4 - (col % 4))
            if tab_end > cols:
                return (" " * (tab_end - cols)) + line[i + 1 :]
            col = tab_end
        else:
            return line[i:]
        if col >= cols:
            return line[i + 1 :]
    return ""


def _flush_gfm_paragraph(
    p_lines: list[tuple[int, str]],
    *,
    allow_headings: bool,
    ref_defs: dict[str, str] | None = None,
    vis_blocks: list[str] | None = None,
) -> list[tuple[int, str, bool, str]]:
    if not p_lines:
        return []
    out: list[tuple[int, str, bool, str]] = []
    def_idx = 0
    # GFM link reference definitions can only appear before paragraph prose, not interrupting prose lines.
    if ref_defs is not None:
        while def_idx < len(p_lines):
            consumed = 0
            m = REF_DEF_LINE1_RE.match(p_lines[def_idx][1])
            if m and m.group(1).strip():
                consumed = 1
            elif def_idx + 1 < len(p_lines):
                wm = REF_DEF_WRAP_RE.match(f"{p_lines[def_idx][1]}\n{p_lines[def_idx + 1][1]}")
                if wm and wm.group(1).strip():
                    m = wm
                    consumed = 2
            if not consumed or m is None:
                break
            key = " ".join(m.group(1).split()).casefold()
            dest = m.group(2) if m.group(2) is not None else m.group(3)
            # GFM gives precedence to the first matching link reference definition.
            ref_defs.setdefault(key, dest)
            for k in range(def_idx, def_idx + consumed):
                off_k, ln_k = p_lines[k]
                out.append((off_k, ln_k, allow_headings, ""))
            def_idx += consumed

    rem = p_lines[def_idx:]
    if not rem:
        return out

    # Scan remaining consecutive paragraph lines together so multi-line inline code spans hide `<!--`.
    para_text = "\n".join(line for _, line in rem)
    vis_per_line: list[list[str]] = [[] for _ in rem]
    cur_line = 0

    def advance(chunk: str, *, emit: bool) -> None:
        nonlocal cur_line
        parts = chunk.split("\n")
        if emit:
            if parts[0]:
                vis_per_line[cur_line].append(parts[0])
            for part in parts[1:]:
                cur_line += 1
                if part:
                    vis_per_line[cur_line].append(part)
        else:
            # Preserve token boundaries so skipped inline comments/code spans cannot glue `!` to `[...]`.
            vis_per_line[cur_line].append("\x00")
            cur_line += len(parts) - 1
            if len(parts) > 1:
                vis_per_line[cur_line].append("\x00")

    pos = 0
    n = len(para_text)
    while pos < n:
        ch = para_text[pos]
        if ch == "\\" and pos + 1 < n:
            advance(para_text[pos : pos + 2], emit=True)
            pos += 2
        elif ch == "`":
            run = 1
            while pos + run < n and para_text[pos + run] == "`":
                run += 1
            close = re.search(rf"(?<!`){'`' * run}(?!`)", para_text[pos + run:])
            if close:
                end_pos = pos + run + close.end()
                advance(para_text[pos:end_pos], emit=False)
                pos = end_pos
            else:
                advance(para_text[pos : pos + run], emit=True)
                pos += run
        elif para_text.startswith("<!--", pos):
            end = para_text.find("-->", pos + 4)
            if end != -1:
                advance(para_text[pos : end + 3], emit=False)
                pos = end + 3
            else:
                advance("<!--", emit=True)
                pos += 4
        else:
            nxt_tick = para_text.find("`", pos)
            nxt_cmt = para_text.find("<!--", pos)
            nxt_esc = para_text.find("\\", pos)
            candidates = [i for i in (nxt_tick, nxt_cmt, nxt_esc) if i != -1]
            stop = min(candidates) if candidates else n
            if stop == pos:
                advance(para_text[pos], emit=True)
                pos += 1
            else:
                advance(para_text[pos:stop], emit=True)
                pos = stop

    rem_vis = ["".join(parts) for parts in vis_per_line]
    if vis_blocks is not None:
        block_str = "\n".join(rem_vis)
        if block_str:
            vis_blocks.append(block_str)
    out.extend(
        (off, line, allow_headings, vis_str)
        for (off, line), vis_str in zip(rem, rem_vis)
    )
    return out


def _is_lazy_continuation_line(line: str) -> bool:
    return bool(
        line.strip()
        and not FENCE_LINE_RE.match(line)
        and not COMMENT_BLOCK_START_RE.match(line)
        and not ATX_HEADING_RE.match(line)
        and not THEMATIC_BREAK_RE.match(line)
        and not BLOCKQUOTE_RE.match(line)
        and not LIST_ITEM_RE.match(line)
    )


def _step_container_state(
    sub_ln: str,
    sub_fence: tuple[str, int] | None,
    sub_comment: bool,
    sub_para_open: bool,
) -> tuple[tuple[str, int] | None, bool, bool]:
    # Track inner blockquote/list block state so lazy continuation only extends real paragraphs.
    if sub_comment:
        return sub_fence, ("-->" not in sub_ln), False
    if sub_fence is None:
        while True:
            if BLOCKQUOTE_RE.match(sub_ln):
                sub_ln = BLOCKQUOTE_RE.sub("", sub_ln, count=1)
                sub_para_open = False
                continue
            if (not sub_para_open or LIST_INTERRUPT_RE.match(sub_ln)) and (nm := LIST_ITEM_RE.match(sub_ln)):
                m_col = _column_after(nm.group(1))
                nws = nm.group(2) or ""
                nws_cols = _column_after(nws, m_col) - m_col
                c_col = m_col + 1 if not nws or nws_cols >= 5 else m_col + nws_cols
                sub_ln = _strip_indent_cols((" " * m_col) + sub_ln[len(nm.group(1)):], c_col)
                sub_para_open = False
                continue
            break
    fm = FENCE_LINE_RE.match(sub_ln)
    if fm and (sub_fence is not None or not (fm.group(1)[0] == "`" and "`" in sub_ln[fm.end():])):
        marker, trailing = fm.group(1), sub_ln[fm.end():]
        if sub_fence is None:
            return (marker[0], len(marker)), False, False
        if marker[0] == sub_fence[0] and len(marker) >= sub_fence[1] and not trailing.strip():
            return None, False, False
    if sub_fence is not None:
        return sub_fence, False, False
    if (
        not sub_ln.strip()
        or ATX_HEADING_RE.match(sub_ln)
        or THEMATIC_BREAK_RE.match(sub_ln)
    ):
        return None, False, False
    if COMMENT_BLOCK_START_RE.match(sub_ln):
        return None, ("-->" not in sub_ln), False
    if not sub_para_open and _leading_columns(sub_ln) >= 4:
        return None, False, False
    return None, False, True


def _iter_gfm_lines_from_items(
    items: Sequence[tuple[int, str]],
    *,
    allow_headings: bool = True,
    ref_defs: dict[str, str] | None = None,
    vis_blocks: list[str] | None = None,
    _depth: int = 0,
) -> Iterator[tuple[int, str, bool, str]]:
    in_fence: tuple[str, int] | None = None
    in_comment = False
    para: list[tuple[int, str]] = []
    idx = 0
    total = len(items)

    def flush_para() -> list[tuple[int, str, bool, str]]:
        flushed = _flush_gfm_paragraph(para, allow_headings=allow_headings, ref_defs=ref_defs, vis_blocks=vis_blocks)
        para.clear()
        return flushed

    while idx < total:
        offset, line = items[idx]
        if in_comment:
            in_comment = "-->" not in line
            yield offset, line, False, ""
            idx += 1
            continue

        fm = FENCE_LINE_RE.match(line)
        if fm and (in_fence is not None or not (fm.group(1)[0] == "`" and "`" in line[fm.end():])):
            marker, trailing = fm.group(1), line[fm.end():]
            if in_fence is None:
                yield from flush_para()
                in_fence = (marker[0], len(marker))
                yield offset, line, False, ""
                idx += 1
                continue
            if marker[0] == in_fence[0] and len(marker) >= in_fence[1] and not trailing.strip():
                in_fence = None
                yield offset, line, False, ""
                idx += 1
                continue
        if in_fence is not None:
            yield offset, line, False, ""
            idx += 1
            continue

        if not line.strip():
            yield from flush_para()
            yield offset, line, False, ""
            idx += 1
            continue

        if COMMENT_BLOCK_START_RE.match(line):
            yield from flush_para()
            in_comment = "-->" not in line
            yield offset, line, False, ""
            idx += 1
            continue

        if ATX_HEADING_RE.match(line):
            yield from flush_para()
            yield from _flush_gfm_paragraph([(offset, line)], allow_headings=allow_headings, vis_blocks=vis_blocks)
            idx += 1
            continue

        if THEMATIC_BREAK_RE.match(line):
            yield from flush_para()
            yield offset, line, False, ""
            idx += 1
            continue

        if BLOCKQUOTE_RE.match(line):
            yield from flush_para()
            bq_raw: list[tuple[int, str]] = []
            inner: list[tuple[int, str]] = []
            sub_fence: tuple[str, int] | None = None
            sub_comment = False
            sub_para_open = False
            while idx < total:
                b_off, b_ln = items[idx]
                if BLOCKQUOTE_RE.match(b_ln):
                    stripped = BLOCKQUOTE_RE.sub("", b_ln, count=1)
                    bq_raw.append((b_off, b_ln))
                    inner.append((b_off, stripped))
                    sub_fence, sub_comment, sub_para_open = _step_container_state(stripped, sub_fence, sub_comment, sub_para_open)
                    idx += 1
                    continue
                if sub_para_open and _is_lazy_continuation_line(b_ln):
                    bq_raw.append((b_off, b_ln))
                    inner.append((b_off, b_ln))
                    sub_fence, sub_comment, sub_para_open = _step_container_state(b_ln, sub_fence, sub_comment, sub_para_open)
                    idx += 1
                    continue
                break
            if _depth >= 32:
                for b_off, b_ln in bq_raw:
                    yield b_off, b_ln, False, ""
            else:
                for (b_off, b_ln), (_, _, _, inner_vis) in zip(
                    bq_raw,
                    _iter_gfm_lines_from_items(inner, allow_headings=False, ref_defs=ref_defs, vis_blocks=vis_blocks, _depth=_depth + 1),
                ):
                    yield b_off, b_ln, False, inner_vis
            continue

        if not para:
            if lm_item := LIST_ITEM_RE.match(line):
                marker_end_col = _column_after(lm_item.group(1))
                ws = lm_item.group(2) or ""
                ws_cols = _column_after(ws, marker_end_col) - marker_end_col
                content_col = marker_end_col + 1 if not ws or ws_cols >= 5 else marker_end_col + ws_cols
                first_inner = _strip_indent_cols((" " * marker_end_col) + line[len(lm_item.group(1)):], content_col)
                raw_lines: list[tuple[int, str]] = [(offset, line)]
                inner_lines: list[tuple[int, str]] = [(offset, first_inner)]
                idx += 1
                sub_fence, sub_comment, sub_para_open = _step_container_state(first_inner, None, False, False)
                while idx < total:
                    nxt_off, nxt_ln = items[idx]
                    if not nxt_ln.strip():
                        k = idx
                        while k < total and not items[k][1].strip():
                            k += 1
                        if k < total and _leading_columns(items[k][1]) >= content_col:
                            while idx < k:
                                raw_lines.append(items[idx])
                                inner_lines.append((items[idx][0], ""))
                                sub_fence, sub_comment, sub_para_open = _step_container_state("", sub_fence, sub_comment, sub_para_open)
                                idx += 1
                            continue
                        break
                    nxt_col = _leading_columns(nxt_ln)
                    if nxt_col >= content_col:
                        stripped = _strip_indent_cols(nxt_ln, content_col)
                        raw_lines.append((nxt_off, nxt_ln))
                        inner_lines.append((nxt_off, stripped))
                        sub_fence, sub_comment, sub_para_open = _step_container_state(stripped, sub_fence, sub_comment, sub_para_open)
                        idx += 1
                        continue
                    if sub_para_open and _is_lazy_continuation_line(nxt_ln):
                        raw_lines.append((nxt_off, nxt_ln))
                        stripped = _strip_indent_cols(nxt_ln, content_col)
                        inner_lines.append((nxt_off, stripped))
                        sub_fence, sub_comment, sub_para_open = _step_container_state(stripped, sub_fence, sub_comment, sub_para_open)
                        idx += 1
                        continue
                    break

                if _depth >= 32:
                    for r_off, r_ln in raw_lines:
                        yield r_off, r_ln, False, ""
                else:
                    for (r_off, r_ln), (_, _, _, inner_vis) in zip(
                        raw_lines,
                        _iter_gfm_lines_from_items(inner_lines, allow_headings=False, ref_defs=ref_defs, vis_blocks=vis_blocks, _depth=_depth + 1),
                    ):
                        yield r_off, r_ln, False, inner_vis
                continue

            if _leading_columns(line) >= 4:
                yield offset, line, False, ""
                idx += 1
                continue
        elif LIST_INTERRUPT_RE.match(line):
            yield from flush_para()
            continue

        para.append((offset, line))
        idx += 1

    yield from flush_para()


def _analyze_gfm_body(body: str) -> tuple[list[tuple[int, str, bool, str]], dict[str, str], list[str]]:
    items = [
        (lm.start(), lm.group(0).rstrip("\r\n"))
        for lm in re.finditer(r"[^\r\n]*(?:\r\n|\n|\r|$)", body)
        if lm.group(0) or lm.start() < len(body)
    ]
    ref_defs: dict[str, str] = {}
    vis_blocks: list[str] = []
    lines = list(_iter_gfm_lines_from_items(items, ref_defs=ref_defs, vis_blocks=vis_blocks))
    return lines, ref_defs, vis_blocks


def _iter_gfm_lines(body: str) -> Iterator[tuple[int, str, bool, str]]:
    yield from _analyze_gfm_body(body)[0]


def parse_pr_body(body: str) -> ParsedPRBody:
    matches: list[tuple[int, int, str, str, str | None]] = []
    for offset, line, allowed, _visible in _iter_gfm_lines(body):
        if allowed and (hm := HEADING2_RE.match(line)):
            raw_heading = hm.group(1) or ""
            title = re.sub(r"(?:^|[ \t]+)#+$", "", raw_heading).strip()
            if title:
                key = SECTION_HEADING_KEYS.get(title.casefold())
                matches.append((offset, offset + len(line), line, title, key))

    if not matches:
        return ParsedPRBody(body, (), ())

    preamble = body[: matches[0][0]]
    sections: list[PRSection] = []
    seen_keys: set[str] = set()
    dup_keys: list[str] = []
    for idx, (_, line_end, heading_line, title, key) in enumerate(matches):
        next_start = matches[idx + 1][0] if idx + 1 < len(matches) else len(body)
        sections.append(PRSection(heading_line, title, key, body[line_end:next_start]))
        if key is not None:
            if key in seen_keys and key not in dup_keys:
                dup_keys.append(key)
            seen_keys.add(key)
    return ParsedPRBody(preamble, tuple(sections), tuple(dup_keys))


def reconstruct_pr_body(preamble: str, sections: Sequence[PRSection]) -> str:
    return preamble + "".join(f"{s.heading_line}{s.raw_after}" for s in sections)


def format_section_after(content: str, *, has_next: bool, eol: str = "\n") -> str:
    cleaned = normalize_newlines(content).strip("\n").replace("\n", eol)
    if not cleaned:
        return (eol + eol) if has_next else eol
    return f"{eol}{eol}{cleaned}{eol}{eol}" if has_next else f"{eol}{eol}{cleaned}{eol}"


def extract_media_summary(media_text: str) -> dict[str, Any]:
    images = [
        {"label": m.group(1), "url": m.group(2)}
        for m in re.finditer(r"!\[([^\]\\]*(?:\\.[^\]\\]*)*)\]\(<?(https://[^)\s>]+)>?\)", media_text)
    ]
    all_urls = list(dict.fromkeys(re.findall(r"https://[^\s)>]+", media_text)))
    return {
        "images": images,
        "urls": all_urls,
        "has_incomplete_notice": UI_SCREENSHOT_NOTICE in media_text or UI_MEDIA_NOTICE in media_text,
        "is_na": media_text.strip().upper() == "N/A",
    }


def normalize_repo(remote_url: str) -> str | None:
    cleaned = remote_url.strip()
    for pat in GITHUB_REMOTE_RES:
        if m := pat.match(cleaned):
            return m.group("repo").removesuffix(".git").rstrip("/")
    return None


def inspect_remotes(repo_root: Path) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    """Parse fetch/push GitHub remotes and push URLs in a single `git remote -v` call."""
    fetch_repos: dict[str, str] = {}
    push_urls: dict[str, list[str]] = {}
    for line in git_out(repo_root, "remote", "-v").splitlines():
        m = re.match(r"^(\S+)\t(.+) \((fetch|push)\)$", line)
        if not m:
            continue
        remote, url, kind = m.group(1), m.group(2), m.group(3)
        if kind == "fetch":
            if repo := normalize_repo(url):
                fetch_repos[remote] = repo
        else:
            push_urls.setdefault(remote, [])
            if url not in push_urls[remote]:
                push_urls[remote].append(url)
    push_repos: dict[str, str] = {}
    unique_push: dict[str, str] = {}
    for remote, urls in push_urls.items():
        if len(urls) > 1:
            raise SubmitPRError(f"remote {remote!r} has multiple push URLs: {', '.join(urls)}")
        if repo := normalize_repo(urls[0]):
            push_repos[remote] = repo
            unique_push[remote] = urls[0]
    if not fetch_repos or not push_repos:
        raise SubmitPRError("no GitHub remote is configured for this checkout")
    return fetch_repos, push_repos, unique_push


def github_repo_info(repo_root: Path, repository: str) -> RepositoryInfo:
    payload = run_json(
        ["gh", "repo", "view", repository, "--json", "nameWithOwner,defaultBranchRef,isFork,parent,viewerPermission"],
        cwd=repo_root,
    )
    canonical = payload.get("nameWithOwner") if isinstance(payload, dict) else None
    default_branch = (payload.get("defaultBranchRef") or {}).get("name") if isinstance(payload, dict) else None
    if not isinstance(canonical, str) or not isinstance(default_branch, str):
        raise SubmitPRError(f"cannot resolve GitHub repository metadata: {repository}")
    parent = (payload.get("parent") or {}).get("nameWithOwner")
    perm = payload.get("viewerPermission")
    return RepositoryInfo(
        canonical, default_branch, bool(payload.get("isFork")),
        parent if isinstance(parent, str) else None,
        perm if isinstance(perm, str) and perm else None,
    )


def read_branch_config(repo_root: Path, current: str | None) -> dict[str, str]:
    esc = re.sub(r"([.^$*+?()\[\]{}|\\])", r"\\\1", current) if current else ""
    pat = rf"^(remote\.pushdefault|branch\.{esc}\.(remote|pushremote|gh-merge-base))$" if current else r"^remote\.pushdefault$"
    res = run_command(["git", "config", "--get-regexp", pat], cwd=repo_root, check=False)
    if res.returncode == 1:
        return {}
    if res.returncode != 0:
        raise SubmitPRError(f"cannot read git config: {res.stderr.strip()}")
    out: dict[str, str] = {}
    for line in res.stdout.splitlines():
        k, _, v = line.partition(" ")
        if v.strip():
            out[k] = v.strip()
    return out


def select_unique(candidates: Sequence[str], desc: str) -> str:
    unique = list(dict.fromkeys(candidates))
    if len(unique) != 1:
        raise SubmitPRError(f"cannot determine {desc}; candidates: {', '.join(unique) or 'none'}. Pass explicit option.")
    return unique[0]


def resolve_repository_context(args: argparse.Namespace, repo_root: Path) -> RepositoryContext:
    remotes, push_repos, push_urls = inspect_remotes(repo_root)
    unique_repos = list(dict.fromkeys([*remotes.values(), *push_repos.values()]))
    requested = args.repo or os.environ.get("GH_REPO")
    if requested and all(r.casefold() != requested.casefold() for r in unique_repos):
        unique_repos.append(requested)

    if len(unique_repos) == 1:
        infos = {unique_repos[0]: github_repo_info(repo_root, unique_repos[0])}
    else:
        with ThreadPoolExecutor(max_workers=min(4, len(unique_repos))) as pool:
            infos = dict(zip(unique_repos, pool.map(lambda r: github_repo_info(repo_root, r), unique_repos)))

    if requested:
        base_info = next((i for r, i in infos.items() if r.casefold() == requested.casefold()), None) or github_repo_info(repo_root, requested)
    else:
        base_repo = select_unique([i.root for i in infos.values()], "base repository (--repo)")
        base_info = next((i for i in infos.values() if i.name_with_owner.casefold() == base_repo.casefold()), None) or github_repo_info(repo_root, base_repo)
    base_repo = base_info.name_with_owner

    if args.base_remote:
        if remotes.get(args.base_remote, "").casefold() != base_repo.casefold():
            raise SubmitPRError(f"--base-remote {args.base_remote!r} does not point to {base_repo}")
        base_remote = args.base_remote
    else:
        base_remote = select_unique([r for r, repo in remotes.items() if repo.casefold() == base_repo.casefold()], "base remote (--base-remote)")

    current = git_out(repo_root, "branch", "--show-current") or None
    cfg = read_branch_config(repo_root, current)
    upstream = cfg.get(f"branch.{current}.remote") if current else None
    push_remote = cfg.get(f"branch.{current}.pushremote") if current else None
    push_default = cfg.get("remote.pushdefault")

    if args.head_remote:
        head_candidates = [args.head_remote]
    else:
        head_candidates = [
            c for c in (push_remote, push_default)
            if c and c in push_repos and infos[push_repos[c]].root.casefold() == base_repo.casefold()
        ][:1]
        if not head_candidates:
            head_candidates = [r for r, repo in push_repos.items() if infos[repo].root.casefold() == base_repo.casefold() and repo.casefold() != base_repo.casefold()]
        if not head_candidates and upstream in push_repos and infos[push_repos[upstream]].root.casefold() == base_repo.casefold():
            head_candidates = [upstream]
        if not head_candidates:
            head_candidates = [base_remote]
    head_remote = select_unique(head_candidates, "head remote (--head-remote)")
    if head_remote not in push_repos:
        raise SubmitPRError(f"head remote is not a GitHub remote: {head_remote}")
    head_info = infos[push_repos[head_remote]]
    if head_info.root.casefold() != base_repo.casefold():
        raise SubmitPRError(f"head repository {head_info.name_with_owner} is not in the {base_repo} fork network")

    base_branch = args.base or (cfg.get(f"branch.{current}.gh-merge-base") if current else None)
    base_explicit = base_branch is not None
    return RepositoryContext(
        base_repo, base_remote, base_branch or base_info.default_branch, head_info.name_with_owner, head_remote,
        push_urls[head_remote], base_info.default_branch, current, base_info.viewer_permission, base_explicit,
    )


def validate_branch_name(branch: str, *, validated: set[str]) -> None:
    if branch in validated:
        return
    try:
        branch_policy()["validate_literal"](branch)
    except (ValueError, OSError) as err:
        raise SubmitPRError(f"invalid head branch name: {branch!r}: {err}") from err
    validated.add(branch)


def local_branch_sha(repo_root: Path, branch: str) -> str | None:
    res = run_command(["git", "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"], cwd=repo_root, check=False)
    if res.returncode == 1:
        return None
    if res.returncode != 0:
        raise SubmitPRError(f"cannot inspect local branch {branch}: {res.stderr.strip()}")
    return res.stdout.strip()


def preflight_branch_safety(context: RepositoryContext, args: argparse.Namespace, *, validated: set[str]) -> set[str]:
    branch_policy()
    protected = {context.base_branch, context.default_branch, *(b for b in args.protected_branch if b)}
    if context.current_branch in {context.base_branch, context.default_branch}:
        raise SubmitPRError(
            f"current branch {context.current_branch!r} matches protected branch; "
            "create and check out a new task branch before submitting PR."
        )
    if args.head_branch:
        validate_branch_name(args.head_branch, validated=validated)
        if args.head_branch in protected:
            raise SubmitPRError(f"head branch {args.head_branch!r} matches protected branch; choose a different task branch")
    return protected


POLL_DELAY_SECONDS = 0.4


def resolve_head_branch(
    repo_root: Path, context: RepositoryContext, protected: set[str],
    requested: str | None, head_sha: str, *, include_remote: bool, validated: set[str], allow_suffix: bool = True,
) -> tuple[str, str]:
    current = context.current_branch
    if requested:
        validate_branch_name(requested, validated=validated)
        if requested in protected:
            raise SubmitPRError(f"head branch is protected: {requested!r}")
    if current is not None and current not in protected and (branch_policy()["is_task_name"](current) or requested == current):
        if requested and requested != current:
            raise SubmitPRError(f"--head-branch {requested!r} does not match current branch {current!r}")
        validate_branch_name(current, validated=validated)
        return current, "current"
    if not requested:
        reason = "when HEAD is detached" if current is None else "on a protected or non-Conventional branch"
        raise SubmitPRError(f"--head-branch is required {reason}")

    candidate_fn = branch_policy()["candidate_name"]
    max_suffix = 100 if allow_suffix else 1
    for suffix in range(1, max_suffix + 1):
        cand = candidate_fn(requested, suffix)
        if cand in protected:
            continue
        validate_branch_name(cand, validated=validated)
        local_sha = local_branch_sha(repo_root, cand)
        local_ok = local_sha is None or local_sha == head_sha or is_ancestor(repo_root, local_sha, head_sha)
        if not local_ok:
            continue
        remote_ok = True
        if include_remote:
            out = run_command(["git", "ls-remote", "--heads", context.head_push_url, f"refs/heads/{cand}"], cwd=repo_root).stdout.strip()
            r_sha = out.split()[0] if out else None
            if r_sha is not None and r_sha != head_sha:
                if run_command(["git", "cat-file", "-e", f"{r_sha}^{{commit}}"], cwd=repo_root, check=False).returncode != 0:
                    run_command(["git", "fetch", "--no-tags", context.head_push_url, r_sha], cwd=repo_root)
                remote_ok = is_ancestor(repo_root, r_sha, head_sha)
        if remote_ok:
            if local_sha is None:
                return cand, "created"
            return cand, "reused" if local_sha == head_sha else "updated"
    raise SubmitPRError("requested head branch diverged locally or remotely" if not allow_suffix else "cannot find an available task branch name")


def ensure_commit_range(repo_root: Path, context: RepositoryContext, issue_policy: str) -> tuple[str, str, list[dict[str, str]], list[str]]:
    base_ref = f"refs/remotes/{context.base_remote}/{context.base_branch}"
    if run_command(["git", "show-ref", "--verify", base_ref], cwd=repo_root, check=False).returncode != 0:
        raise SubmitPRError(f"cached base {context.base_remote}/{context.base_branch} is missing; run apply or fetch it explicitly")
    if not is_ancestor(repo_root, base_ref, "HEAD"):
        raise SubmitPRError(f"HEAD does not contain {context.base_remote}/{context.base_branch}; automatic merge or rebase is disabled")
    base_sha = git_out(repo_root, "rev-parse", base_ref)
    head_sha = git_out(repo_root, "rev-parse", "HEAD")
    raw = run_command(["git", "log", "--reverse", "-z", "--format=%H%x00%s%x00%B", f"{base_ref}..HEAD"], cwd=repo_root).stdout
    if not raw:
        raise SubmitPRError(f"HEAD contains no commits beyond {context.base_remote}/{context.base_branch}")
    fields = [f for f in raw.split("\0")[:-1]] if raw.endswith("\0") else raw.split("\0")
    commits: list[dict[str, str]] = []
    for i in range(0, len(fields), 3):
        chash, subj, msg = fields[i : i + 3]
        if issue_policy == "forbid" and AUTO_CLOSE_RE.search(msg):
            raise SubmitPRError(f"commit {chash} contains a GitHub auto-closing Issue reference")
        commits.append({"hash": chash, "subject": subj})
    files = git_out(repo_root, "diff", "--no-ext-diff", "--name-only", f"{base_ref}...HEAD").splitlines()
    return base_sha, head_sha, commits, [f for f in files if f]


def parse_status(status_text: str) -> dict[str, list[str]]:
    state: dict[str, list[str]] = {"staged": [], "unstaged": [], "untracked": []}
    for line in status_text.splitlines():
        if not line:
            continue
        path = line[3:] if len(line) > 3 else line
        if line.startswith("??"):
            state["untracked"].append(path)
        else:
            if line[0] != " ":
                state["staged"].append(path)
            if len(line) > 1 and line[1] != " ":
                state["unstaged"].append(path)
    return state


def build_plan(
    args: argparse.Namespace, repo_root: Path, context: RepositoryContext, protected: set[str],
    *, include_remote: bool, status_text: str | None = None, content: PRContent | None = None, validated: set[str],
) -> dict[str, Any]:
    content = content or prepare_content(args)
    body = render_pr_body(content)
    status = parse_status(run_command(["git", "status", "--porcelain=v1", "--untracked-files=all"], cwd=repo_root).stdout.rstrip("\n") if status_text is None else status_text)
    base_sha, head_sha, commits, files = ensure_commit_range(repo_root, context, content.issue_policy)
    head_branch, branch_action = resolve_head_branch(repo_root, context, protected, args.head_branch, head_sha, include_remote=include_remote, validated=validated)
    head_owner = context.head_repository.split("/", 1)[0]
    head_query = f"{head_owner}:{head_branch}" if context.cross_repository else head_branch
    plan: dict[str, Any] = {
        "repository": context.base_repository, "base_remote": context.base_remote, "base": context.base_branch,
        "base_sha": base_sha, "head_repository": context.head_repository, "head_remote": context.head_remote,
        "head_branch": head_branch, "head_query": head_query, "is_cross_repository": context.cross_repository,
        "current_branch": context.current_branch, "head_sha": head_sha, "branch_action": branch_action,
        "protected_branches": sorted(protected), "draft": content.draft, "issue_policy": content.issue_policy,
        "title": content.title.strip(), "body": body, "commits": commits, "files": files,
        "working_tree": status, "needs_media": content.needs_media,
    }
    if content.media_files:
        plan["pending_media"] = [{"kind": i.kind, "label": i.label} for i in content.media_files]
    return plan


def fetch_pr_view(repo_root: Path, repository: str, pr_ref: int | str, *, fields: str = PR_VIEW_FIELDS) -> dict[str, Any]:
    pr = run_json(["gh", "pr", "view", str(pr_ref), "--repo", repository, "--json", fields], cwd=repo_root)
    if not isinstance(pr, dict):
        raise SubmitPRError(f"unexpected gh pr view response for {repository}#{pr_ref}")
    return pr


def _list_pulls_rest(
    repo_root: Path, repository: str, base: str | None, head_query: str, *, head_repo: str,
) -> list[dict[str, Any]]:
    matched: list[dict[str, Any]] = []
    page = 1
    while True:
        api_cmd = [
            "gh", "api", "-X", "GET", f"repos/{repository}/pulls",
            "-f", "state=open", *(["-f", f"base={base}"] if base is not None else []),
            "-f", f"head={head_query}", "-f", "per_page=100",
            *(["-f", f"page={page}"] if page > 1 else []),
        ]
        payload = run_json(api_cmd, cwd=repo_root)
        if not isinstance(payload, list):
            raise SubmitPRError(f"unexpected pulls API response for {repository}")
        for item in payload:
            if (
                isinstance(item, dict)
                and ((item.get("head") or {}).get("repo") or {}).get("full_name", "").casefold() == head_repo.casefold()
                and (base is None or ((item.get("base") or {}).get("ref") or base) == base)
            ):
                matched.append(item)
        if len(payload) < 100:
            return matched
        page += 1
        if page > 20:
            raise SubmitPRError(f"open PR listing exceeded 2000 results for {repository} ({head_query})")


def _finalize_matched_prs(
    repo_root: Path, repository: str, base: str | None, fields: str, matched: Sequence[dict[str, Any]], *, allow_multiple: bool,
) -> list[dict[str, Any]]:
    if allow_multiple:
        return [
            {
                "number": m.get("number"),
                "baseRefName": (m.get("base") or {}).get("ref"),
                "headRefOid": (m.get("head") or {}).get("sha"),
            }
            for m in matched
        ]
    if len(matched) > 1:
        if base is None:
            bases = ", ".join(sorted({str((i.get("base") or {}).get("ref") or "?") for i in matched}))
            raise SubmitPRError(f"multiple open PRs exist for this head branch (bases: {bases}); pass --base or --pr")
        raise SubmitPRError("multiple open PRs exist for the same head/base")
    if not matched:
        return []
    return [fetch_pr_view(repo_root, repository, matched[0]["number"], fields=fields)]


def list_open_prs(
    repo_root: Path, repository: str, base: str | None, head_query: str,
    *, is_cross: bool, head_repo: str, detailed: bool = False, allow_multiple: bool = False,
) -> list[dict[str, Any]]:
    fields = PR_VIEW_FIELDS if detailed else PR_JSON_FIELDS
    if is_cross:
        matched = _list_pulls_rest(repo_root, repository, base, head_query, head_repo=head_repo)
        return _finalize_matched_prs(repo_root, repository, base, fields, matched, allow_multiple=allow_multiple)

    list_cmd = [
        "gh", "pr", "list", "--repo", repository, "--state", "open",
        *(["--base", base] if base is not None else []),
        "--head", head_query, "--limit", "100", "--json", PR_JSON_FIELDS,
    ]
    payload = run_json(list_cmd, cwd=repo_root)
    if not isinstance(payload, list):
        raise SubmitPRError(f"unexpected gh pr list response for {repository}")
    # gh pr list --head ignores fork owner and caps at --limit; fall back to paginated REST if truncated.
    if len(payload) >= 100:
        owner = head_repo.split("/", 1)[0]
        matched = _list_pulls_rest(repo_root, repository, base, f"{owner}:{head_query}", head_repo=head_repo)
        return _finalize_matched_prs(repo_root, repository, base, fields, matched, allow_multiple=allow_multiple)

    out = []
    for item in payload:
        if not isinstance(item, dict) or item.get("headRefName") != head_query or bool(item.get("isCrossRepository")) != is_cross:
            continue
        if base is not None and item.get("baseRefName") != base:
            continue
        owner = (item.get("headRepositoryOwner") or {}).get("login")
        name = (item.get("headRepository") or {}).get("name")
        if owner and name and f"{owner}/{name}".casefold() != head_repo.casefold():
            continue
        out.append(item)
    if allow_multiple:
        return out
    if len(out) > 1:
        if base is None:
            bases = ", ".join(sorted({str(i.get("baseRefName") or "?") for i in out}))
            raise SubmitPRError(f"multiple open PRs exist for this head branch (bases: {bases}); pass --base or --pr")
        raise SubmitPRError("multiple open PRs exist for the same head/base")
    if detailed and len(out) == 1:
        return [fetch_pr_view(repo_root, repository, out[0]["number"], fields=PR_VIEW_FIELDS)]
    return out


def verify_pr(
    pr: dict[str, Any], plan: dict[str, Any],
    *, require_head_sha: bool = True, require_base_sha: bool = False, check_body: bool = True, exact_trailing: bool = False,
) -> None:
    expected = {
        "state": "OPEN", "baseRefName": plan["base"], "headRefName": plan["head_branch"],
        "title": plan["title"], "isDraft": plan["draft"], "isCrossRepository": plan["is_cross_repository"],
    }
    if require_head_sha:
        expected["headRefOid"] = plan["head_sha"]
    if require_base_sha:
        expected["baseRefOid"] = plan["base_sha"]
    mismatches = [f"{k}: expected {v!r}, got {pr.get(k)!r}" for k, v in expected.items() if pr.get(k) != v]
    num = pr.get("number")
    if type(num) is not int or num < 1 or pr.get("url") != f"https://github.com/{plan['repository']}/pull/{num}":
        mismatches.append("PR number/URL mismatch")
    if check_body:
        actual_body = pr.get("body")
        if not isinstance(actual_body, str):
            mismatches.append("body is missing")
        elif exact_trailing:
            if not bodies_equal(actual_body, plan["body"]):
                mismatches.append("body differs from the expected PR body")
        elif actual_body.replace("\r\n", "\n").rstrip() != plan["body"].replace("\r\n", "\n").rstrip():
            mismatches.append("body differs from the generated PR body")
    if plan["issue_policy"] == "forbid" and pr.get("closingIssuesReferences") != []:
        mismatches.append("closingIssuesReferences is missing or not empty")
    exp_owner, exp_name = plan["head_repository"].split("/", 1)
    if (pr.get("headRepositoryOwner") or {}).get("login") != exp_owner or (pr.get("headRepository") or {}).get("name") != exp_name:
        mismatches.append("head repository mismatch")
    if mismatches:
        raise SubmitPRError("existing or created PR failed verification:\n- " + "\n- ".join(mismatches))


def _diff_name_status_deleted(repo_root: Path, diff_range: str) -> list[str]:
    raw = run_command(["git", "diff", "--no-ext-diff", "-z", "--name-status", diff_range], cwd=repo_root).stdout
    if not raw:
        return []
    tokens = raw.split("\0")
    if tokens and tokens[-1] == "":
        tokens.pop()
    deleted: list[str] = []
    idx = 0
    while idx < len(tokens):
        status = tokens[idx]
        idx += 1
        if not status or idx >= len(tokens):
            break
        first_path = tokens[idx]
        idx += 1
        if status.startswith(("R", "C")):
            if idx < len(tokens):
                idx += 1
            if status.startswith("R"):
                deleted.append(first_path)
        elif status == "D":
            deleted.append(first_path)
    return deleted


def _deleted_diff_lines(repo_root: Path, diff_range: str) -> str:
    raw = run_command(["git", "diff", "--no-ext-diff", "--no-color", "-U0", diff_range], cwd=repo_root).stdout
    return "\n".join(line[1:] for line in raw.splitlines() if line.startswith("-") and not line.startswith("--- "))


def analyze_pr_drift(
    repo_root: Path, base_ref: str, base_sha: str, remote_pr: dict[str, Any],
    head_sha: str, local_commits: Sequence[dict[str, str]], local_files: Sequence[str],
    target_body: str, target_title: str,
) -> dict[str, Any]:
    remote_head_oid = remote_pr.get("headRefOid")
    remote_base_oid = remote_pr.get("baseRefOid")
    remote_commits = remote_pr.get("commits") if isinstance(remote_pr.get("commits"), list) else []
    remote_files = remote_pr.get("files") if isinstance(remote_pr.get("files"), list) else []
    commits_truncated = len(remote_commits) >= 100
    files_truncated = len(remote_files) >= 100

    remote_commit_oids = {c.get("oid") for c in remote_commits if isinstance(c, dict) and c.get("oid")}
    local_commit_hashes = {c["hash"] for c in local_commits}
    new_local_commits = [] if commits_truncated else [c for c in local_commits if c["hash"] not in remote_commit_oids]
    remote_only_commits = [] if commits_truncated else [
        {"oid": c.get("oid"), "headline": c.get("messageHeadline")}
        for c in remote_commits
        if isinstance(c, dict) and c.get("oid") and c["oid"] not in local_commit_hashes
    ]

    remote_file_paths = [f.get("path") for f in remote_files if isinstance(f, dict) and isinstance(f.get("path"), str)]
    local_file_set = set(local_files)
    remote_file_set = set(remote_file_paths)
    added_files_vs_remote = [] if files_truncated else [f for f in local_files if f not in remote_file_set]
    removed_files_vs_remote = [] if files_truncated else [f for f in remote_file_paths if f not in local_file_set]
    deleted_in_diff = _diff_name_status_deleted(repo_root, f"{base_ref}...HEAD")
    can_diff_remote_head = bool(
        remote_head_oid and remote_head_oid != head_sha
        and run_command(["git", "cat-file", "-e", f"{remote_head_oid}^{{commit}}"], cwd=repo_root, check=False).returncode == 0
        and is_ancestor(repo_root, remote_head_oid, "HEAD")
    )
    if can_diff_remote_head:
        deleted_in_diff = list(dict.fromkeys([*deleted_in_diff, *_diff_name_status_deleted(repo_root, f"{remote_head_oid}..HEAD")]))

    parsed = parse_pr_body(target_body)
    scan_sections: list[tuple[str, str]] = [("title", target_title)]
    if parsed.is_template:
        for key in ("context", "changes", "issues", "verification"):
            if sec := parsed.by_key().get(key):
                scan_sections.append((key, sec.content))
    else:
        scan_sections.append(("body", target_body))

    ident_candidates: list[tuple[str, str]] = []
    path_candidates: list[tuple[str, str]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for sec_name, text in scan_sections:
        for m in BACKTICK_TOKEN_RE.finditer(text):
            tok = m.group(1).strip()
            if not tok or " " in tok or "://" in tok or (sec_name, tok) in seen_pairs:
                continue
            seen_pairs.add((sec_name, tok))
            if "/" in tok or PATH_SUFFIX_RE.search(tok):
                path_candidates.append((sec_name, tok))
            elif IDENT_TOKEN_RE.fullmatch(tok):
                ident_candidates.append((sec_name, tok))

    deleted_path_set = set(deleted_in_diff) | set(removed_files_vs_remote)
    stale_candidates: list[dict[str, str]] = []
    seen_stale: set[tuple[str, str]] = set()
    for sec_name, tok in path_candidates:
        exists_at_head = run_command(["git", "cat-file", "-e", f"HEAD:{tok}"], cwd=repo_root, check=False).returncode == 0
        if not exists_at_head and (
            tok in deleted_path_set
            or run_command(["git", "cat-file", "-e", f"{base_ref}:{tok}"], cwd=repo_root, check=False).returncode == 0
        ):
            seen_stale.add((sec_name, tok))
            stale_candidates.append({"token": tok, "section": sec_name, "reason": "deleted_or_missing_path"})

    for tok in sorted(deleted_path_set):
        if run_command(["git", "cat-file", "-e", f"HEAD:{tok}"], cwd=repo_root, check=False).returncode == 0:
            continue
        pat = re.compile(rf"(?<![A-Za-z0-9_/-]){re.escape(tok)}(?![A-Za-z0-9_/-]|\.[A-Za-z0-9_])")
        for sec_name, text in scan_sections:
            if (sec_name, tok) not in seen_stale and pat.search(text):
                seen_stale.add((sec_name, tok))
                stale_candidates.append({"token": tok, "section": sec_name, "reason": "deleted_or_missing_path"})

    if ident_candidates:
        unique_idents = sorted({tok for _, tok in ident_candidates})
        grep_res = subprocess.run(
            ["git", "grep", "-I", "-F", "-o", "-h", "-f", "-", "HEAD", "--", ":(exclude)docs/histories/"],
            cwd=repo_root, input="\n".join(unique_idents) + "\n", text=True, capture_output=True, check=False,
        )
        present_idents = set(grep_res.stdout.splitlines()) if grep_res.returncode in (0, 1) else set(unique_idents)
        missing_idents = [tok for tok in unique_idents if tok not in present_idents]
        if missing_idents:
            deleted_blob = _deleted_diff_lines(repo_root, f"{base_ref}...HEAD")
            if can_diff_remote_head:
                deleted_blob += "\n" + _deleted_diff_lines(repo_root, f"{remote_head_oid}..HEAD")
            absent_deleted = {tok for tok in missing_idents if tok in deleted_blob}
            for sec_name, tok in ident_candidates:
                if tok in absent_deleted:
                    stale_candidates.append({"token": tok, "section": sec_name, "reason": "deleted_in_diff_and_absent_in_head"})

    return {
        "head_changed": remote_head_oid != head_sha,
        "base_moved_remotely": bool(remote_base_oid and remote_base_oid != base_sha),
        "remote_commits_truncated": commits_truncated,
        "remote_files_truncated": files_truncated,
        "new_local_commits": new_local_commits,
        "remote_only_commits": remote_only_commits,
        "added_files_vs_remote": added_files_vs_remote,
        "removed_files_vs_remote": removed_files_vs_remote,
        "deleted_files_in_diff": deleted_in_diff,
        "stale_reference_candidates": stale_candidates,
    }


def _read_body_file(path_str: str) -> str:
    p = Path(path_str)
    if not p.is_file():
        raise SubmitPRError(f"--body-file not found: {path_str}")
    text = p.read_bytes().decode("utf-8")
    if not text.strip():
        raise SubmitPRError("--body-file must not be empty")
    return text


def validate_update_flags(args: argparse.Namespace) -> None:
    update_existing = bool(getattr(args, "update_existing", False))
    media_policy = getattr(args, "media_policy", "preserve")
    replace_in = list(getattr(args, "replace_in", []) or [])
    clear_issues = bool(getattr(args, "clear_issues", False))
    body_file = getattr(args, "body_file", None)
    pr_num = getattr(args, "pr", None)
    allow_stale = bool(getattr(args, "allow_stale_references", False))

    if not update_existing:
        used = [
            flag for flag, active in (
                ("--pr", pr_num is not None), ("--replace-in", bool(replace_in)),
                ("--clear-issues", clear_issues), ("--body-file", body_file is not None),
                ("--media-policy", media_policy != "preserve"),
                ("--allow-stale-references", allow_stale),
                ("--expected-base-sha", getattr(args, "expected_base_sha", None) is not None),
                ("--expected-pr-updated-at", getattr(args, "expected_pr_updated_at", None) is not None),
                ("--expected-pr-body-sha256", getattr(args, "expected_pr_body_sha256", None) is not None),
                ("--expected-pr-title", getattr(args, "expected_pr_title", None) is not None),
                ("--expected-new-body-sha256", getattr(args, "expected_new_body_sha256", None) is not None),
            ) if active
        ]
        if used:
            raise SubmitPRError(f"{', '.join(used)} require --update-existing")
        missing = [f"--{k}" for k in ("title", "context", "changes", "verification") if not getattr(args, k, None)]
        if missing:
            raise SubmitPRError(f"the following arguments are required when creating a PR: {', '.join(missing)}")
        return

    if args.media_files:
        raise SubmitPRError("--screenshot-file and --video-file are not supported with --update-existing; upload media on the GitHub PR page and pass HTTPS URLs")
    if pr_num is not None and pr_num < 1:
        raise SubmitPRError("--pr must be a positive integer")
    if clear_issues and (args.issue or args.related_pr):
        raise SubmitPRError("--clear-issues cannot be combined with --issue or --related-pr")

    if body_file is not None:
        conflicts = [
            flag for flag, active in (
                ("--context", args.context is not None), ("--changes", args.changes is not None),
                ("--verification", args.verification is not None),
                ("--issue", bool(args.issue)), ("--related-pr", bool(args.related_pr)),
                ("--clear-issues", clear_issues), ("--replace-in", bool(replace_in)),
                ("--media-policy append", media_policy == "append"),
                ("--screenshot/--video", bool(args.media)),
                ("--media-incomplete", bool(args.media_incomplete or args.screenshots_incomplete)),
            ) if active
        ]
        if conflicts:
            raise SubmitPRError(f"--body-file cannot be combined with {', '.join(conflicts)}")
        return

    for sec, old, _new in replace_in:
        if sec not in REPLACEABLE_SECTIONS:
            raise SubmitPRError(f"--replace-in section must be one of {', '.join(REPLACEABLE_SECTIONS)}: got {sec!r}")
        if not old:
            raise SubmitPRError(f"--replace-in {sec}: search text must not be empty")
        if (
            (sec == "context" and args.context is not None)
            or (sec == "changes" and args.changes is not None)
            or (sec == "verification" and args.verification is not None)
            or (sec == "issues" and (args.issue or args.related_pr or clear_issues))
        ):
            raise SubmitPRError(f"--replace-in {sec} cannot be combined with full-section replacement for {sec}")

    has_media_flags = bool(args.media or args.media_incomplete or args.screenshots_incomplete)
    if media_policy == "preserve" and has_media_flags:
        raise SubmitPRError("remote media is preserved by default; pass --media-policy append or replace to modify media")
    if media_policy == "append" and not has_media_flags:
        raise SubmitPRError("--media-policy append requires --screenshot, --video, or --media-incomplete")


def _apply_media_policy(existing_section: PRSection | None, args: argparse.Namespace, *, has_next: bool) -> tuple[str, str]:
    policy = getattr(args, "media_policy", "preserve")
    media = tuple(args.media)
    media_incomplete = bool(args.screenshots_incomplete or args.media_incomplete)
    validate_issues_and_media((), (), media)
    wants_video_heading = bool(args.media_incomplete or any(i.kind == "video" for i in media))
    existing_heading = existing_section.title if existing_section else "截图 / Screenshots"
    if wants_video_heading:
        heading = "验证附件 / Verification Media"
    else:
        heading = existing_heading

    rendered_new = render_media_items(media, include_notice=media_incomplete, use_media_heading=(heading == "验证附件 / Verification Media"))
    if policy == "replace":
        body_text = "\n\n".join(rendered_new) or "N/A"
        return f"## {heading}", format_section_after(body_text, has_next=has_next)

    # policy == "append"
    eol = "\r\n" if (existing_section and "\r\n" in existing_section.raw_after) else "\n"
    existing_text = existing_section.raw_after.strip("\r\n") if existing_section else ""
    if existing_text.strip().upper() == "N/A":
        existing_text = ""
    if not media_incomplete and existing_text:
        paras = re.split(r"(?:\r?\n){2,}", existing_text)
        kept = [p for p in paras if p.strip() not in (UI_SCREENSHOT_NOTICE, UI_MEDIA_NOTICE)]
        existing_text = (eol + eol).join(kept).strip("\r\n")
    existing_urls = set(re.findall(r"https://[^\s)>]+", existing_text))
    appended = [
        block for block in rendered_new
        if not any(url in existing_urls for url in re.findall(r"https://[^\s)>]+", block))
    ]
    parts = [p for p in (existing_text, *appended) if p]
    return f"## {heading}", format_section_after((eol + eol).join(parts) or "N/A", has_next=has_next, eol=eol)


def _is_unescaped(text: str, pos: int) -> bool:
    backslashes = 0
    i = pos - 1
    while i >= 0 and text[i] == "\\":
        backslashes += 1
        i -= 1
    return backslashes % 2 == 0


def _visible_media_tokens(body: str) -> Counter[tuple[str, str]]:
    _, ref_defs, vis_blocks = _analyze_gfm_body(body)
    tokens: Counter[tuple[str, str]] = Counter()
    for visible in vis_blocks:
        for m in re.finditer(
            r"!\[([^\]\\]*(?:\\.[^\]\\]*)*)\]\([ \t]*(?:\n[ \t]*)?(?:<([^\n<>]*)>|((?:[^\s()<>]+|\([^\s()<>]*\))+))(?:(?:[ \t]+|[ \t]*\n[ \t]*)(?:\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|\([^)]*\)))?[ \t]*(?:\n[ \t]*)?\)",
            visible,
        ):
            if _is_unescaped(visible, m.start()):
                dest = m.group(2) if m.group(2) is not None else m.group(3)
                if "\x00" in dest:
                    raise SubmitPRError("default --media-policy preserve cannot verify image destinations containing inline code spans or comments in --body-file; pass --media-policy replace")
                tokens[("img", dest)] += 1

        for m in re.finditer(r"!\[([^\]\\]*(?:\\.[^\]\\]*)*)\]\[([^\]\\]*(?:\\.[^\]\\]*)*)\]", visible):
            if _is_unescaped(visible, m.start()):
                key = " ".join((m.group(2) or m.group(1)).split()).casefold()
                if key in ref_defs:
                    tokens[("img", ref_defs[key])] += 1

        for m in re.finditer(r"!\[([^\]\\]*(?:\\.[^\]\\]*)*)\](?!\[|\()", visible):
            if _is_unescaped(visible, m.start()):
                key = " ".join(m.group(1).split()).casefold()
                if key in ref_defs:
                    tokens[("img", ref_defs[key])] += 1

        for url in re.findall(r"https://github\.com/user-attachments/assets/[A-Za-z0-9-]+", visible):
            tokens[("asset", url)] += 1
    return tokens


def _verify_preserved_media_in_body_file(remote_body: str, new_body: str) -> None:
    remote_parsed = parse_pr_body(remote_body)
    new_parsed = parse_pr_body(new_body)
    if new_parsed.duplicate_keys:
        raise SubmitPRError(f"--body-file has duplicate template sections ({', '.join(new_parsed.duplicate_keys)})")
    remote_media = remote_parsed.by_key().get("media")
    new_media = new_parsed.by_key().get("media")
    if remote_media is not None:
        if (
            new_media is None
            or new_media.title.casefold() != remote_media.title.casefold()
            or new_media.raw_after.rstrip("\r\n") != remote_media.raw_after.rstrip("\r\n")
        ):
            raise SubmitPRError("default --media-policy preserve protects the remote media section in --body-file; pass --media-policy replace to modify media")
    elif new_media is not None:
        raise SubmitPRError("default --media-policy preserve prohibits adding a media section via --body-file when remote PR has none; pass --media-policy replace")

    if _visible_media_tokens(new_body) != _visible_media_tokens(remote_body):
        raise SubmitPRError("default --media-policy preserve prohibits adding, hiding, or removing media references in --body-file; pass --media-policy replace to modify media")


def apply_pr_body_updates(remote_body: str, args: argparse.Namespace) -> tuple[str, list[str]]:
    body_file = getattr(args, "body_file", None)
    media_policy = getattr(args, "media_policy", "preserve")
    if body_file is not None:
        new_body = _read_body_file(body_file)
        if media_policy == "preserve":
            _verify_preserved_media_in_body_file(remote_body, new_body)
        if args.issue_policy == "forbid" and AUTO_CLOSE_RE.search(new_body):
            raise SubmitPRError("PR body contains a GitHub auto-closing Issue reference")
        return new_body, ([] if bodies_equal(remote_body, new_body) else ["full_body"])

    replace_in = list(getattr(args, "replace_in", []) or [])
    clear_issues = bool(getattr(args, "clear_issues", False))
    has_section_edits = any((
        args.context is not None, args.changes is not None, args.verification is not None,
        bool(args.issue), bool(args.related_pr), clear_issues, bool(replace_in), media_policy != "preserve",
    ))
    if not has_section_edits:
        if args.issue_policy == "forbid" and AUTO_CLOSE_RE.search(remote_body):
            raise SubmitPRError("PR body contains a GitHub auto-closing Issue reference")
        return remote_body, []

    parsed = parse_pr_body(remote_body)
    if parsed.duplicate_keys:
        raise SubmitPRError(f"remote PR body has duplicate sections ({', '.join(parsed.duplicate_keys)}); use --body-file instead")
    if not parsed.is_template:
        raise SubmitPRError("remote PR body does not use the standard template headings; use --body-file to preserve maintainer structure")

    by_key = parsed.by_key()
    updated_sections: list[str] = []
    full_updates: dict[str, str] = {}
    for field in ("context", "changes", "verification"):
        val = getattr(args, field, None)
        if val is not None:
            if not val.strip():
                raise SubmitPRError(f"PR {field} must not be empty")
            if field not in by_key:
                raise SubmitPRError(f"remote PR body is missing section {field!r}; use --body-file to restructure")
            full_updates[field] = val.strip()

    if args.issue or args.related_pr or clear_issues:
        if "issues" not in by_key:
            raise SubmitPRError("remote PR body is missing section 'issues'; use --body-file to restructure")
        issues = tuple(i.strip() for i in args.issue)
        related_prs = tuple((u.strip(), r.strip()) for u, r in args.related_pr)
        validate_issues_and_media(issues, related_prs, ())
        full_updates["issues"] = render_issue_links(issues, related_prs)

    sections = list(parsed.sections)
    for idx, sec in enumerate(sections):
        has_next = idx + 1 < len(sections)
        if sec.key in full_updates:
            sections[idx] = PRSection(sec.heading_line, sec.title, sec.key, format_section_after(full_updates[sec.key], has_next=has_next))
            updated_sections.append(sec.key)

    for target_sec, old, new in replace_in:
        match_idx = next((i for i, s in enumerate(sections) if s.key == target_sec), None)
        if match_idx is None:
            raise SubmitPRError(f"remote PR body is missing section {target_sec!r}; use --body-file")
        sec = sections[match_idx]
        has_next = match_idx + 1 < len(sections)
        eol = "\r\n" if "\r\n" in sec.raw_after else "\n"
        old_target = normalize_newlines(old).replace("\n", eol)
        new_target = normalize_newlines(new).replace("\n", eol)
        count = sec.raw_after.count(old_target)
        if count == 0:
            raise SubmitPRError(f"--replace-in {target_sec}: target text not found")
        if count > 1:
            raise SubmitPRError(f"--replace-in {target_sec}: target text matched {count} times; provide more unique context")
        replaced_after = sec.raw_after.replace(old_target, new_target, 1)
        if not replaced_after.startswith(("\n", "\r")) or (has_next and not replaced_after.endswith(("\n", "\r"))):
            raise SubmitPRError(f"--replace-in {target_sec}: replacement cannot merge surrounding heading boundaries")
        if target_sec in ("context", "changes", "verification") and not replaced_after.strip():
            raise SubmitPRError(f"--replace-in {target_sec}: resulting section must not be empty")
        sections[match_idx] = PRSection(sec.heading_line, sec.title, sec.key, replaced_after)
        if target_sec not in updated_sections:
            updated_sections.append(target_sec)

    if media_policy != "preserve":
        media_idx = next((i for i, s in enumerate(sections) if s.key == "media"), None)
        if media_idx is not None:
            has_next = media_idx + 1 < len(sections)
            heading_line, raw_after = _apply_media_policy(sections[media_idx], args, has_next=has_next)
            sections[media_idx] = PRSection(heading_line, heading_line[3:].strip(), "media", raw_after)
        else:
            if sections:
                last = sections[-1]
                eol = "\r\n" if "\r\n" in last.raw_after else "\n"
                if not normalize_newlines(last.raw_after).endswith("\n\n"):
                    sections[-1] = PRSection(last.heading_line, last.title, last.key, last.raw_after.rstrip("\r\n") + eol + eol)
            heading_line, raw_after = _apply_media_policy(None, args, has_next=False)
            sections.append(PRSection(heading_line, heading_line[3:].strip(), "media", raw_after))
        updated_sections.append("media")

    proposed = reconstruct_pr_body(parsed.preamble, sections)
    reparsed = parse_pr_body(proposed)
    if reparsed.duplicate_keys or [s.key for s in reparsed.sections if s.key] != [s.key for s in sections if s.key]:
        raise SubmitPRError("body update altered Markdown section structure (check for unintended '##' headings inside replacements)")
    if args.issue_policy == "forbid" and AUTO_CLOSE_RE.search(proposed):
        raise SubmitPRError("PR body contains a GitHub auto-closing Issue reference")
    return proposed, updated_sections


def _validate_pr_matches_context(pr: dict[str, Any], context: RepositoryContext, args: argparse.Namespace, *, check_base: bool) -> None:
    pr_num = pr.get("number")
    if pr.get("state") != "OPEN":
        raise SubmitPRError(f"PR #{pr_num} is not OPEN (state={pr.get('state')!r})")
    if check_base and pr.get("baseRefName") != context.base_branch:
        raise SubmitPRError(f"PR #{pr_num} base is {pr.get('baseRefName')!r}, expected {context.base_branch!r}")
    if bool(pr.get("isCrossRepository")) != context.cross_repository:
        raise SubmitPRError(f"PR #{pr_num} cross-repository state mismatch")
    exp_owner, exp_name = context.head_repository.split("/", 1)
    if (pr.get("headRepositoryOwner") or {}).get("login") != exp_owner or (pr.get("headRepository") or {}).get("name") != exp_name:
        raise SubmitPRError(f"PR #{pr_num} head repository does not match {context.head_repository}")
    pr_head = pr.get("headRefName")
    if not isinstance(pr_head, str) or not pr_head:
        raise SubmitPRError(f"PR #{pr_num} has no headRefName")
    if args.head_branch and args.head_branch != pr_head:
        raise SubmitPRError(f"--head-branch {args.head_branch!r} does not match PR #{pr_num} head {pr_head!r}")


def _adopt_pr_base(
    pr: dict[str, Any], context: RepositoryContext, args: argparse.Namespace, validated: set[str],
) -> tuple[RepositoryContext, set[str]]:
    pr_base = pr.get("baseRefName")
    if not context.base_explicit and isinstance(pr_base, str) and pr_base and pr_base != context.base_branch:
        context = replace(context, base_branch=pr_base)
    protected = preflight_branch_safety(context, args, validated=validated)
    return context, protected


def resolve_target_pr(
    repo_root: Path, context: RepositoryContext, protected: set[str], args: argparse.Namespace,
    head_sha: str, *, include_remote: bool, allow_missing: bool, allow_suffix: bool, validated: set[str],
) -> tuple[RepositoryContext, set[str], str, str, dict[str, Any] | None]:
    pr_num = getattr(args, "pr", None)
    base_filter = context.base_branch if context.base_explicit else None
    if pr_num is not None:
        pr = fetch_pr_view(repo_root, context.base_repository, pr_num, fields=PR_VIEW_FIELDS)
        _validate_pr_matches_context(pr, context, args, check_base=context.base_explicit)
        context, protected = _adopt_pr_base(pr, context, args, validated)
        pr_head = pr["headRefName"]
        validate_branch_name(pr_head, validated=validated)
        if pr_head in protected:
            raise SubmitPRError(f"PR #{pr_num} head branch is protected: {pr_head!r}")
        head_branch, branch_action = resolve_head_branch(
            repo_root, context, protected, pr_head, head_sha,
            include_remote=include_remote, validated=validated, allow_suffix=False,
        )
        return context, protected, head_branch, branch_action, pr

    head_owner = context.head_repository.split("/", 1)[0]
    current = context.current_branch
    # For detached/non-task inspect, check whether the literal requested branch already has an open PR before falling back to -2.
    if allow_suffix and (current is None or not branch_policy()["is_task_name"](current)) and args.head_branch:
        validate_branch_name(args.head_branch, validated=validated)
        if args.head_branch in protected:
            raise SubmitPRError(f"head branch is protected: {args.head_branch!r}")
        lit_query = f"{head_owner}:{args.head_branch}" if context.cross_repository else args.head_branch
        lit_prs = list_open_prs(
            repo_root, context.base_repository, base_filter, lit_query,
            is_cross=context.cross_repository, head_repo=context.head_repository, detailed=True,
        )
        if lit_prs:
            pr = lit_prs[0]
            _validate_pr_matches_context(pr, context, args, check_base=context.base_explicit)
            context, protected = _adopt_pr_base(pr, context, args, validated)
            head_branch, branch_action = resolve_head_branch(
                repo_root, context, protected, args.head_branch, head_sha,
                include_remote=include_remote, validated=validated, allow_suffix=False,
            )
            return context, protected, head_branch, branch_action, pr

    head_branch, branch_action = resolve_head_branch(
        repo_root, context, protected, args.head_branch, head_sha,
        include_remote=include_remote, validated=validated, allow_suffix=allow_suffix,
    )
    head_query = f"{head_owner}:{head_branch}" if context.cross_repository else head_branch
    open_prs = list_open_prs(
        repo_root, context.base_repository, base_filter, head_query,
        is_cross=context.cross_repository, head_repo=context.head_repository, detailed=True,
    )
    if not open_prs:
        if allow_missing:
            return context, protected, head_branch, branch_action, None
        raise SubmitPRError("no open PR exists for this head/base; omit --update-existing to create one")
    pr = open_prs[0]
    _validate_pr_matches_context(pr, context, args, check_base=context.base_explicit)
    context, protected = _adopt_pr_base(pr, context, args, validated)
    if head_branch in protected:
        raise SubmitPRError(f"head branch is protected: {head_branch!r}")
    return context, protected, head_branch, branch_action, pr


def _remote_pr_snapshot(pr: dict[str, Any]) -> dict[str, Any]:
    body = pr.get("body") if isinstance(pr.get("body"), str) else ""
    parsed = parse_pr_body(body)
    by_key = parsed.by_key()
    media_sec = by_key.get("media")
    return {
        "number": pr.get("number"),
        "url": pr.get("url"),
        "state": pr.get("state"),
        "title": pr.get("title") or "",
        "body": body,
        "body_sha256": body_fingerprint(body),
        "updatedAt": pr.get("updatedAt"),
        "baseRefName": pr.get("baseRefName"),
        "baseRefOid": pr.get("baseRefOid"),
        "headRefName": pr.get("headRefName"),
        "headRefOid": pr.get("headRefOid"),
        "isDraft": bool(pr.get("isDraft")),
        "isCrossRepository": bool(pr.get("isCrossRepository")),
        "commits": pr.get("commits") if isinstance(pr.get("commits"), list) else [],
        "files": pr.get("files") if isinstance(pr.get("files"), list) else [],
        "is_template_body": parsed.is_template,
        "duplicate_sections": list(parsed.duplicate_keys),
        "sections": {k: sec.content for k, sec in by_key.items()},
        "media_summary": extract_media_summary(media_sec.content) if media_sec else None,
    }


def wait_for_pr_head(repo_root: Path, repository: str, pr_number: int, head_sha: str, *, attempts: int = 4) -> dict[str, Any]:
    pr = fetch_pr_view(repo_root, repository, pr_number, fields=PR_VIEW_FIELDS)
    for _ in range(max(0, attempts - 1)):
        if pr.get("headRefOid") == head_sha:
            return pr
        if POLL_DELAY_SECONDS > 0:
            time.sleep(POLL_DELAY_SECONDS)
        pr = fetch_pr_view(repo_root, repository, pr_number, fields=PR_VIEW_FIELDS)
    return pr


def _verify_pr_concurrency(
    pr: dict[str, Any], *, expected_updated_at: str | None, expected_body_sha256: str | None,
    expected_title: str | None, require_updated_at: bool = True, context_note: str = "",
) -> None:
    prefix = f"{context_note}: " if context_note else ""
    if require_updated_at and expected_updated_at is not None and pr.get("updatedAt") != expected_updated_at:
        raise SubmitPRError(
            f"{prefix}remote PR updatedAt changed concurrently: expected {expected_updated_at!r}, got {pr.get('updatedAt')!r}; re-run inspect/plan"
        )
    actual_body = pr.get("body") if isinstance(pr.get("body"), str) else ""
    actual_fp = body_fingerprint(actual_body)
    if expected_body_sha256 is not None and actual_fp != expected_body_sha256:
        raise SubmitPRError(
            f"{prefix}remote PR body changed concurrently: expected sha256 {expected_body_sha256}, got {actual_fp}; re-run inspect/plan"
        )
    if expected_title is not None and pr.get("title") != expected_title:
        raise SubmitPRError(
            f"{prefix}remote PR title changed concurrently: expected {expected_title!r}, got {pr.get('title')!r}; re-run inspect/plan"
        )


def validate_attachments(files: Sequence[MediaAttachment], viewer_perm: str | None) -> None:
    if viewer_perm is not None and viewer_perm not in UPLOAD_PERMISSIONS:
        raise SubmitPRError(f"gh pr create --attach requires write access (viewerPermission={viewer_perm})")
    if len({Path(i.source).resolve() for i in files}) != len(files):
        raise SubmitPRError("the same file cannot be attached twice")
    for item in files:
        p = Path(item.source)
        if not p.is_file() or p.stat().st_size <= 0:
            raise SubmitPRError(f"{item.kind} file is missing or empty: {item.source}")


def push_head_branch(repo_root: Path, context: RepositoryContext, branch: str, head_sha: str) -> str:
    out = run_command(["git", "ls-remote", "--heads", context.head_push_url, f"refs/heads/{branch}"], cwd=repo_root).stdout.strip()
    remote_sha = out.split()[0] if out else None
    if remote_sha == head_sha:
        return "reused"
    if remote_sha is not None:
        if run_command(["git", "cat-file", "-e", f"{remote_sha}^{{commit}}"], cwd=repo_root, check=False).returncode != 0:
            run_command(["git", "fetch", "--no-tags", context.head_push_url, remote_sha], cwd=repo_root)
        if not is_ancestor(repo_root, remote_sha, head_sha):
            raise SubmitPRError(f"remote branch {context.head_remote}/{branch} diverged; force push is disabled")
        action = "updated"
    else:
        action = "created"
    run_command(["git", "push", "--no-follow-tags", context.head_push_url, f"{head_sha}:refs/heads/{branch}"], cwd=repo_root)
    return action


def ensure_local_branch(repo_root: Path, current: str | None, branch: str, head_sha: str) -> str:
    if current == branch:
        return "current"
    existing = local_branch_sha(repo_root, branch)
    if existing is None:
        run_command(["git", "branch", branch, head_sha], cwd=repo_root)
        return "created"
    if existing == head_sha:
        return "reused"
    if not is_ancestor(repo_root, existing, head_sha):
        raise SubmitPRError(f"local branch {branch} diverged: {existing}")
    run_command(["git", "branch", "-f", branch, head_sha], cwd=repo_root)
    return "updated"


def preflight_command(args: argparse.Namespace, repo_root: Path) -> dict[str, Any]:
    with optional_git_locks():
        context = resolve_repository_context(args, repo_root)
        protected = preflight_branch_safety(context, args, validated=set())
    return {
        "mode": "preflight", "repository": context.base_repository, "base_remote": context.base_remote,
        "base": context.base_branch, "default_branch": context.default_branch,
        "head_repository": context.head_repository, "head_remote": context.head_remote,
        "head_branch": args.head_branch, "current_branch": context.current_branch,
        "protected_branches": sorted(protected), "status": "passed",
    }


def _planned_branch_action(action: str) -> str:
    return {"created": "would-create", "updated": "would-update", "reused": "would-reuse", "current": "current"}[action]


def inspect_command(args: argparse.Namespace, repo_root: Path) -> dict[str, Any]:
    with optional_git_locks():
        context = resolve_repository_context(args, repo_root)
        validated: set[str] = set()
        protected = preflight_branch_safety(context, args, validated=validated)
        status = parse_status(run_command(["git", "status", "--porcelain=v1", "--untracked-files=all"], cwd=repo_root).stdout.rstrip("\n"))
        head_sha = git_out(repo_root, "rev-parse", "HEAD")
        context, protected, head_branch, branch_action, pr = resolve_target_pr(
            repo_root, context, protected, args, head_sha,
            include_remote=False, allow_missing=True, allow_suffix=True, validated=validated,
        )
        base_sha, head_sha, commits, files = ensure_commit_range(repo_root, context, args.issue_policy)

        head_owner = context.head_repository.split("/", 1)[0]
        head_query = f"{head_owner}:{head_branch}" if context.cross_repository else head_branch
        out: dict[str, Any] = {
            "mode": "inspect",
            "repository": context.base_repository,
            "base_remote": context.base_remote,
            "base": context.base_branch,
            "base_sha": base_sha,
            "head_repository": context.head_repository,
            "head_remote": context.head_remote,
            "head_branch": head_branch,
            "head_query": head_query,
            "is_cross_repository": context.cross_repository,
            "current_branch": context.current_branch,
            "head_sha": head_sha,
            "planned_branch_action": _planned_branch_action(branch_action),
            "protected_branches": sorted(protected),
            "working_tree": status,
            "local_range": {"base_sha": base_sha, "head_sha": head_sha, "commits": commits, "files": files},
            "has_open_pr": pr is not None,
        }
        if pr is not None:
            snap = _remote_pr_snapshot(pr)
            base_ref = f"refs/remotes/{context.base_remote}/{context.base_branch}"
            out["remote_pr"] = snap
            out["drift_signals"] = analyze_pr_drift(
                repo_root, base_ref, base_sha, pr, head_sha, commits, files, snap["body"], snap["title"],
            )
    return out


def build_update_plan(
    args: argparse.Namespace, repo_root: Path, context: RepositoryContext, protected: set[str],
    *, include_remote: bool, status_text: str | None = None, validated: set[str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    status = parse_status(
        run_command(["git", "status", "--porcelain=v1", "--untracked-files=all"], cwd=repo_root).stdout.rstrip("\n")
        if status_text is None else status_text
    )
    head_sha = git_out(repo_root, "rev-parse", "HEAD")
    context, protected, head_branch, branch_action, pr = resolve_target_pr(
        repo_root, context, protected, args, head_sha,
        include_remote=include_remote, allow_missing=False, allow_suffix=False, validated=validated,
    )
    assert pr is not None
    base_sha, head_sha, commits, files = ensure_commit_range(repo_root, context, args.issue_policy)
    if include_remote and pr.get("baseRefOid") != base_sha:
        raise SubmitPRError(
            f"remote PR baseRefOid ({pr.get('baseRefOid')!r}) differs from fetched base ({base_sha!r}); re-run inspect/plan"
        )

    snap = _remote_pr_snapshot(pr)
    _verify_pr_concurrency(
        pr,
        expected_updated_at=getattr(args, "expected_pr_updated_at", None),
        expected_body_sha256=getattr(args, "expected_pr_body_sha256", None),
        expected_title=getattr(args, "expected_pr_title", None),
        context_note="inspect-to-plan mismatch",
    )
    if args.draft and not snap["isDraft"]:
        raise SubmitPRError("--draft cannot be enabled on an existing non-draft PR during --update-existing")

    remote_title = snap["title"]
    if args.title is not None and args.title.strip() != remote_title:
        proposed_title = validate_title_text(args.title)
        has_title_drift = True
    else:
        proposed_title = remote_title
        has_title_drift = False
    if args.issue_policy == "forbid" and AUTO_CLOSE_RE.search(proposed_title):
        raise SubmitPRError("PR title contains a GitHub auto-closing Issue reference")

    proposed_body, updated_sections = apply_pr_body_updates(snap["body"], args)
    has_body_drift = not bodies_equal(snap["body"], proposed_body)
    body_diff = ""
    if has_body_drift:
        body_diff = "".join(difflib.unified_diff(
            normalize_newlines(snap["body"]).splitlines(keepends=True),
            normalize_newlines(proposed_body).splitlines(keepends=True),
            fromfile=f"pr/{snap['number']}/remote.md",
            tofile=f"pr/{snap['number']}/proposed.md",
        ))

    base_ref = f"refs/remotes/{context.base_remote}/{context.base_branch}"
    drift_signals = analyze_pr_drift(
        repo_root, base_ref, base_sha, pr, head_sha, commits, files, proposed_body, proposed_title,
    )
    head_owner = context.head_repository.split("/", 1)[0]
    head_query = f"{head_owner}:{head_branch}" if context.cross_repository else head_branch
    new_body_sha256 = body_fingerprint(proposed_body)
    plan: dict[str, Any] = {
        "repository": context.base_repository,
        "base_remote": context.base_remote,
        "base": context.base_branch,
        "base_sha": base_sha,
        "head_repository": context.head_repository,
        "head_remote": context.head_remote,
        "head_branch": head_branch,
        "head_query": head_query,
        "is_cross_repository": context.cross_repository,
        "current_branch": context.current_branch,
        "head_sha": head_sha,
        "branch_action": branch_action,
        "protected_branches": sorted(protected),
        "draft": snap["isDraft"],
        "issue_policy": args.issue_policy,
        "update_existing": True,
        "pr_number": snap["number"],
        "pr_url": snap["url"],
        "remote_pr": snap,
        "expected_head_sha": head_sha,
        "expected_base_sha": base_sha,
        "expected_pr_updated_at": snap["updatedAt"],
        "expected_pr_body_sha256": snap["body_sha256"],
        "expected_pr_title": remote_title,
        "expected_new_body_sha256": new_body_sha256,
        "title": proposed_title,
        "body": proposed_body,
        "has_title_drift": has_title_drift,
        "has_body_drift": has_body_drift,
        "has_substantive_drift": has_title_drift or has_body_drift,
        "updated_sections": updated_sections,
        "body_diff": body_diff,
        "commits": commits,
        "files": files,
        "proposed_drift_signals": drift_signals,
        "working_tree": status,
    }
    return plan, pr


def plan_command(args: argparse.Namespace, repo_root: Path) -> dict[str, Any]:
    validate_update_flags(args)
    with optional_git_locks():
        context = resolve_repository_context(args, repo_root)
        validated: set[str] = set()
        protected = preflight_branch_safety(context, args, validated=validated)
        if getattr(args, "update_existing", False):
            plan, _ = build_update_plan(args, repo_root, context, protected, include_remote=False, validated=validated)
        else:
            plan = build_plan(args, repo_root, context, protected, include_remote=False, validated=validated)
    action = plan.pop("branch_action")
    plan["planned_branch_action"] = _planned_branch_action(action)
    plan["mode"] = "plan"
    return plan


def _list_all_open_prs_for_head(repo_root: Path, plan: dict[str, Any]) -> list[dict[str, Any]]:
    return list_open_prs(
        repo_root, plan["repository"], None, plan["head_query"],
        is_cross=plan["is_cross_repository"], head_repo=plan["head_repository"], allow_multiple=True,
    )


def _ensure_no_stale_sibling_prs(
    all_open: Sequence[dict[str, Any]],
    *,
    head_branch: str,
    head_sha: str,
    exclude_pr_number: int | None = None,
) -> None:
    if stale := [
        p for p in all_open
        if p.get("number") != exclude_pr_number and p.get("headRefOid") != head_sha
    ]:
        raise SubmitPRError(
            f"pushing {head_branch!r} would advance open PR #{stale[0].get('number')} "
            f"(base={stale[0].get('baseRefName')!r}) at head {stale[0].get('headRefOid')} without drift check; "
            "use inspect and --update-existing on that PR (or separate the branches before pushing)"
        )


def apply_update_existing(args: argparse.Namespace, repo_root: Path) -> dict[str, Any]:
    missing_locks = [
        flag for flag, val in (
            ("--expected-head-sha", getattr(args, "expected_head_sha", None)),
            ("--expected-base-sha", getattr(args, "expected_base_sha", None)),
            ("--expected-pr-updated-at", getattr(args, "expected_pr_updated_at", None)),
            ("--expected-pr-body-sha256", getattr(args, "expected_pr_body_sha256", None)),
        ) if not val
    ]
    if getattr(args, "body_file", None) is not None and not getattr(args, "expected_new_body_sha256", None):
        missing_locks.append("--expected-new-body-sha256")
    if missing_locks:
        raise SubmitPRError(f"apply --update-existing requires concurrency lock flags: {', '.join(missing_locks)}")

    validated: set[str] = set()
    context = resolve_repository_context(args, repo_root)
    protected = preflight_branch_safety(context, args, validated=validated)
    if not context.base_explicit:
        head_sha = git_out(repo_root, "rev-parse", "HEAD")
        context, protected, _, _, _ = resolve_target_pr(
            repo_root, context, protected, args, head_sha,
            include_remote=False, allow_missing=False, allow_suffix=False, validated=validated,
        )

    run_command(
        ["git", "fetch", "--no-tags", context.base_remote, f"refs/heads/{context.base_branch}:refs/remotes/{context.base_remote}/{context.base_branch}"],
        cwd=repo_root,
    )
    plan, pr = build_update_plan(args, repo_root, context, protected, include_remote=True, status_text="", validated=validated)
    if plan["base_sha"] != args.expected_base_sha:
        raise SubmitPRError(f"base moved after preview: expected {args.expected_base_sha}, got {plan['base_sha']}")
    if plan["head_sha"] != args.expected_head_sha:
        raise SubmitPRError(f"HEAD changed after preview: expected {args.expected_head_sha}, got {plan['head_sha']}")
    expected_new_fp = getattr(args, "expected_new_body_sha256", None)
    if expected_new_fp is not None and plan["expected_new_body_sha256"] != expected_new_fp:
        raise SubmitPRError(
            f"proposed PR body changed after preview: expected sha256 {expected_new_fp}, got {plan['expected_new_body_sha256']}"
        )
    stale_refs = plan["proposed_drift_signals"]["stale_reference_candidates"]
    if stale_refs and not getattr(args, "allow_stale_references", False):
        tokens = ", ".join(f"{item['token']} ({item['section']})" for item in stale_refs)
        raise SubmitPRError(
            f"PR description still references deleted/missing targets: {tokens}; "
            "update the description or pass --allow-stale-references if intentionally mentioning removals"
        )

    all_open = _list_all_open_prs_for_head(repo_root, plan)
    if any(p.get("number") != plan["pr_number"] and p.get("baseRefName") == plan["base"] for p in all_open):
        raise SubmitPRError(f"multiple open PRs exist for {plan['head_branch']!r} -> {plan['base']!r}")
    _ensure_no_stale_sibling_prs(
        all_open,
        head_branch=plan["head_branch"],
        head_sha=plan["head_sha"],
        exclude_pr_number=plan["pr_number"],
    )

    branch_action = ensure_local_branch(repo_root, plan["current_branch"], plan["head_branch"], plan["head_sha"])
    push_action = push_head_branch(repo_root, context, plan["head_branch"], plan["head_sha"])

    pr_number = plan["pr_number"]
    repository = plan["repository"]
    has_title_drift = plan["has_title_drift"]
    has_body_drift = plan["has_body_drift"]
    orig_title = plan["remote_pr"]["title"]
    push_note = f"branch push {push_action} (head_sha={plan['head_sha']}), PR edit aborted before updating PR #{pr_number}"

    if has_title_drift or has_body_drift:
        try:
            latest = wait_for_pr_head(repo_root, repository, pr_number, plan["head_sha"]) if push_action != "reused" else fetch_pr_view(repo_root, repository, pr_number)
        except SubmitPRError as err:
            raise SubmitPRError(f"{push_note}: {err}") from err
        if latest.get("state") != "OPEN":
            raise SubmitPRError(f"{push_note}: PR state is {latest.get('state')!r}")
        if latest.get("headRefOid") != plan["head_sha"]:
            raise SubmitPRError(f"{push_note}: remote PR headRefOid is {latest.get('headRefOid')!r}, expected {plan['head_sha']!r}")
        if latest.get("baseRefOid") != plan["base_sha"]:
            raise SubmitPRError(f"{push_note}: PR baseRefOid moved or missing ({latest.get('baseRefOid')!r} != {plan['base_sha']!r})")
        if latest.get("baseRefName") != plan["base"] or latest.get("headRefName") != plan["head_branch"] or bool(latest.get("isDraft")) != plan["draft"]:
            raise SubmitPRError(f"{push_note}: PR base/head/draft metadata changed concurrently")
        _verify_pr_concurrency(
            latest,
            expected_updated_at=args.expected_pr_updated_at,
            expected_body_sha256=args.expected_pr_body_sha256,
            expected_title=orig_title,
            require_updated_at=(push_action == "reused"),
            context_note=push_note,
        )
        with tempfile.TemporaryDirectory(prefix="submit-pr-") as tmpdir:
            cmd = ["gh", "pr", "edit", str(pr_number), "--repo", repository]
            if has_title_drift:
                cmd.extend(("--title", plan["title"]))
            if has_body_drift:
                body_path = Path(tmpdir) / "body.md"
                body_path.write_bytes(plan["body"].encode("utf-8"))
                cmd.extend(("--body-file", str(body_path)))
            try:
                run_command(cmd, cwd=repo_root)
            except SubmitPRError as err:
                raise SubmitPRError(f"{push_note}: {err}") from err
        try:
            pr = fetch_pr_view(repo_root, repository, pr_number)
        except SubmitPRError as err:
            raise SubmitPRError(
                f"branch push {push_action} (head_sha={plan['head_sha']}) and gh pr edit executed for PR #{pr_number}, "
                f"but post-edit verification read failed: {err}"
            ) from err
        pr_action = "updated"
    else:
        try:
            pr = wait_for_pr_head(repo_root, repository, pr_number, plan["head_sha"]) if push_action != "reused" else pr
        except SubmitPRError as err:
            raise SubmitPRError(
                f"branch push {push_action} (head_sha={plan['head_sha']}) succeeded for PR #{pr_number} (body untouched), "
                f"but post-push verification read failed: {err}"
            ) from err
        pr_action = "reused"

    verify_pr(
        pr, plan,
        require_head_sha=True,
        require_base_sha=True,
        check_body=True,
        exact_trailing=True,
    )
    return {
        "mode": "apply",
        "update_existing": True,
        "repository": repository,
        "base_remote": plan["base_remote"],
        "base": plan["base"],
        "base_sha": plan["base_sha"],
        "head_repository": plan["head_repository"],
        "head_remote": plan["head_remote"],
        "head": plan["head_branch"],
        "head_sha": plan["head_sha"],
        "is_cross_repository": plan["is_cross_repository"],
        "draft": plan["draft"],
        "issue_policy": plan["issue_policy"],
        "branch_action": branch_action,
        "push_action": push_action,
        "pr_action": pr_action,
        "title_updated": has_title_drift,
        "body_updated": has_body_drift,
        "updated_sections": plan["updated_sections"],
        "pr_number": pr.get("number"),
        "pr_url": pr.get("url"),
        "pr_updated_at": pr.get("updatedAt"),
        "pr_body_sha256": body_fingerprint(pr.get("body") or ""),
        "pr_verification": {
            "status": "passed",
            "state": pr.get("state"),
            "title": pr.get("title"),
            "head_sha": pr.get("headRefOid"),
        },
    }


def apply_command(args: argparse.Namespace, repo_root: Path) -> dict[str, Any]:
    validate_update_flags(args)
    if run_command(["git", "status", "--porcelain=v1", "--untracked-files=all"], cwd=repo_root).stdout.strip():
        raise SubmitPRError("apply requires a clean working tree; commit staged content and preserve unstaged/untracked files")
    if getattr(args, "update_existing", False):
        return apply_update_existing(args, repo_root)

    content = prepare_content(args)
    files = content.media_files
    validated: set[str] = set()
    context = resolve_repository_context(args, repo_root)
    protected = preflight_branch_safety(context, args, validated=validated)

    # Fetch base first so ensure_commit_range sees the exact remote base.
    run_command(["git", "fetch", "--no-tags", context.base_remote, f"refs/heads/{context.base_branch}:refs/remotes/{context.base_remote}/{context.base_branch}"], cwd=repo_root)
    plan = build_plan(args, repo_root, context, protected, include_remote=True, status_text="", content=content, validated=validated)
    if args.expected_head_sha and plan["head_sha"] != args.expected_head_sha:
        raise SubmitPRError(f"HEAD changed after preview: expected {args.expected_head_sha}, got {plan['head_sha']}")

    all_open = _list_all_open_prs_for_head(repo_root, plan)
    open_prs = [p for p in all_open if p.get("baseRefName") == plan["base"]]
    other_prs = [p for p in all_open if p.get("baseRefName") != plan["base"]]
    if len(open_prs) > 1:
        raise SubmitPRError("multiple open PRs exist for the same head/base")
    if not context.base_explicit and not open_prs and other_prs:
        raise SubmitPRError(
            f"open PR #{other_prs[0].get('number')} already exists for {plan['head_branch']!r} targeting base {other_prs[0].get('baseRefName')!r}; "
            "use inspect and --update-existing (or pass explicit --base to target another base)"
        )
    _ensure_no_stale_sibling_prs(other_prs, head_branch=plan["head_branch"], head_sha=plan["head_sha"])
    if open_prs:
        if "headRepositoryOwner" not in open_prs[0]:
            open_prs = [fetch_pr_view(repo_root, plan["repository"], open_prs[0]["number"], fields=PR_JSON_FIELDS)]
        if open_prs[0].get("headRefOid") != plan["head_sha"]:
            raise SubmitPRError(
                f"open PR #{open_prs[0].get('number')} already exists at head {open_prs[0].get('headRefOid')}; "
                "use inspect and --update-existing to run drift check before pushing new commits"
            )
        verify_pr(open_prs[0], plan, require_head_sha=False, check_body=not files)
    elif files:
        validate_attachments(files, context.base_viewer_permission)

    branch_action = ensure_local_branch(repo_root, plan["current_branch"], plan["head_branch"], plan["head_sha"])
    push_action = push_head_branch(repo_root, context, plan["head_branch"], plan["head_sha"])

    warning = ""
    if open_prs:
        pr = open_prs[0]
        pr_action = "reused"
        if pr.get("headRefOid") != plan["head_sha"]:
            pr = run_json(["gh", "pr", "view", str(pr["number"]), "--repo", plan["repository"], "--json", PR_JSON_FIELDS], cwd=repo_root)
        verify_pr(pr, plan, require_head_sha=True, check_body=not files)
    else:
        upload_body = render_pr_body(content, attach_on_create=True) if files else plan["body"]
        with tempfile.TemporaryDirectory(prefix="submit-pr-") as tmpdir:
            body_file = Path(tmpdir) / "body.md"
            body_file.write_text(upload_body, encoding="utf-8")
            cmd = [
                "gh", "pr", "create", "--repo", plan["repository"], "--base", plan["base"],
                "--head", plan["head_query"], "--title", plan["title"], "--body-file", str(body_file),
                *(["--draft"] if plan["draft"] else []),
            ]
            attach_dir = Path(tmpdir) / "attachments"
            if files:
                attach_dir.mkdir()
            for idx, item in enumerate(files, start=1):
                staged = attach_dir / f"attachment-{idx}{Path(item.source).suffix.lower()}"
                shutil.copyfile(item.source, staged)
                cmd.extend(("--attach", f"{staged}#{item.label}" if item.kind == "screenshot" else str(staged)))
            res = run_command(cmd, cwd=repo_root, check=not files)
        url = res.stdout.strip().splitlines()[-1] if res.stdout.strip() else ""
        if not re.fullmatch(rf"https://github\.com/{re.escape(plan['repository'])}/pull/[1-9]\d*", url):
            raise SubmitPRError(f"gh pr create did not return a PR URL: {res.stderr.strip()}")
        if res.returncode != 0:
            warning = res.stderr.strip()
        pr = run_json(["gh", "pr", "view", url, "--repo", plan["repository"], "--json", PR_JSON_FIELDS], cwd=repo_root)
        verify_pr(pr, plan, require_head_sha=True, check_body=not files)
        pr_action = "created"

    result: dict[str, Any] = {
        "mode": "apply", "repository": plan["repository"], "base_remote": plan["base_remote"], "base": plan["base"],
        "head_repository": plan["head_repository"], "head_remote": plan["head_remote"],
        "head": plan["head_branch"], "head_sha": plan["head_sha"],
        "is_cross_repository": plan["is_cross_repository"], "draft": plan["draft"], "issue_policy": plan["issue_policy"],
        "branch_action": branch_action, "push_action": push_action, "pr_action": pr_action,
        "pr_number": pr.get("number"), "pr_url": pr.get("url"),
        "pr_verification": {"status": "passed", "state": pr.get("state"), "title": pr.get("title"), "head_sha": pr.get("headRefOid")},
        "needs_media": content.media_incomplete or (content.ui_change and not content.media and not files),
    }
    if warning:
        result["attachment_warning"] = warning
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Preflight, inspect, plan, or submit/update a GitHub PR from the current checkout.")
    subs = parser.add_subparsers(dest="command", required=True)
    for cmd in ("preflight", "inspect", "plan", "apply"):
        sub = subs.add_parser(cmd)
        for flag in ("--repo", "--repo-root", "--base", "--base-remote", "--head-remote", "--head-branch"):
            sub.add_argument(flag)
        sub.add_argument("--protected-branch", action="append", default=[])
        if cmd == "preflight":
            continue
        if cmd == "inspect":
            sub.add_argument("--pr", type=int)
            sub.add_argument("--issue-policy", choices=("neutral", "allow", "forbid"), default="neutral")
            continue
        for flag in ("--title", "--context", "--changes", "--verification"):
            sub.add_argument(flag)
        sub.add_argument("--issue", action="append", default=[])
        sub.add_argument("--related-pr", action="append", nargs=2, default=[])
        sub.add_argument("--issue-policy", choices=("neutral", "allow", "forbid"), default="neutral")
        sub.add_argument("--ui-change", action="store_true")
        for opt in ("screenshot", "video"):
            sub.add_argument(f"--{opt}", action=AppendMedia, dest="media", nargs=2, default=[])
            sub.add_argument(f"--{opt}-file", action=AppendMedia, dest="media_files", nargs=2, default=[])
        sub.add_argument("--screenshots-incomplete", action="store_true")
        sub.add_argument("--media-incomplete", action="store_true")
        sub.add_argument("--draft", action="store_true")
        sub.add_argument("--update-existing", action="store_true")
        sub.add_argument("--pr", type=int)
        sub.add_argument("--replace-in", action="append", nargs=3, metavar=("SECTION", "OLD", "NEW"), default=[])
        sub.add_argument("--clear-issues", action="store_true")
        sub.add_argument("--media-policy", choices=("preserve", "append", "replace"), default="preserve")
        sub.add_argument("--body-file")
        sub.add_argument("--allow-stale-references", action="store_true")
        sub.add_argument("--expected-pr-updated-at")
        sub.add_argument("--expected-pr-body-sha256")
        sub.add_argument("--expected-pr-title")
        if cmd == "apply":
            sub.add_argument("--expected-head-sha")
            sub.add_argument("--expected-base-sha")
            sub.add_argument("--expected-new-body-sha256")
    return parser


def main() -> int:
    try:
        args = build_parser().parse_args()
        cwd = Path(args.repo_root).resolve() if args.repo_root else Path.cwd()
        repo_root = Path(git_out(cwd, "rev-parse", "--show-toplevel")).resolve()
        handlers = {"preflight": preflight_command, "inspect": inspect_command, "plan": plan_command, "apply": apply_command}
        print(json.dumps(handlers[args.command](args, repo_root), ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    except SubmitPRError as err:
        print(f"submit-pr: error: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
