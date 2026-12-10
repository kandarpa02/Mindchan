"""GitHub convenience adapter.

GitHub is a supported source because users reference it constantly, not because
installation depends on it. This adapter only translates GitHub URLs into an
archive or raw-document acquisition; all validation stays in the installer.
"""

from __future__ import annotations

import asyncio
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from ..archive import SourceError, download, extract_archive, only_directory, write_document
from .base import SkillCandidate


class GitHubSource:
    name = "github"
    host = "github.com"

    def _normalize(self, reference: str) -> str:
        if reference.startswith("gh:"):
            return f"https://github.com/{reference[3:].lstrip('/')}"
        if reference.startswith("github.com/"):
            return f"https://{reference}"
        return reference

    def supports(self, reference: str) -> bool:
        if reference.startswith("gh:"):
            return True
        return urlparse(self._normalize(reference)).hostname == self.host

    @staticmethod
    def _parts(reference: str) -> list[str]:
        return [part for part in urlparse(reference).path.split("/") if part]

    async def acquire(self, reference: str) -> SkillCandidate:
        url = self._normalize(reference)
        parts = self._parts(url)
        if len(parts) < 2:
            raise SourceError(
                "A GitHub reference must include an owner and repository, "
                "for example https://github.com/owner/repository."
            )
        owner, repository = parts[0], parts[1]
        if repository.endswith(".git"):
            repository = repository[:-4]
        rest = parts[2:]
        root = Path(tempfile.mkdtemp(prefix="mindchan-skill-github-"))
        try:
            if rest[:1] == ["blob"] and len(rest) >= 4:
                revision = rest[1]
                file_path = "/".join(rest[2:])
                if not file_path.endswith("SKILL.md"):
                    raise SourceError(
                        "GitHub blob URLs are supported only for a SKILL.md file. "
                        "Use a /tree/<ref>/<path> URL for a skill directory."
                    )
                raw_url = (
                    f"https://raw.githubusercontent.com/{owner}/{repository}/"
                    f"{revision}/{file_path}"
                )
                downloaded = root / "download"
                await asyncio.to_thread(download, raw_url, downloaded)
                document_root = root / "document"
                await asyncio.to_thread(write_document, document_root, downloaded.read_bytes())
                return SkillCandidate(
                    directory=document_root,
                    source=reference,
                    strategy=self.name,
                    _temporary_root=root,
                )

            revision = "HEAD"
            subdirectory: str | None = None
            if rest[:1] == ["tree"] and len(rest) >= 2:
                revision = rest[1]
                subdirectory = "/".join(rest[2:]) or None
            elif rest[:2] == ["archive", "refs"]:
                # /archive/refs/heads/main.zip and similar direct archive links
                raise SourceError(
                    "Use the repository URL plus a /tree/<ref>/<path> URL instead "
                    "of a GitHub archive link."
                )

            archive = root / "repository.zip"
            archive_url = (
                f"https://codeload.github.com/{owner}/{repository}/zip/{revision}"
            )
            await asyncio.to_thread(download, archive_url, archive)
            extracted = root / "extracted"
            await asyncio.to_thread(extract_archive, archive, extracted)
            staged = only_directory(extracted)
            if subdirectory:
                selected = (staged / subdirectory).resolve()
                if staged.resolve() not in selected.parents and selected != staged.resolve():
                    raise SourceError(
                        f"GitHub path {subdirectory!r} is outside the repository."
                    )
                if not selected.is_dir():
                    raise SourceError(
                        f"GitHub path {subdirectory!r} was not found in the repository."
                    )
                staged = selected
            return SkillCandidate(
                directory=staged,
                source=reference,
                strategy=self.name,
                _temporary_root=root,
            )
        except BaseException:
            shutil.rmtree(root, ignore_errors=True)
            raise
