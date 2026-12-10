"""Local directory and file skill sources."""

from __future__ import annotations

from pathlib import Path

from ..archive import SourceError
from .base import SkillCandidate


class LocalSource:
    name = "local"

    def supports(self, reference: str) -> bool:
        if "://" in reference or reference.startswith("git@"):
            return False
        try:
            return Path(reference).expanduser().exists()
        except OSError:
            return False

    async def acquire(self, reference: str) -> SkillCandidate:
        path = Path(reference).expanduser()
        if not path.exists():
            raise SourceError(f"Local skill path does not exist: {path}")
        resolved = path.resolve()
        directory = resolved.parent if resolved.is_file() else resolved
        return SkillCandidate(directory=directory, source=reference, strategy=self.name)
