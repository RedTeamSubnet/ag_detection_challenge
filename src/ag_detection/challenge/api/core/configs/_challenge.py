# -*- coding: utf-8 -*-

from typing import Any, Dict, List

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from pydantic_settings import SettingsConfigDict

from api.core.constants import ENV_PREFIX
from ._base import FrozenBaseConfig


class AgentEndpointConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str = Field(..., min_length=1, max_length=64)
    path: str = Field(..., min_length=2, max_length=256)
    body: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("path")
    @classmethod
    def _check_path(cls, val: str) -> str:
        if not val.startswith("/"):
            raise ValueError("agent path must start with '/'")
        return val


class ChallengeConfig(FrozenBaseConfig):
    bot_timeout: int = Field(default=120, ge=1)
    session_timeout_score: float = Field(default=0.0, ge=0.0, le=1.0)
    api_key: SecretStr = Field(..., min_length=8, max_length=128)
    agent_base: str = Field(default="http://agent-service:8000/api/v1", min_length=1)
    agent_key: SecretStr = Field(..., min_length=9, max_length=128)
    web_base: str = Field(default="http://challenge-api:10001", min_length=1)
    wait_sec: int = Field(default=60, ge=1)
    next_sec: float = Field(default=5.0, ge=0.0)
    request_sec: int = Field(default=10, ge=1)
    max_missed: int = Field(default=3, ge=0)
    agents: List[AgentEndpointConfig] = Field(default_factory=list)
    human: AgentEndpointConfig = Field(
        default_factory=lambda: AgentEndpointConfig(
            name="human",
            path="/browsers/once",
            body={"startup_url": "{startup_url}", "timed_close_sec": 30, "wait_close": False},
        ),
    )

    model_config = SettingsConfigDict(env_prefix=f"{ENV_PREFIX}CHALLENGE_")


__all__ = ["AgentEndpointConfig", "ChallengeConfig"]
