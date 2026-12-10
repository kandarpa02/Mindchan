"""Conversational skill installation tool."""

from __future__ import annotations

from skills.base import normalize_skill_name


def build_manage_skills_tool():
    from typing import Literal

    from pydantic import BaseModel, Field

    from ..tools.base import create_tool
    from .service import SkillManager

    class ManageSkillsArgs(BaseModel):
        action: Literal["list", "inspect", "install", "remove"]
        source: str | None = Field(
            default=None,
            description=(
                "Local skill directory, HTTPS SKILL.md/archive URL, GitHub "
                "repository or /tree/ URL, or Git repository URL."
            ),
        )
        source_type: str | None = Field(
            default=None,
            description=(
                "Optional acquisition hint: auto, local, github, git, or http. "
                "Leave unset to let Mindchan try every supported strategy."
            ),
        )
        name: str | None = Field(
            default=None, description="Skill name when removing or renaming."
        )
        overwrite: bool = False

    async def manage_skills(args: ManageSkillsArgs) -> dict:
        manager = SkillManager()
        if args.action == "list":
            return {
                "skills": manager.list(),
                "personal_directory": str(manager.skills_dir),
            }
        if args.action == "inspect":
            if not args.source:
                raise ValueError("Provide the source reference to inspect.")
            return manager.inspect(args.source)
        if args.action == "install":
            if not args.source:
                raise ValueError("Provide the skill source to install.")
            return await manager.install(
                args.source,
                name=args.name,
                overwrite=args.overwrite,
                source_type=args.source_type,
            )
        if not args.name:
            raise ValueError("Provide the skill name to remove.")
        removed = await manager.remove(normalize_skill_name(args.name))
        if not removed:
            raise ValueError(f"Personal skill {args.name!r} is not installed.")
        return {"name": normalize_skill_name(args.name), "removed": True}

    return create_tool(
        "manage_skills",
        (
            "Install and manage personal skills. Skills are directories under "
            "~/.mindchan/skills containing SKILL.md with YAML frontmatter and "
            "instructions, plus optional references/ and assets/. Use list to "
            "inspect the catalog; inspect to see which acquisition strategies "
            "would handle a reference; install with source set to a local "
            "directory, HTTPS SKILL.md/archive URL, GitHub repository or /tree/ "
            "URL, or generic Git repository URL; remove by name. Installation "
            "validates SKILL.md and copies instructions/resources without "
            "executing scripts. When source_type is omitted, Mindchan tries every "
            "supported strategy and reports which one succeeded. New skills are "
            "available through load_skill in the next model turn. Do not install a "
            "skill unless the user requested it. Use overwrite=true only after "
            "inspecting the existing skill and confirming replacement."
        ),
        ManageSkillsArgs,
        manage_skills,
        requires_approval=lambda args: args.action in {"install", "remove"},
        risk="high",
        target=lambda args: args.name or args.source or "personal skills",
    )


__all__ = ["build_manage_skills_tool"]
