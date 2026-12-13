# -*- coding: utf-8 -*-

import time
from typing import Any, Dict, List

import requests

from api.config import config
from api.endpoints.challenge.payload_manager import payload_manager
from api.logger import logger

_POLL_INTERVAL_SEC = 0.5


def _render_body(value: Any, startup_url: str) -> Any:
    if isinstance(value, str):
        return value.replace("{startup_url}", startup_url)
    if isinstance(value, dict):
        return {k: _render_body(v, startup_url) for k, v in value.items()}
    if isinstance(value, list):
        return [_render_body(v, startup_url) for v in value]
    return value


def _wait_until(predicate, session_ids: List[str], timeout_sec: float) -> None:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        if all(predicate(sid) for sid in session_ids):
            return
        time.sleep(_POLL_INTERVAL_SEC)


def wait_for_arrivals(session_ids: List[str], timeout_sec: float) -> None:
    """Return as soon as all sessions arrived, or after timeout_sec."""
    _wait_until(payload_manager.is_arrived, session_ids, timeout_sec)


def wait_for_reports(session_ids: List[str], timeout_sec: float) -> None:
    """Return as soon as all sessions posted their payload, or after timeout_sec."""
    _wait_until(payload_manager.is_reported, session_ids, timeout_sec)


def _endpoint_for(order: Dict[str, Any]):
    if order["kind"] == "human":
        return config.challenge.human
    return next(a for a in config.challenge.agents if a.name == order["agent_name"])


def send_agent_request(order: Dict[str, Any]) -> None:
    endpoint = _endpoint_for(order)
    web_base = str(config.challenge.web_base).rstrip("/")
    startup_url = f"{web_base}/_web?session_id={order['session_id']}&run_id={order['run_id']}"
    body = _render_body(endpoint.body, startup_url)
    try:
        response = requests.post(
            order["agent_url"],
            params={"session_id": order["session_id"], "run_id": order["run_id"]},
            json=body or None,
            headers={"X-API-Key": config.challenge.agent_key.get_secret_value()},
            timeout=config.challenge.request_sec,
        )
        logger.info(
            f"Agent {order['agent_name']} responded with status {response.status_code}"
        )
    except requests.RequestException as err:
        logger.error(f"Agent {order['agent_name']} request failed: {err}")


__all__ = ["send_agent_request", "wait_for_arrivals"]
