"""
repo_loader.py — Repository ingestion module.

Clones a GitHub repository and scans it for supported source files.
"""

import os
import shutil
from pathlib import Path
from urllib.parse import urlparse

from git import Repo


# Supported source file extensions and their language names
SUPPORTED_EXTENSIONS: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".ts": "typescript",
    ".java": "java",
    ".go": "go",
    ".rs": "rust",
}

# Directories to skip during scanning
IGNORED_DIRS: set[str] = {"node_modules", "build", "dist", ".git", "__pycache__", ".venv", "venv"}

# Default local storage root for cloned repos
DEFAULT_REPOS_DIR = Path(__file__).resolve().parent.parent / "data" / "repos"


class RepoLoader:
    """Handles cloning a GitHub repository and discovering source files."""

    def __init__(self, repos_dir: Path | str = DEFAULT_REPOS_DIR) -> None:
        self.repos_dir = Path(repos_dir)
        self.repos_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def load(self, repo_url: str) -> tuple[Path, list[tuple[str, str]]]:
        """Clone *repo_url* and return ``(repo_path, [(filepath, language), ...])``.

        If the repo already exists locally it is removed and re-cloned so
        the index always reflects the latest code.
        """
        repo_name = self._extract_repo_name(repo_url)
        repo_path = self.repos_dir / repo_name

        # Fresh clone every time
        if repo_path.exists():
            shutil.rmtree(repo_path)

        self._clone(repo_url, repo_path)
        files = self._scan_files(repo_path)
        return repo_path, files

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_repo_name(url: str) -> str:
        """Derive a filesystem-safe repo name from a GitHub URL."""
        parsed = urlparse(url)
        path = parsed.path.strip("/")
        if path.endswith(".git"):
            path = path[:-4]
        return path.replace("/", "_")

    @staticmethod
    def _clone(url: str, dest: Path) -> None:
        """Clone *url* into *dest* (shallow clone for speed)."""
        Repo.clone_from(url, str(dest), depth=1)

    @staticmethod
    def _scan_files(root: Path) -> list[tuple[str, str]]:
        """Walk *root* and collect supported source files.

        Returns a list of ``(relative_path, language)`` tuples.
        """
        results: list[tuple[str, str]] = []
        for dirpath, dirnames, filenames in os.walk(root):
            # Prune ignored directories in-place so os.walk skips them
            dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS]

            for fname in filenames:
                ext = os.path.splitext(fname)[1]
                if ext in SUPPORTED_EXTENSIONS:
                    full = Path(dirpath) / fname
                    rel = full.relative_to(root)
                    results.append((str(rel), SUPPORTED_EXTENSIONS[ext]))
        return results
