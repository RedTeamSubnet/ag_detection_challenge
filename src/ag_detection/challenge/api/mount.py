# -*- coding: utf-8 -*-

from pathlib import Path

from pydantic import validate_call
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles


@validate_call(config={"arbitrary_types_allowed": True})
def add_mounts(app: FastAPI) -> None:
    """Add mounts to FastAPI app.

    Args:
        app (FastAPI): FastAPI app instance.
    """

    app.mount(
        "/static",
        StaticFiles(directory=str(Path(__file__).resolve().parent / "template" / "static")),
        name="static",
    )

    return


__all__ = ["add_mounts"]
