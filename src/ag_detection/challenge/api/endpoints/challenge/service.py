# -*- coding: utf-8 -*-

import os
import time
from pathlib import Path
from typing import Dict, Optional

from fastapi import Request
from fastapi.templating import Jinja2Templates
from pydantic import validate_call

from api.config import config
from api.core.constants import ErrorCodeEnum
from api.core.exceptions import BaseHTTPException
from api.endpoints.challenge import utils as challenge_utils
from api.endpoints.challenge.payload_manager import payload_manager
from api.endpoints.challenge.schemas import DETECTIONS_DIR, MinerOutput, PayloadRequest
from api.logger import logger

_TEMPLATES = Jinja2Templates(directory=str(Path(__file__).resolve().parents[2] / "template"))


def _write_detection_files(files: Dict[str, str]) -> None:
    for file_name, content in files.items():
        _tmp = DETECTIONS_DIR / f".{file_name}.tmp"
        _tmp.write_text(content, encoding="utf-8")
        os.replace(_tmp, DETECTIONS_DIR / file_name)


def render_web_page(request: Request, session_id: Optional[str], run_id: Optional[str]):
    if session_id or run_id:
        if not (session_id and run_id and payload_manager.record_arrival(session_id, run_id)):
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
            "agd_result_endpoint": f"{str(config.challenge.web_base).rstrip('/')}/_payload",
            "agd_api_key": config.challenge.api_key.get_secret_value(),
            "agd_agent_names": [agent.name for agent in config.challenge.agents],
        },
    )


def record_payload(payload: PayloadRequest) -> None:
    results = [item.model_dump() for item in payload.results]
    if not payload_manager.record_payload(payload.session_id, payload.run_id, results):
        logger.error(f"Unknown session_id/run_id on /_payload: {payload.session_id}/{payload.run_id}")
        raise BaseHTTPException(
            error_enum=ErrorCodeEnum.NOT_FOUND,
            message="Unknown session_id or run_id.",
        )
    logger.success(f"Payload recorded for session {payload.session_id}")


def get_result() -> Dict:
    return payload_manager.get_result()


@validate_call
def score(miner_output: MinerOutput) -> float:
    cfg = config.challenge
    run_id = payload_manager.start_run()
    logger.info(f"[{run_id}] starting score run")

    try:
        _write_detection_files(miner_output.get_detection_files())
        sessions = payload_manager.sessions()
        for session in sessions:
            if payload_manager.human_failed():
                logger.warning(f"[{run_id}] human session failed, stopping run early")
                break
            session_id = session["session_id"]
            payload_manager.set_status(session_id, "sent")
            challenge_utils.send_agent_request(session)

            challenge_utils.wait_for_arrivals([session_id], cfg.wait_sec)
            if payload_manager.is_arrived(session_id):
                logger.info(f"[{run_id}] {session['agent_name']} arrived at /_web")
                # Score counts reports, not arrivals: wait for the payload too.
                challenge_utils.wait_for_reports([session_id], cfg.request_sec)
                if not payload_manager.is_reported(session_id):
                    payload_manager.expire_unreported(session_id)
                    logger.warning(f"[{run_id}] {session['agent_name']} arrived but no payload after {cfg.request_sec}s")
                time.sleep(cfg.next_sec)
            else:
                logger.info(f"[{run_id}] {session['agent_name']} not arrived after {cfg.wait_sec}s, next")

        # Stragglers get one final request_sec window for arrival, then one for the payload.
        # Skipped when a human already failed: score is 0 regardless.
        if not payload_manager.human_failed():
            pending = [s["session_id"] for s in sessions if not payload_manager.is_arrived(s["session_id"])]
            if pending:
                challenge_utils.wait_for_arrivals(pending, cfg.request_sec)
            arrived_now = [sid for sid in pending if payload_manager.is_arrived(sid)]
            if arrived_now:
                challenge_utils.wait_for_reports(arrived_now, cfg.request_sec)
            for session in sessions:
                sid = session["session_id"]
                if sid not in pending:
                    continue
                if not payload_manager.is_arrived(sid):
                    payload_manager.set_status(sid, "timed_out")
                    logger.warning(f"[{run_id}] {session['agent_name']} timed out after {cfg.request_sec}s")
                elif not payload_manager.is_reported(sid):
                    payload_manager.expire_unreported(sid)
                    logger.warning(f"[{run_id}] {session['agent_name']} arrived but no payload after {cfg.request_sec}s")
    except Exception as err:
        logger.error(f"[{run_id}] score run failed: {err}")
        payload_manager.fail_run()
        raise

    return payload_manager.get_score()


__all__ = ["score", "get_result", "record_payload", "render_web_page"]
