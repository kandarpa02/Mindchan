"""Skill catalog, installation, authoring, and learning.

The package is split so that each concern has one home:

* ``catalog``    discovery, canonical names, resource reads
* ``installer`` validation and atomic installation
* ``sources``    local, HTTP/archive, Git, and GitHub acquisition strategies
* ``authoring``  agent-managed skills and revision snapshots
* ``learning``   the prompt that turns research into a reusable skill
* ``service``    ``SkillManager`` composition
"""

from .archive import (
    MAX_SKILL_FILE_BYTES,
    MAX_SKILL_TOTAL_BYTES,
    SourceError,
)
from .authoring import (
    build_skill_manage_tool,
    create_skill,
    list_revisions,
    patch_skill,
    record_revision,
    remove_resource,
    write_resource,
)
from .catalog import (
    SKILL_NAME_PATTERN,
    SkillCatalog,
    SkillEntry,
    canonical_skill_name,
    format_skill_catalog,
    list_skills,
    load_skill,
    parse_skill_document,
    personal_skills_dir,
    read_skill_resource,
    skill_paths,
)
from .installer import SkillInstaller
from .learning import AUTHORING_STANDARDS, build_learn_prompt
from .manage import build_manage_skills_tool
from .service import SkillManager
from .sources import (
    DEFAULT_SOURCES,
    GitHubSource,
    GitSource,
    HttpSource,
    LocalSource,
    SkillCandidate,
    SkillSource,
    SourceResolutionError,
    describe_sources,
)

__all__ = [
    "AUTHORING_STANDARDS",
    "DEFAULT_SOURCES",
    "GitHubSource",
    "GitSource",
    "HttpSource",
    "LocalSource",
    "MAX_SKILL_FILE_BYTES",
    "MAX_SKILL_TOTAL_BYTES",
    "SKILL_NAME_PATTERN",
    "SkillCandidate",
    "SkillCatalog",
    "SkillEntry",
    "SkillInstaller",
    "SkillManager",
    "SkillSource",
    "SourceError",
    "SourceResolutionError",
    "build_learn_prompt",
    "build_manage_skills_tool",
    "build_skill_manage_tool",
    "canonical_skill_name",
    "create_skill",
    "describe_sources",
    "format_skill_catalog",
    "list_revisions",
    "list_skills",
    "load_skill",
    "parse_skill_document",
    "patch_skill",
    "personal_skills_dir",
    "read_skill_resource",
    "record_revision",
    "remove_resource",
    "skill_paths",
    "write_resource",
]
