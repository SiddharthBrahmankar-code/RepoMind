"""
file_parser.py — Source-code aware file reader.

Reads source files and extracts top-level logical units (functions, classes)
using lightweight regex heuristics.  Falls back to returning the full file
content when no structure is detected.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class CodeUnit:
    """A logical unit of code (function, class, or whole-file)."""

    content: str
    unit_type: str          # "function" | "class" | "module"
    name: str               # identifier or filename
    start_line: int
    end_line: int
    filename: str = ""
    language: str = ""


# ── Language-specific patterns ──────────────────────────────────────────

# Each pattern matches a *definition* line.  We capture everything from
# that line until the next definition (or EOF) as one code unit.

_PATTERNS: dict[str, list[tuple[str, re.Pattern[str]]]] = {
    "python": [
        ("class",    re.compile(r"^class\s+(\w+)")),
        ("function", re.compile(r"^def\s+(\w+)")),
    ],
    "javascript": [
        ("function", re.compile(r"^(?:export\s+)?(?:async\s+)?function\s+(\w+)")),
        ("class",    re.compile(r"^(?:export\s+)?class\s+(\w+)")),
    ],
    "typescript": [
        ("function", re.compile(r"^(?:export\s+)?(?:async\s+)?function\s+(\w+)")),
        ("class",    re.compile(r"^(?:export\s+)?class\s+(\w+)")),
    ],
    "java": [
        ("class",    re.compile(r"^(?:public|private|protected)?\s*class\s+(\w+)")),
        ("function", re.compile(r"^(?:\s*)(?:public|private|protected)?\s+\w+\s+(\w+)\s*\(")),
    ],
    "go": [
        ("function", re.compile(r"^func\s+(?:\(\w+\s+\*?\w+\)\s+)?(\w+)")),
        ("class",    re.compile(r"^type\s+(\w+)\s+struct")),
    ],
    "rust": [
        ("function", re.compile(r"^(?:pub\s+)?fn\s+(\w+)")),
        ("class",    re.compile(r"^(?:pub\s+)?struct\s+(\w+)")),
    ],
}


class FileParser:
    """Parse a source file into a list of :class:`CodeUnit` objects."""

    def parse(self, filepath: str | Path, language: str) -> list[CodeUnit]:
        """Read *filepath* and split into code units.

        Args:
            filepath: Absolute or relative path to the source file.
            language: One of the keys in ``_PATTERNS``.

        Returns:
            A list of ``CodeUnit`` instances.  At minimum one unit covering
            the entire file is returned.
        """
        path = Path(filepath)
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return []

        lines = content.splitlines(keepends=True)
        patterns = _PATTERNS.get(language, [])

        # Find all definition boundary lines
        boundaries: list[tuple[int, str, str]] = []  # (line_idx, type, name)
        for idx, line in enumerate(lines):
            stripped = line.lstrip()
            for unit_type, pat in patterns:
                m = pat.match(stripped)
                if m:
                    boundaries.append((idx, unit_type, m.group(1)))
                    break

        if not boundaries:
            # No recognisable structure → return entire file as one unit
            return [
                CodeUnit(
                    content=content,
                    unit_type="module",
                    name=path.name,
                    start_line=1,
                    end_line=len(lines),
                    filename=str(path),
                    language=language,
                )
            ]

        units: list[CodeUnit] = []
        for i, (start_idx, utype, uname) in enumerate(boundaries):
            end_idx = boundaries[i + 1][0] - 1 if i + 1 < len(boundaries) else len(lines) - 1
            chunk = "".join(lines[start_idx : end_idx + 1])
            units.append(
                CodeUnit(
                    content=chunk,
                    unit_type=utype,
                    name=uname,
                    start_line=start_idx + 1,
                    end_line=end_idx + 1,
                    filename=str(path),
                    language=language,
                )
            )

        return units
