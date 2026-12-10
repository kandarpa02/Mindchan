"""Default skill source registry."""

from __future__ import annotations

from .base import (
    SkillCandidate,
    SkillSource,
    SourceError,
    SourceResolutionError,
    describe_sources,
)
from .github import GitHubSource
from .local import LocalSource
from .remote import GitSource, HttpSource

DEFAULT_SOURCES: tuple[SkillSource, ...] = (
    LocalSource(),
    GitHubSource(),
    GitSource(),
    HttpSource(),
)


def sources_by_name() -> dict[str, SkillSource]:
    return {source.name: source for source in DEFAULT_SOURCES}


__all__ = [
    "DEFAULT_SOURCES",
    "GitHubSource",
    "GitSource",
    "HttpSource",
    "LocalSource",
    "SkillCandidate",
    "SkillSource",
    "SourceError",
    "SourceResolutionError",
    "describe_sources",
    "sources_by_name",
]
