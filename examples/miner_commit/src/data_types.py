from pydantic import BaseModel, ConfigDict, Field, field_validator

COMMIT_FILE_REGEX = r"^[a-z0-9-]+\.js$"
MAX_FILE_LINES = 500
MAX_FILE_BYTES = 64 * 1024  # per detector file; stops single-line/minified blobs


class MinerInput(BaseModel):
    random_val: str | None = Field(
        default=None,
        min_length=4,
        max_length=64,
        title="Random Value",
        description="Random value to prevent caching.",
        examples=["a1b2c3d4e5f6g7h8"],
    )


class CommitFilePM(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    file_name: str = Field(
        ...,
        pattern=COMMIT_FILE_REGEX,
        min_length=4,
        max_length=80,
        title="File Name",
        description="Detector file name: <agent_name>.js (lowercase letters, digits, '-').",
        examples=["claude-code.js"],
    )
    content: str = Field(
        ...,
        min_length=2,
        title="File Content",
        description="JavaScript defining detect_<agent_name>() on window.",
        examples=["function detect_claude_code() { return false; }"],
    )


class MinerOutput(BaseModel):
    commit_files: list[CommitFilePM] = Field(
        ...,
        title="Commit Files",
        description="One <agent_name>.js per detector.",
    )

    @field_validator("commit_files", mode="after")
    @classmethod
    def _check_commit_files(cls, val: list[CommitFilePM]) -> list[CommitFilePM]:
        names = [item.file_name for item in val]
        if len(names) != len(set(names)):
            raise ValueError("commit_files must not contain duplicate file names")
        for item in val:
            if len(item.content.splitlines()) > MAX_FILE_LINES:
                raise ValueError(
                    f"{item.file_name} content is too long, max {MAX_FILE_LINES} lines are allowed"
                )
            if "</script" in item.content.lower() or "<!--" in item.content:
                raise ValueError(
                    f"{item.file_name} contains markup that is not allowed (</script or <!--)"
                )
            if len(item.content.encode("utf-8")) > MAX_FILE_BYTES:
                raise ValueError(
                    f"{item.file_name} is too large, max {MAX_FILE_BYTES} bytes are allowed"
                )
        return val


__all__ = [
    "MinerInput",
    "CommitFilePM",
    "MinerOutput",
]
