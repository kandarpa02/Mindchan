from pydantic import BaseModel

from ..tools.tools_registry import create_tool
from skills.base import canonical_skill_name, load_skill


class LoadSkillInput(BaseModel):
    name: str


async def _load_skill(args: LoadSkillInput) -> dict[str, str]:
    name = canonical_skill_name(args.name)
    return {
        "name": name,
        "instructions": load_skill(name),
    }


load_skill_tool = create_tool(
    name="load_skill",
    description=(
        "Load the full instructions for one or more relevant skill(s) from the skill "
        "catalog in the system instructions. Use only when the task benefits "
        "from those skills; you do not need to load a skill for every request."
    ),
    schema=LoadSkillInput,
    handler=_load_skill,
)
