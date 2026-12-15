# -*- coding: utf-8 -*-

import secrets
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
from api.endpoints.challenge.schemas import MinerOutput, PayloadRequest
from api.logger import logger

_TEMPLATE_DIR = Path(__file__).resolve().parents[2] / "template"
_TEMPLATES = Jinja2Templates(directory=str(_TEMPLATE_DIR))
_BOOTSTRAP_JS = (_TEMPLATE_DIR / "static" / "agd-bootstrap.js").read_text(encoding="utf-8")

# Detector sources of the current run. Held in memory only; never written to disk or served as files.
_run_detectors: Dict[str, str] = {}

# Page CSP: only inline scripts carrying this page's nonce. No static files, no network except our own API.
_PAGE_CSP = (
    "default-src 'none'; script-src 'nonce-{nonce}'; connect-src 'self'; "
    "base-uri 'none'; form-action 'none'"
)
_NO_STORE = {"Cache-Control": "no-store"}


def _agent_names() -> list:
    return [agent.name for agent in config.challenge.agents]


def clean_session() -> None:
    """Drop the run's detector code from memory and revoke any unused report tokens."""
    _run_detectors.clear()
    payload_manager.clear_tokens()


def render_web_page(request: Request, session_id: Optional[str], run_id: Optional[str]):
    """Serve the detection page to a session that has just arrived. Single-use per session.

    The page holds no token. Detector code sits inside inert text/plain tags; the bootstrap
    script requests the token (GET /_web/token) and only then runs the detectors.
    """
    if not (session_id and run_id):
        raise BaseHTTPException(error_enum=ErrorCodeEnum.NOT_FOUND, message="Unknown session_id or run_id.")
    if not payload_manager.record_arrival(session_id, run_id):
        logger.error(f"Unknown, repeated, or closed session on /_web: {session_id}/{run_id}")
        raise BaseHTTPException(error_enum=ErrorCodeEnum.NOT_FOUND, message="Unknown session_id or run_id.")
    logger.success(f"Agent session {session_id} arrived")

    _nonce = secrets.token_urlsafe(16)
    _base = str(config.challenge.web_base).rstrip("/")
    return _TEMPLATES.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "agd_nonce": _nonce,
            "agd_result_endpoint": f"{_base}/_payload",
            "agd_session_id": session_id,
            "agd_run_id": run_id,
            "agd_agent_names": ",".join(_agent_names()),
            "agd_detector_sources": list(_run_detectors.values()),
            "agd_bootstrap_js": _BOOTSTRAP_JS,
        },
        headers={"Content-Security-Policy": _PAGE_CSP.format(nonce=_nonce), **_NO_STORE},
    )


def issue_report_token(session_id: Optional[str], run_id: Optional[str]) -> dict:
    """Hand the one-time report token to the page's bootstrap. Works once per arrived session."""
    _token = None
    if session_id and run_id:
        _token = payload_manager.issue_report_token(session_id, run_id)
    if _token is None:
        raise BaseHTTPException(error_enum=ErrorCodeEnum.NOT_FOUND, message="No report token for this session.")
    return {"token": _token}


def record_payload(payload: PayloadRequest, token: Optional[str]) -> None:
    results = [item.model_dump() for item in payload.results]
    if not payload_manager.record_payload(payload.session_id, payload.run_id, token, results):
        # Same answer for unknown session, wrong token, expired token, and replay.
        logger.error(f"Rejected payload for session {payload.session_id}")
        raise BaseHTTPException(
            error_enum=ErrorCodeEnum.UNAUTHORIZED,
            message="Invalid or expired report token.",
            headers={"WWW-Authenticate": 'X-Report-Token error="invalid_token"'},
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
        _run_detectors.clear()
        _run_detectors.update(miner_output.get_detection_files())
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
    finally:
        clean_session()

    return payload_manager.get_score()


__all__ = ["score", "get_result", "record_payload", "render_web_page", "issue_report_token", "clean_session"]
