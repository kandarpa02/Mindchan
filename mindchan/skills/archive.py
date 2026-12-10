"""Safe download and extraction helpers shared by skill source adapters."""

from __future__ import annotations

import gzip
import shutil
import tarfile
import zipfile
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

MAX_SKILL_FILE_BYTES = 2 * 1024 * 1024
MAX_SKILL_TOTAL_BYTES = 25 * 1024 * 1024
DOWNLOAD_TIMEOUT_SECONDS = 60
USER_AGENT = "Mindchan-Skill-Source/2.0"


class SourceError(ValueError):
    """A source reference could not be acquired."""


def require_https(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise SourceError("Remote skills must be downloaded over HTTPS.")
    if parsed.username or parsed.password:
        raise SourceError("Do not include credentials in a skill URL.")
    return url


def download(url: str, destination: Path) -> None:
    """Download one remote resource with redirect and size checks."""

    url = require_https(url)
    request = Request(url, headers={"User-Agent": USER_AGENT})
    destination.parent.mkdir(parents=True, exist_ok=True)
    with urlopen(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
        if urlparse(response.geturl()).scheme != "https":
            raise SourceError("Skill download redirected to a non-HTTPS URL.")
        total = 0
        with destination.open("wb") as output:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_SKILL_TOTAL_BYTES:
                    raise SourceError("Skill download exceeds the 25 MB limit.")
                output.write(chunk)


def _safe_member(path: Path) -> bool:
    return not path.is_absolute() and ".." not in path.parts


def extract_archive(archive: Path, destination: Path) -> None:
    """Extract a ZIP or gzip-compressed tar archive without path traversal."""

    destination.mkdir(parents=True, exist_ok=True)
    if zipfile.is_zipfile(archive):
        _extract_zip(archive, destination)
        return
    with archive.open("rb") as probe:
        is_gzip = probe.read(2) == b"\x1f\x8b"
    if is_gzip:
        _extract_tar(archive, destination)
        return
    raise SourceError("The downloaded file is not a supported ZIP or tar.gz archive.")


def _extract_zip(archive: Path, destination: Path) -> None:
    total = 0
    with zipfile.ZipFile(archive) as zipped:
        for info in zipped.infolist():
            member = Path(info.filename)
            if not _safe_member(member):
                raise SourceError("Skill archive contains an unsafe path.")
            if info.is_dir():
                continue
            if info.file_size > MAX_SKILL_FILE_BYTES:
                raise SourceError(f"Skill file exceeds the 2 MB limit: {info.filename}")
            total += info.file_size
            if total > MAX_SKILL_TOTAL_BYTES:
                raise SourceError("Extracted skill exceeds the 25 MB limit.")
            target = (destination / member).resolve()
            if destination.resolve() not in target.parents:
                raise SourceError("Skill archive contains an unsafe path.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zipped.open(info) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output)


def _extract_tar(archive: Path, destination: Path) -> None:
    total = 0
    with gzip.open(archive, "rb") as compressed:
        with tarfile.open(fileobj=compressed, mode="r:") as tar:
            for member in tar.getmembers():
                name = Path(member.name)
                if not _safe_member(name):
                    raise SourceError("Skill archive contains an unsafe path.")
                if member.issym() or member.islnk():
                    raise SourceError("Skill archive contains a symbolic link.")
                if not member.isfile():
                    continue
                if member.size > MAX_SKILL_FILE_BYTES:
                    raise SourceError(f"Skill file exceeds the 2 MB limit: {member.name}")
                total += member.size
                if total > MAX_SKILL_TOTAL_BYTES:
                    raise SourceError("Extracted skill exceeds the 25 MB limit.")
                target = (destination / name).resolve()
                if destination.resolve() not in target.parents:
                    raise SourceError("Skill archive contains an unsafe path.")
                extracted = tar.extractfile(member)
                if extracted is None:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with extracted, target.open("wb") as output:
                    shutil.copyfileobj(extracted, output)


def only_directory(root: Path) -> Path:
    """Return the single top-level directory of an extracted archive."""

    entries = [entry for entry in root.iterdir() if entry.is_dir()]
    files = [entry for entry in root.iterdir() if entry.is_file()]
    if len(entries) == 1 and not files:
        return entries[0]
    return root


def looks_like_skill_document(data: bytes) -> bool:
    if len(data) > MAX_SKILL_FILE_BYTES:
        return False
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    stripped = text.lstrip("\ufeff").lstrip()
    return stripped.startswith("---") and "\n---" in stripped[3:]


def write_document(directory: Path, data: bytes) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    document = directory / "SKILL.md"
    document.write_bytes(data)
    return document
