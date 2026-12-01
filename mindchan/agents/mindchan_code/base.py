from agents import OpenAIChatCompletionsModel

from mindchan.agents.storage import StorageProvider
from mindchan.mcp.manager import MCPManager

from ..workflow import MindchanClient

from .prompts.base import load_coding_agent_instructions

class CodingClient(MindchanClient):
    def __init__(self, base_url: str, api_key: str, memory: StorageProvider | None = None, mcp_manager: MCPManager | None = None) -> None:
        super().__init__(base_url, api_key, memory, mcp_manager)

    def create_agent(
            self, 
            model: OpenAIChatCompletionsModel, 
            user_id: str = "local", 
            instructions: str | None = load_coding_agent_instructions()):
        
        return super().create_agent(model, user_id, instructions)