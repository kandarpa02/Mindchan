"""Guard against committing unresolved merge conflict markers.

A merge that keeps both sides leaves ``<<<<<<<``/``>>>>>>>`` lines in source
files. They silently break the dashboard JavaScript at runtime and stop pytest
collection, so they are checked here instead of relying on review.
"""

import subprocess
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent

TEXT_SUFFIXES = {
    ".css",
    ".html",
    ".js",
    ".json",
    ".md",
    ".py",
    ".toml",
    ".txt",
    ".yaml",
    ".yml",
}

START_MARKERS = (b"<<<<<<< ", b"<<<<<<<\n", b"<<<<<<<\r\n")
END_MARKERS = (b">>>>>>> ", b">>>>>>>\n", b">>>>>>>\r\n")


def tracked_source_files() -> list[Path]:
    tracked = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=REPOSITORY_ROOT,
        check=True,
        capture_output=True,
    ).stdout
    return [
        REPOSITORY_ROOT / name.decode("utf-8")
        for name in tracked.split(b"\0")
        if name and Path(name.decode("utf-8")).suffix in TEXT_SUFFIXES
    ]


class ConflictMarkerTests(unittest.TestCase):
    def test_no_tracked_source_file_contains_conflict_markers(self):
        offenders = []
        for path in tracked_source_files():
            if not path.is_file():
                continue
            for line_number, line in enumerate(path.read_bytes().splitlines(keepends=True), start=1):
                if line.startswith(START_MARKERS) or line.startswith(END_MARKERS):
                    offenders.append(f"{path.relative_to(REPOSITORY_ROOT)}:{line_number}")
        self.assertEqual(offenders, [], "Unresolved merge conflict markers found")

    def test_git_index_has_no_unmerged_entries(self):
        unmerged = subprocess.run(
            ["git", "ls-files", "--unmerged"],
            cwd=REPOSITORY_ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        self.assertEqual(unmerged, "", "The index still has unresolved conflicts")


if __name__ == "__main__":
    unittest.main()
