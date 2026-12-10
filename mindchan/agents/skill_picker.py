from pydantic import BaseModel, Field

from ..tools.tools_registry import create_tool
from ..skills import read_skill_resource


class LoadSkillInput(BaseModel):
    name: str = Field(description="Skill name or alias from the system catalog.")
    file_path: str | None = Field(
        default=None,
        description=(
            "Optional companion resource inside the skill, for example "
            "references/workflow.md. Omit to read SKILL.md."
        ),
    )


async def _load_skill(args: LoadSkillInput) -> dict[str, str]:
    resource = read_skill_resource(args.name, args.file_path)
    return {
        "name": resource["name"],
        "file": resource["file"],
        "instructions": resource["content"],
    }


load_skill_tool = create_tool(
    name="load_skill",
    description=(
        "Load the instructions for one relevant skill from the skill catalog in "
        "the system instructions. Omit file_path to read SKILL.md; set file_path "
        "to read a companion resource such as references/example.md. Use only "
        "when the task benefits from that skill; you do not need to load a skill "
        "for every request."
    ),
    schema=LoadSkillInput,
    handler=_load_skill,
)
