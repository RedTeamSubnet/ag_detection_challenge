import os
import sys
import logging
from pathlib import Path

from fastapi import FastAPI, Body, HTTPException
from pydantic import ValidationError

from data_types import MinerInput, MinerOutput, CommitFilePM

logger = logging.getLogger(__name__)
logging.basicConfig(
    stream=sys.stdout,
    level=logging.INFO,
    datefmt="%Y-%m-%d %H:%M:%S %z",
    format="[%(asctime)s | %(levelname)s | %(filename)s:%(lineno)d]: %(message)s",
)

# Default: <miner_commit>/detections (Docker sets DETECTIONS_DIR=/app/detections).
DETECTIONS_DIR = Path(
    os.environ.get(
        "DETECTIONS_DIR",
        Path(__file__).resolve().parents[1] / "detections",
    )
)

app = FastAPI()


def load_detection_files(directory: Path) -> list[CommitFilePM]:
    """Read every *.js file in `directory` (non-recursive) as a CommitFilePM."""
    files: list[CommitFilePM] = []
    for path in sorted(directory.glob("*.js")):
        if not path.is_file():
            continue
        files.append(
            CommitFilePM(
                file_name=path.name,
                content=path.read_text(encoding="utf-8"),
            )
        )
    return files


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/solve", response_model=MinerOutput)
def solve(miner_input: MinerInput = Body(...)) -> MinerOutput:
    logger.info(f"Loading detection files from {DETECTIONS_DIR}...")
    try:
        if not DETECTIONS_DIR.is_dir():
            raise FileNotFoundError(f"detections dir not found: {DETECTIONS_DIR}")
        commit_files = load_detection_files(DETECTIONS_DIR)
        miner_output = MinerOutput(commit_files=commit_files)
    except (OSError, ValueError, ValidationError) as err:
        logger.error(f"Failed to build miner output: {err}")
        raise HTTPException(
            status_code=500, detail=f"Invalid detection files: {err}"
        ) from err

    logger.info(f"Returning {len(miner_output.commit_files)} detection files.")
    return miner_output


__all__ = ["app"]
