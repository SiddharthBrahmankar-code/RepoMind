"""
chunker.py — Code chunking module.

Splits parsed code units into manageable chunks for embedding.
Prefers function/class boundaries; falls back to size-based splitting.
"""

from __future__ import annotations

from dataclasses import dataclass


DEFAULT_CHUNK_SIZE = 700       # characters
DEFAULT_CHUNK_OVERLAP = 100    # characters of overlap between consecutive chunks


@dataclass
class CodeChunk:
    """A chunk of code ready for embedding."""

    content: str
    metadata: dict
    """Keys: filename, language, start_line, end_line, unit_name, unit_type."""


class CodeChunker:
    """Split :class:`~file_parser.CodeUnit` objects into :class:`CodeChunk` instances."""

    def __init__(
        self,
        max_chunk_size: int = DEFAULT_CHUNK_SIZE,
        overlap: int = DEFAULT_CHUNK_OVERLAP,
    ) -> None:
        self.max_chunk_size = max_chunk_size
        self.overlap = overlap

    def chunk_units(self, units: list) -> list[CodeChunk]:
        """Process a list of ``CodeUnit`` objects and return chunks.

        Small units are kept as-is.  Large units are split by size with
        line-aware boundaries so we never cut in the middle of a line.
        """
        chunks: list[CodeChunk] = []
        for unit in units:
            if len(unit.content) <= self.max_chunk_size:
                chunks.append(self._unit_to_chunk(unit, unit.start_line, unit.end_line))
            else:
                chunks.extend(self._split_unit(unit))
        return chunks

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    @staticmethod
    def _unit_to_chunk(unit, start_line: int, end_line: int) -> CodeChunk:
        return CodeChunk(
            content=unit.content,
            metadata={
                "filename": unit.filename,
                "language": unit.language,
                "start_line": start_line,
                "end_line": end_line,
                "unit_name": unit.name,
                "unit_type": unit.unit_type,
            },
        )

    def _split_unit(self, unit) -> list[CodeChunk]:
        """Split a large code unit into size-based chunks along line breaks."""
        lines = unit.content.splitlines(keepends=True)
        chunks: list[CodeChunk] = []
        current_lines: list[str] = []
        current_len = 0
        chunk_start_line = unit.start_line

        for i, line in enumerate(lines):
            current_lines.append(line)
            current_len += len(line)

            if current_len >= self.max_chunk_size:
                content = "".join(current_lines)
                end_line = chunk_start_line + len(current_lines) - 1
                chunks.append(
                    CodeChunk(
                        content=content,
                        metadata={
                            "filename": unit.filename,
                            "language": unit.language,
                            "start_line": chunk_start_line,
                            "end_line": end_line,
                            "unit_name": unit.name,
                            "unit_type": unit.unit_type,
                        },
                    )
                )

                # Overlap: keep the last few lines for context continuity
                overlap_lines: list[str] = []
                overlap_len = 0
                for ol in reversed(current_lines):
                    if overlap_len + len(ol) > self.overlap:
                        break
                    overlap_lines.insert(0, ol)
                    overlap_len += len(ol)

                chunk_start_line = end_line - len(overlap_lines) + 1
                current_lines = list(overlap_lines)
                current_len = overlap_len

        # Remaining lines
        if current_lines:
            content = "".join(current_lines)
            end_line = chunk_start_line + len(current_lines) - 1
            chunks.append(
                CodeChunk(
                    content=content,
                    metadata={
                        "filename": unit.filename,
                        "language": unit.language,
                        "start_line": chunk_start_line,
                        "end_line": end_line,
                        "unit_name": unit.name,
                        "unit_type": unit.unit_type,
                    },
                )
            )

        return chunks
