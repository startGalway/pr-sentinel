"""Unified git diff parser."""

from __future__ import annotations

import re

from pr_sentinel.models import DiffFile, ParsedDiff

_DIFF_HEADER_RE = re.compile(r"^diff --git a/(.+?) b/(.+?)$")
_HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def _is_test_path(path: str) -> bool:
    lower = path.lower()
    parts = lower.split("/")
    filename = parts[-1] if parts else ""
    return (
        "tests" in parts
        or "test" in parts
        or filename.startswith("test_")
        or filename.endswith("_test.py")
        or ".test." in filename
        or ".spec." in filename
    )


def parse_unified_diff(raw_diff: str) -> ParsedDiff:
    """Parse unified git diff text into structured file and line records."""
    files: list[DiffFile] = []
    current_file: DiffFile | None = None
    current_hunk_lines: list[str] = []
    new_line_no = 0
    old_line_no = 0

    def _flush_hunk() -> None:
        nonlocal current_hunk_lines
        if current_file is not None and current_hunk_lines:
            current_file.hunks.append("\n".join(current_hunk_lines))
            current_hunk_lines = []

    for line in raw_diff.splitlines():
        header_match = _DIFF_HEADER_RE.match(line)
        if header_match:
            _flush_hunk()
            if current_file is not None:
                files.append(current_file)
            b_path = header_match.group(2)
            current_file = DiffFile(path=b_path, is_test=_is_test_path(b_path))
            continue

        if current_file is None:
            continue

        if line.startswith("new file mode"):
            current_file.is_new = True
            continue
        if line.startswith("deleted file mode"):
            current_file.is_deleted = True
            continue
        if line.startswith("--- ") or line.startswith("+++ ") or line.startswith("index "):
            continue

        hunk_match = _HUNK_HEADER_RE.match(line)
        if hunk_match:
            _flush_hunk()
            new_line_no = int(hunk_match.group(1))
            old_match = re.match(r"^@@ -(\d+)", line)
            old_line_no = int(old_match.group(1)) if old_match else 0
            current_hunk_lines.append(line)
            continue

        if line.startswith("+") and not line.startswith("+++"):
            content = line[1:]
            current_file.added_lines.append((new_line_no, content))
            current_hunk_lines.append(f"+{new_line_no}: {content}")
            new_line_no += 1
        elif line.startswith("-") and not line.startswith("---"):
            content = line[1:]
            current_file.removed_lines.append((old_line_no, content))
            current_hunk_lines.append(f"-{old_line_no}: {content}")
            old_line_no += 1
        else:
            if current_hunk_lines:
                current_hunk_lines.append(line)
            if line.startswith(" "):
                new_line_no += 1
                old_line_no += 1

    _flush_hunk()
    if current_file is not None:
        files.append(current_file)

    return ParsedDiff(files=files, raw_diff=raw_diff)
