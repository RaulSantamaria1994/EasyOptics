"""Git adapter for the evaluated-input fingerprint (issue #166, option A of #143).

The fingerprint is the commit SHA plus the git object id of each evaluated path
at that commit. Object ids hash committed content (LF line endings), so they are
the same on every operating system and the CI can recompute them.
"""

import shutil

# git is called with a fixed argument list and shell=False; no user input.
import subprocess  # nosec B404
from collections.abc import Sequence
from pathlib import Path

from easyoptics.domain.evaluation import InputFingerprint


class GitInputFingerprinter:
    """`InputFingerprinter` backed by the local git repository."""

    def __init__(
        self, repo_root: Path | None = None, *, require_clean: bool = True
    ) -> None:
        """Use `repo_root`, or the repository of the current directory.

        `require_clean` is for whoever writes a report: the measured working tree
        must be the commit. The CI check only reads committed objects, so it
        turns it off; its checkout may hold untracked build files.
        """
        git = shutil.which("git")
        if git is None:
            raise RuntimeError("git executable not found on PATH")
        self._git = git
        self._cwd = repo_root
        self._require_clean = require_clean

    def _run(self, *args: str) -> str:
        completed = subprocess.run(  # nosec B603
            [self._git, *args],
            cwd=self._cwd,
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"git {' '.join(args)} failed: {completed.stderr.strip()}"
            )
        return completed.stdout.strip()

    def fingerprint(self, paths: Sequence[str]) -> InputFingerprint:
        """Return commit and object ids, or fail if a path has uncommitted changes."""
        dirty = (
            self._run("status", "--porcelain", "--untracked-files=all", "--", *paths)
            if self._require_clean
            else ""
        )
        if dirty:
            raise RuntimeError(
                "evaluated inputs have uncommitted changes; commit them first:\n"
                + dirty
            )
        commit = self._run("rev-parse", "HEAD")
        object_ids = {
            path: self._run("rev-parse", f"{commit}:{path}") for path in paths
        }
        return InputFingerprint(commit=commit, paths=object_ids)
