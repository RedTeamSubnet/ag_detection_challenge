# -*- coding: utf-8 -*-

import os
from pathlib import Path
from typing import Any, List

from pydantic import BaseModel, Field, constr, field_validator, model_validator

from api.config import config
from api.core.constants import ALPHANUM_REGEX

ALLOWED_FILE_NAMES = frozenset({"bot.py", "Dockerfile"})
MAX_FILE_LINES = 500


_COMMIT_DIR = Path(
    os.getenv(
        "AGD_CHALLENGE_API_DIR",
        str(Path(__file__).resolve().parents[3]),
    )
) / "commit"
_BOT_DIR = _COMMIT_DIR / "bot"


def _read_example(file_name: str) -> str:
    try:
        return (_BOT_DIR / file_name).read_text()
    except OSError:
        return ""


_BOT_PY_EXAMPLE = _read_example("bot.py")
_DOCKERFILE_EXAMPLE = _read_example("Dockerfile")


class CommitFilePM(BaseModel):
    file_name: constr(strip_whitespace=True, min_length=4, max_length=64) = Field(  # type: ignore
        ...,
        title="File Name",
        description="Miner file name.",
        examples=["bot.py", "Dockerfile"],
    )
    content: constr(strip_whitespace=True, min_length=2) = Field(  # type: ignore
        ...,
        title="File Content",
        description="Content of the file as a string.",
        examples=[_BOT_PY_EXAMPLE, _DOCKERFILE_EXAMPLE],
    )

    @field_validator("file_name")
    @classmethod
    def _check_file_name(cls, val: str) -> str:
        if val not in ALLOWED_FILE_NAMES:
            raise ValueError("Only bot.py and Dockerfile are allowed")
        return val


class MinerOutput(BaseModel):
    commit_files: list[CommitFilePM] = Field(
        ...,
        min_length=2,
        max_length=2,
        title="Commit Files",
        description="Exactly bot.py and Dockerfile.",
    )
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "commit_files": [
                        {"file_name": "bot.py", "content": _BOT_PY_EXAMPLE},
                        {
                            "file_name": "Dockerfile",
                            "content": _DOCKERFILE_EXAMPLE,
                        },
                    ]
                }
            ]
        }
    }

    @field_validator("commit_files", mode="after")
    @classmethod
    def _check_commit_files(cls, val: list[CommitFilePM]) -> list[CommitFilePM]:
        names = [item.file_name for item in val]
        if set(names) != ALLOWED_FILE_NAMES or len(names) != len(ALLOWED_FILE_NAMES):
            raise ValueError("commit_files must contain bot.py and Dockerfile once each")
        for item in val:
            if len(item.content.splitlines()) > MAX_FILE_LINES:
                raise ValueError(
                    f"{item.file_name} content is too long, max {MAX_FILE_LINES} lines are allowed"
                )
        return val

    def get_file(self, file_name: str) -> str:
        return next(
            item.content for item in self.commit_files if item.file_name == file_name
        )


class ScoreResponse(BaseModel):
    pass


class DetectionResultPM(BaseModel):
    agent_name: constr(strip_whitespace=True, min_length=1, max_length=64) = Field(  # type: ignore
        ...,
        title="Agent Name",
        description="Name of the agent the detector ran for.",
        examples=["claude-code"],
    )
    detected: bool = Field(..., title="Detected")
    raw: Any = Field(default=None, title="Raw", description="Raw detector return value.")


class PayloadRequest(BaseModel):
    session_id: constr(strip_whitespace=True, min_length=8, max_length=64, pattern=ALPHANUM_REGEX) = Field(  # type: ignore
        ...,
        title="Session ID",
        description="Session identifier from the /_web URL.",
    )
    run_id: constr(strip_whitespace=True, min_length=8, max_length=64, pattern=ALPHANUM_REGEX) = Field(  # type: ignore
        ...,
        title="Run ID",
        description="Run identifier from the /_web URL.",
    )
    results: List[DetectionResultPM] = Field(
        ...,
        min_length=1,
        title="Results",
        description="One detection result per configured agent.",
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "session_id": "abcdef1234567890",
                    "run_id": "1234567890abcdef",
                    "results": [
                        {"agent_name": "claude-code", "detected": False, "raw": False}
                    ],
                }
            ]
        }
    }

    @model_validator(mode="after")
    def _check_results(self) -> "PayloadRequest":
        names = [item.agent_name for item in self.results]
        expected = {agent.name for agent in config.challenge.agents}
        if len(names) != len(set(names)):
            raise ValueError("results must not contain duplicate agent names")
        if set(names) != expected:
            missing = sorted(expected - set(names))
            extra = sorted(set(names) - expected)
            raise ValueError(
                f"results must contain exactly the configured agents (missing={missing}, unknown={extra})"
            )
        return self


__all__ = [
    "CommitFilePM",
    "MinerOutput",
    "DetectionResultPM",
    "PayloadRequest",
    "ScoreResponse",
]
