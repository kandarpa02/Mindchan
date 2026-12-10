"""Remote HTTP and generic Git skill sources."""

from __future__ import annotations

import asyncio
import os
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from ..archive import (
    SourceError,
    download,
    extract_archive,
    looks_like_skill_document,
    write_document,
)
from .base import SkillCandidate


def _temporary_directory(prefix: str) -> Path:
    return Path(tempfile.mkdtemp(prefix=prefix))


class HttpSource:
    """Acquire a skill from a direct HTTPS document, ZIP, or tar.gz URL."""

    name = "http"

    def supports(self, reference: str) -> bool:
        return urlparse(reference).scheme in {"http", "https"}

    async def acquire(self, reference: str) -> SkillCandidate:
        parsed = urlparse(reference)
        if parsed.scheme != "https":
            raise SourceError("Remote skills must use HTTPS.")
        root = _temporary_directory("mindchan-skill-http-")
        try:
            downloaded = root / "download"
            await asyncio.to_thread(download, reference, downloaded)
            with downloaded.open("rb") as probe:
                magic = probe.read(4)
            if magic[:2] == b"PK" or magic[:2] == b"\x1f\x8b":
                extracted = root / "extracted"
                await asyncio.to_thread(extract_archive, downloaded, extracted)
                return SkillCandidate(
                    directory=extracted,
                    source=reference,
                    strategy=self.name,
                    _temporary_root=root,
                )
            if looks_like_skill_document(downloaded.read_bytes()):
                document_root = root / "document"
                await asyncio.to_thread(
                    write_document, document_root, downloaded.read_bytes()
                )
                return SkillCandidate(
                    directory=document_root,
                    source=reference,
                    strategy=self.name,
                    _temporary_root=root,
                )
            raise SourceError(
                "The URL did not return a SKILL.md document or a supported archive. "
                "Use a direct SKILL.md URL, a ZIP/tar.gz archive, or a GitHub "
                "repository/tree URL."
            )
        except BaseException:
            shutil.rmtree(root, ignore_errors=True)
            raise


class GitSource:
    """Clone any Git repository, without assuming a hosting provider."""

    name = "git"

    def supports(self, reference: str) -> bool:
        if reference.startswith("git+"):
            return True
        if reference.startswith("git@") or reference.startswith("ssh://"):
            return True
        parsed = urlparse(reference)
        return parsed.scheme == "git" or parsed.path.endswith(".git")

    @staticmethod
    def _split_reference(reference: str) -> tuple[str, str | None]:
        reference = reference.removeprefix("git+")
        parsed = urlparse(reference)
        if parsed.scheme and parsed.netloc:
            # A trailing ``@ref`` lives in the path; the ``user@host`` in the
            # netloc must be preserved. Branch names may contain slashes.
            if "@" in parsed.path:
                path, _, branch = parsed.path.partition("@")
                return parsed._replace(path=path).geturl(), branch or None
            return reference, None
        # scp-style ``git@host:owner/repo.git[@ref]``; only split after the colon.
        host, separator, tail = reference.partition(":")
        if separator and "/" in tail:
            path, at_sign, branch = tail.rpartition("@")
            if at_sign and path:
                return f"{host}:{path}", branch or None
        return reference, None

    async def acquire(self, reference: str) -> SkillCandidate:
        url, branch = self._split_reference(reference)
        root = _temporary_directory("mindchan-skill-git-")
        destination = root / "repository"
        command = ["git", "clone", "--depth", "1", "--single-branch"]
        if branch:
            command.extend(["--branch", branch])
        command.extend([url, str(destination)])
        environment = {
            **os.environ,
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_ASKPASS": "echo",
        }
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=environment,
            )
        except FileNotFoundError as exc:
            shutil.rmtree(root, ignore_errors=True)
            raise SourceError("Git is not installed or not on PATH.") from exc
        try:
            _stdout, stderr = await asyncio.wait_for(
                process.communicate(), timeout=120
            )
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()
            shutil.rmtree(root, ignore_errors=True)
            raise SourceError("Git clone timed out after 120 seconds.") from None
        if process.returncode != 0:
            detail = stderr.decode("utf-8", "replace").strip().splitlines()
            shutil.rmtree(root, ignore_errors=True)
            raise SourceError(
                "Git clone failed: " + (detail[-1] if detail else "unknown error")
            )
        return SkillCandidate(
            directory=destination,
            source=reference,
            strategy=self.name,
            _temporary_root=root,
        )
