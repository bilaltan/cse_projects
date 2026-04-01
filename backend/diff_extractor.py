import re
from models import FileDiff, HunkDiff, LineChange


LANGUAGE_MAP = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".mjs": "javascript",
    ".cjs": "javascript",
}

SUPPORTED_LANGUAGES = set(LANGUAGE_MAP.values())


def detect_language(path: str) -> str:
    for ext, lang in LANGUAGE_MAP.items():
        if path.endswith(ext):
            return lang
    return "unknown"


def parse_diff(raw_diff: str) -> list[FileDiff]:
    """
    Parse a unified diff string into a list of FileDiff objects.
    Only returns files in supported languages (Python, JS, TS).
    """
    file_diffs: list[FileDiff] = []

    # Split the diff into per-file sections
    file_sections = re.split(r"(?=^diff --git )", raw_diff, flags=re.MULTILINE)

    for section in file_sections:
        if not section.strip():
            continue

        # Extract file path from "diff --git a/... b/..."
        path_match = re.search(r"^diff --git a/.+ b/(.+)$", section, re.MULTILINE)
        if not path_match:
            continue
        path = path_match.group(1).strip()

        language = detect_language(path)
        if language not in SUPPORTED_LANGUAGES:
            continue

        hunks = _parse_hunks(section)
        lines_added = sum(
            1 for h in hunks for l in h.lines if l.change_type == "added"
        )
        lines_removed = sum(
            1 for h in hunks for l in h.lines if l.change_type == "removed"
        )

        file_diffs.append(
            FileDiff(
                path=path,
                language=language,
                lines_added=lines_added,
                lines_removed=lines_removed,
                hunks=hunks,
            )
        )

    return file_diffs


def _parse_hunks(section: str) -> list[HunkDiff]:
    """Parse all hunks (@@...) within a single file section."""
    hunks: list[HunkDiff] = []

    # Each hunk starts with @@ -a,b +c,d @@
    hunk_pattern = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", re.MULTILINE)
    hunk_matches = list(hunk_pattern.finditer(section))

    for i, match in enumerate(hunk_matches):
        start_line = int(match.group(1))
        hunk_start = match.end()
        hunk_end = hunk_matches[i + 1].start() if i + 1 < len(hunk_matches) else len(section)

        hunk_body = section[hunk_start:hunk_end]
        lines: list[LineChange] = []
        current_line = start_line

        for raw_line in hunk_body.splitlines():
            if raw_line.startswith("+"):
                lines.append(LineChange(line_no=current_line, content=raw_line[1:], change_type="added"))
                current_line += 1
            elif raw_line.startswith("-"):
                lines.append(LineChange(line_no=current_line, content=raw_line[1:], change_type="removed"))
                # Removed lines don't advance the new-file line counter
            elif raw_line.startswith("\\"):
                # "\ No newline at end of file" — skip
                continue
            else:
                lines.append(LineChange(line_no=current_line, content=raw_line, change_type="context"))
                current_line += 1

        if lines:
            hunks.append(HunkDiff(start_line=start_line, lines=lines))

    return hunks


def get_added_lines(file_diff: FileDiff) -> list[LineChange]:
    """Return only the added lines from a FileDiff (the lines we analyze for risk)."""
    return [
        line
        for hunk in file_diff.hunks
        for line in hunk.lines
        if line.change_type == "added"
    ]
