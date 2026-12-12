# -*- coding: utf-8 -*-

import copy
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Request
from fastapi.templating import Jinja2Templates
from pydantic import validate_call

from api.config import config
from api.core.constants import ErrorCodeEnum
from api.core.exceptions import BaseHTTPException
from api.endpoints.challenge.schemas import DETECTIONS_DIR, MinerOutput
from api.endpoints.challenge import utils as challenge_utils
from api.logger import logger

_POLL_INTERVAL_SEC = 0.5
_TEMPLATES = Jinja2Templates(directory=str(Path(__file__).resolve().parents[2] / "template"))

# Shuffled agent run orders built by the latest score call.
_agent_orders: List[Dict[str, Any]] = []

# Global registry of sessions that reached /_web: session_id -> run_id.
_web_arrivals: Dict[str, str] = {}
_web_lock = threading.Lock()

_latest_result: Dict[str, Any] = {
    "run_id": None,
    "score": None,
    "feedback": "",
    "phase": "not_started",
    "sessions": [],
}


def _reset_run_state(run_id: str) -> None:
    """Clear the previous run: latest result, orders, and arrival registry."""
    global _agent_orders
    _agent_orders = []
    with _web_lock:
        _web_arrivals.clear()
    _latest_result.clear()
    _latest_result.update(
        {
            "run_id": run_id,
            "score": None,
            "feedback": "",
            "phase": "running",
            "sessions": [],
        }
    )


def _finish_run(*, score: float, feedback: str, phase: str) -> None:
    _latest_result.update({"score": score, "feedback": feedback, "phase": phase})


def get_result() -> Dict[str, Any]:
    return copy.deepcopy(_latest_result)


def record_web_arrival(session_id: str, run_id: str) -> bool:
    """Record an agent hit on /_web. False if it matches no current order."""
    with _web_lock:
        known = any(
            order["session_id"] == session_id and order["run_id"] == run_id
            for order in _agent_orders
        )
        if not known:
            return False
        _web_arrivals[session_id] = run_id
        return True


def _write_detection_files(files: Dict[str, str]) -> None:
    for file_name, content in files.items():
        _tmp = DETECTIONS_DIR / f".{file_name}.tmp"
        _tmp.write_text(content, encoding="utf-8")
        os.replace(_tmp, DETECTIONS_DIR / file_name)


def render_web_page(
    request: Request, session_id: Optional[str], run_id: Optional[str]
):
    if session_id or run_id:
        if not (session_id and run_id and record_web_arrival(session_id, run_id)):
            logger.error(f"Unknown session_id/run_id on /_web: {session_id}/{run_id}")
            raise BaseHTTPException(
                error_enum=ErrorCodeEnum.NOT_FOUND,
                message="Unknown session_id or run_id.",
            )
        logger.success(f"Agent session {session_id} arrived")

    return _TEMPLATES.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "agd_result_endpoint": "/_payload",
            "agd_agent_names": [agent.name for agent in config.challenge.agents],
        },
    )


def _has_arrived(order: Dict[str, Any]) -> bool:
    with _web_lock:
        return _web_arrivals.get(order["session_id"]) == order["run_id"]


@validate_call
def score(miner_output: MinerOutput) -> float:
    global _agent_orders
    run_id = uuid.uuid4().hex
    cfg = config.challenge
    logger.info(f"[{run_id}] starting score run")
    _reset_run_state(run_id)

    try:
        _write_detection_files(miner_output.get_detection_files())
        _agent_orders = challenge_utils.build_agent_orders(run_id=run_id)
        _latest_result["sessions"] = _agent_orders

        for order in _agent_orders:
            order["status"] = "sent"
            challenge_utils.send_agent_request(order)

            deadline = time.monotonic() + cfg.wait_sec
            while not _has_arrived(order) and time.monotonic() < deadline:
                time.sleep(_POLL_INTERVAL_SEC)

            if _has_arrived(order):
                order["status"] = "arrived"
                logger.info(f"[{run_id}] {order['agent_name']} arrived at /_web")
                time.sleep(cfg.next_sec)
            else:
                order["status"] = "timed_out"
                logger.warning(
                    f"[{run_id}] {order['agent_name']} timed out after {cfg.wait_sec}s"
                )
    except Exception as err:
        logger.error(f"[{run_id}] score run failed: {err}")
        _finish_run(score=0.0, feedback=str(err), phase="error")
        raise

    arrived = sum(1 for o in _agent_orders if o["status"] == "arrived")
    timed_out = sum(1 for o in _agent_orders if o["status"] == "timed_out")
    _finish_run(
        score=0.0,
        feedback=f"agents arrived={arrived} timed_out={timed_out}",
        phase="dispatched",
    )
    return 0.0


__all__ = ["score", "get_result", "record_web_arrival", "render_web_page"]
