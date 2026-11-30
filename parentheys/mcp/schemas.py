from __future__ import annotations

import json
import os
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field
from mcp import StdioServerParameters


_ENV_REFERENCE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


class MCPServerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=128)
    command: str = Field(min_length=1)
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    enabled: bool = True
    timeout: float = Field(default=30.0, gt=0)

    @classmethod
    def from_file(cls, path: Path) -> MCPServerConfig:
        with path.open(encoding="utf-8") as config_file:
            data = json.load(config_file)
        if not isinstance(data, dict):
            raise ValueError(f"{path} must contain a JSON object")
        data.setdefault("name", path.stem)
        return cls.model_validate(data)

    def to_stdio_params(self) -> StdioServerParameters:
        resolved_env: dict[str, str] = {}
        for key, value in self.env.items():
            resolved_env[key] = _ENV_REFERENCE.sub(self._resolve_env_reference, value)
        return StdioServerParameters(
            command=self.command,
            args=self.args,
            env=resolved_env,
        )

    @staticmethod
    def _resolve_env_reference(match: re.Match[str]) -> str:
        variable = match.group(1)
        try:
            return os.environ[variable]
        except KeyError as exc:
            raise ValueError(
                f"Required environment variable {variable!r} is not set"
            ) from exc
