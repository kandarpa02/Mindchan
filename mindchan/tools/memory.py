from __future__ import annotations

from agents import FunctionTool
from pydantic import BaseModel, Field

from ..agents.storage import StorageProvider
from .base import create_tool


class SaveMemoryInput(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class SearchMemoriesInput(BaseModel):
    query: str = Field(min_length=1, max_length=500)


class DeleteMemoryInput(BaseModel):
    memory_id: int = Field(gt=0)


def build_memory_tools(
    memory: StorageProvider,
    user_id: str = "local",
) -> list[FunctionTool]:
    """Return memory tools for stores that implement Mindchan's memory API."""

    if not (
        hasattr(memory, "add_memory")
        and hasattr(memory, "search_memories")
        and hasattr(memory, "delete_memory")
    ):
        return []

    async def save_memory(args: SaveMemoryInput):
        return memory.add_memory(user_id, args.content)

    async def search_memories(args: SearchMemoriesInput):
        return memory.search_memories(args.query, user_id)

    async def delete_memory(args: DeleteMemoryInput):
        return {"deleted": memory.delete_memory(args.memory_id, user_id)}

    return [
        create_tool(
            "save_memory",
            "Save a useful personal fact only when the user explicitly asks you to remember it.",
            SaveMemoryInput,
            save_memory,
            requires_approval=True,
        ),
        create_tool(
            "search_memories",
            "Search the user's saved memories when a past personal detail is relevant.",
            SearchMemoriesInput,
            search_memories,
        ),
        create_tool(
            "delete_memory",
            "Delete one saved memory by its ID after finding the specific memory the user asked to forget.",
            DeleteMemoryInput,
            delete_memory,
            requires_approval=True,
        ),
    ]
