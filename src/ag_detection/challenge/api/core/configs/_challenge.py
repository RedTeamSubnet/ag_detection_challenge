# -*- coding: utf-8 -*-

from typing import List

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from pydantic_settings import SettingsConfigDict

from api.core.constants import ENV_PREFIX
from ._base import FrozenBaseConfig


class AgentEndpointConfig(BaseModel):
    # Plain model, not BaseSettings: avoids reading env vars such as PATH.
    model_config = ConfigDict(frozen=True)

    name: str = Field(..., min_length=1, max_length=64)
    path: str = Field(..., min_length=2, max_length=256)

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
    agent_service_endpoint: str = Field(default="http://agent-service:8000/api/v1", min_length=1)
    # X: seconds to wait for the agent to hit /_web before marking it timed out.
    agent_wait_timeout: int = Field(default=60, ge=1)
    # Y: seconds to pause after an arrival before sending the next agent.
    agent_next_delay: float = Field(default=5.0, ge=0.0)
    # Timeout for the outgoing agent request itself.
    agent_request_timeout: int = Field(default=10, ge=1)
    # Called one by one, in list order.
    agents: List[AgentEndpointConfig] = Field(default_factory=list)

    model_config = SettingsConfigDict(env_prefix=f"{ENV_PREFIX}CHALLENGE_")


__all__ = ["AgentEndpointConfig", "ChallengeConfig"]
