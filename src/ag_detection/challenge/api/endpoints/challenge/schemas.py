# -*- coding: utf-8 -*-

from pathlib import Path
from typing import Any, Dict, List

from pydantic import BaseModel, Field, constr, field_validator, model_validator

from api.config import config
from api.core.constants import ALPHANUM_REGEX

MAX_FILE_LINES = 500
MAX_FILE_BYTES = 64 * 1024  # per detector file; stops single-line/minified blobs
COMMIT_FILE_REGEX = r"^[a-z0-9-]+\.js$"


class CommitFilePM(BaseModel):
    file_name: constr(strip_whitespace=True, pattern=COMMIT_FILE_REGEX, min_length=4, max_length=80) = Field(  # type: ignore
        ...,
        title="File Name",
        description="Detector file name: <agent_name>.js for a configured agent.",
        examples=["claude-code.js"],
    )
    content: constr(strip_whitespace=True, min_length=2) = Field(  # type: ignore
        ...,
        title="File Content",
        description="JavaScript defining detect_<agent_name>() on window.",
        examples=["function detect_claude_code() { return false; }"],
    )


# Stub detectors (return false). Used only as the OpenAPI example; never served.
EXAMPLE_DETECTIONS_DIR = Path(__file__).resolve().parents[2] / "examples" / "detections"


def _example_commit_files() -> List[Dict[str, str]]:
    """Read the stub detector of each configured agent for the schema example."""
    examples = []
    for agent in config.challenge.agents:
        _file = EXAMPLE_DETECTIONS_DIR / f"{agent.name}.js"
        if _file.is_file():
            examples.append(
                {"file_name": _file.name, "content": _file.read_text(encoding="utf-8")}
            )
    return examples


class MinerOutput(BaseModel):
    commit_files: list[CommitFilePM] = Field(
        ...,
        title="Commit Files",
        description="One <agent_name>.js per configured agent.",
    )
    model_config = {
        "json_schema_extra": {
            "examples": [{"commit_files": _example_commit_files()}]
        }
    }

    @field_validator("commit_files", mode="after")
    @classmethod
    def _check_commit_files(cls, val: list[CommitFilePM]) -> list[CommitFilePM]:
        names = [item.file_name for item in val]
        expected = {f"{agent.name}.js" for agent in config.challenge.agents}
        if len(names) != len(set(names)):
            raise ValueError("commit_files must not contain duplicate file names")
        if set(names) != expected:
            missing = sorted(expected - set(names))
            unknown = sorted(set(names) - expected)
            raise ValueError(
                f"commit_files must contain exactly the configured agent files (missing={missing}, unknown={unknown})"
            )
        for item in val:
            if len(item.content.splitlines()) > MAX_FILE_LINES:
                raise ValueError(
                    f"{item.file_name} content is too long, max {MAX_FILE_LINES} lines are allowed"
                )
            if "</script" in item.content.lower() or "<!--" in item.content:
                raise ValueError(f"{item.file_name} contains markup that is not allowed (</script or <!--)")
            if len(item.content.encode("utf-8")) > MAX_FILE_BYTES:
                raise ValueError(
                    f"{item.file_name} is too large, max {MAX_FILE_BYTES} bytes are allowed"
                )
        return val

    def get_detection_files(self) -> Dict[str, str]:
        return {item.file_name: item.content for item in self.commit_files}


class ScoreResponse(BaseModel):
    pass


class DetectionResultPM(BaseModel):
    agent_name: constr(strip_whitespace=True, min_length=1, max_length=64) = Field(  # type: ignore
        ...,
        title="Agent Name",
        description="Name of the agent the detector ran for.",
        examples=["claude-code"],
    )
    detected: bool = Field(..., title="Detected", description="True only if this agent's detector returned true.")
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
